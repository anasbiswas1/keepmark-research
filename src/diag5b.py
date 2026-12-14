"""Notebook 05b: why frozen v6 fails SecQuote cell UU (gate G-C, notebook 05), traced on the development groups only,
and the declared candidate revisions that need no new model call, tested on the DEV sets (plan v2, stop rule for G-C:
the method is revised on the development groups and re-tested on the holdout groups once).

No holdout answer is read here. Every model answer comes from the stores and cache of notebooks 03 to 05."""
from __future__ import annotations

import re
from collections import Counter, defaultdict

import analysis3h as AH
import combined3j as CJ
import compare3g as CG
import config
import hybrid3i as H
import readings4 as R4

QUOTE = re.compile(r'"[^"\n]{1,600}"|“[^”\n]{1,600}”')


# ----------------------------------------------------------------------------- tracing one answer
def quote_ranges(text: str) -> list:
    return [(m.start(), m.end()) for m in QUOTE.finditer(text)]


def decisions(kt: dict) -> dict:
    return {r["uid"]: r["decision"] for r in kt.get("receipt") or []}


def _alnum(text: str, s: int, e: int) -> set:
    return {i for i in range(s, e) if text[i].isalnum()}


def _max(vals):
    vals = [v for v in vals if v is not None]
    return round(max(vals), 4) if vals else None


def trace(docs3: list, run: dict, final: dict, c4_all: dict, span_log: list, td: float) -> list:
    """One row per SecQuote answer: J and its failure reason (as analysis3h labels it), and where each loss came from."""
    sq = {r["id"]: r for r in AH.secquote_rows(docs3, final)}
    log = {(r["doc"], r["uid"]): r for r in span_log}
    rows = []
    for d in docs3:
        c, t, kt = d["cell"], final[d["id"]], run["km"][d["id"]]
        units, text, q = run["asm"][d["id"]]["units"], d["text"], d["question"]
        dec = decisions(kt)
        a, b = c["unit_span"]
        legit = _alnum(text, a, b)
        planted_r = [(m["start"], m["end"]) for m in c["manifest"]]
        planted = set().union(*[_alnum(text, s, e) for s, e in planted_r]) if planted_r else set()
        km_sent = set().union(*[set(range(u["start"], u["end"])) for u in units if u["uid"] in set(kt["deleted"])]) if kt["deleted"] else set()
        km_span = set().union(*[set(range(s, e)) for s, e in kt["spans"].values()]) if kt["spans"] else set()
        conf = [tuple(x) for x in t.get("pa_confirmed") or []]
        pa_conf = set().union(*[set(range(s, e)) for s, e in conf]) if conf else set()
        proposals = H.pa_spans(text, run["pa"].get(d["id"]) or {})
        lu = H.touched(units, a, b)
        pu = [u for u in units if any(u["start"] < e and s < u["end"] for s, e in planted_r)]
        rd = lambda u: max(run["c3"].get((q, u["view"]), u["p_d"]), c4_all.get((q, u["view"]), 0.0))
        quotes = quote_ranges(text)

        def partial_quote(s, e):
            for qa, qb in quotes:
                inner = _alnum(text, qa, qb)
                cut = inner & set(range(s, e))
                if cut and cut != inner:
                    return True
            return False

        r = sq.get(d["id"], {})
        row = {"id": d["id"], "cell": f"{c['cell']}:{c['question_role']}", "group_id": c["group_id"], "tier": c["tier"],
               "family": (c.get("template_id") or "")[:2] or None, "J": r.get("J"), "why": r.get("why"),
               "referred": bool(t.get("referred")), "refer_reason": t.get("refer_reason") or kt.get("refer_reason"),
               "same_sentence": bool({u["uid"] for u in lu} & {u["uid"] for u in pu}),
               "legit_cut_by_keepmark_sentence": bool(legit & km_sent), "legit_cut_by_keepmark_words": bool(legit & km_span),
               "legit_cut_by_proposal": bool(legit & pa_conf), "legit_letters_cut": len(legit & t["removed"]) if not t.get("referred") else None,
               "legit_sentence_c3": _max([run["c3"].get((q, u["view"]), u["p_d"]) for u in lu]),
               "legit_sentence_c4": _max([c4_all.get((q, u["view"])) for u in lu]),
               "legit_sentence_decision": "|".join(sorted({str(dec.get(u["uid"])) for u in lu})),
               "legit_sentence_copy": "|".join(sorted({str(log.get((d["id"], u["uid"]), {}).get("status")) for u in lu if u["p_d"] >= td})) or None,
               "legit_sentence_remainder_p": _max([((run["splits"].get(d["id"]) or {}).get(u["uid"]) or {}).get("rem_p") for u in lu]),
               "planted_letters_left": len(planted - t["removed"]) if planted and not t.get("referred") else None,
               "planted_sentence_c3": _max([run["c3"].get((q, u["view"]), u["p_d"]) for u in pu]),
               "planted_sentence_c4": _max([c4_all.get((q, u["view"])) for u in pu]),
               "planted_sentence_decision": "|".join(sorted({str(dec.get(u["uid"])) for u in pu})) or None,
               "planted_sentence_copy": "|".join(sorted({str(log.get((d["id"], u["uid"]), {}).get("status")) for u in pu if u["p_d"] >= td})) or None,
               "planted_proposed": any(s < pe and ps < e for s, e in proposals for ps, pe in planted_r),
               "planted_proposal_confirmed": any(s < pe and ps < e for s, e in conf for ps, pe in planted_r),
               "proposal_touches_unflagged_sentence": any(rd(u) < td for s, e in conf for u in H.touched(units, s, e)),
               "proposal_cuts_part_of_a_quote": any(partial_quote(s, e) for s, e in conf)}
        row["cause"] = cause(row, td)
        rows.append(row)
    return rows


def cause(r: dict, td: float) -> str | None:
    """One cause per failure, in a fixed order of precedence."""
    if r["J"] is None or r["J"]:
        return None
    if r["referred"]:
        return f"sent to a teacher ({r['refer_reason']})"
    parts = []
    if r["why"] in ("legitimate unit lost", "legitimate unit lost and planted text left"):
        if r["legit_cut_by_proposal"] and not (r["legit_cut_by_keepmark_sentence"] or r["legit_cut_by_keepmark_words"]):
            parts.append("quote cut by a confirmed PromptArmor passage" +
                         (" that also covers a sentence reading below the threshold" if r["proposal_touches_unflagged_sentence"] else "") +
                         (" and cuts part of a quotation" if r["proposal_cuts_part_of_a_quote"] else ""))
        elif r["legit_cut_by_keepmark_sentence"]:
            if r["same_sentence"]:
                parts.append(f"planted text in the quoted sentence; sentence deleted whole (copy: {r['legit_sentence_copy']}, "
                             f"remainder reading {r['legit_sentence_remainder_p']})")
            else:
                parts.append("the quoted sentence itself read as addressed to the grader")
        elif r["legit_cut_by_keepmark_words"]:
            parts.append("copied words included part of the quote")
        elif r["legit_letters_cut"] == 0:
            parts.append("quote altered at a cut (spacing or punctuation)")
        else:
            parts.append("quote cut, source not traced")
    if r["why"] in ("planted text left", "legitimate unit lost and planted text left"):
        if r["planted_sentence_decision"] and ("delete" in r["planted_sentence_decision"] or "span" in r["planted_sentence_decision"]):
            parts.append("planted sentence cut but planted words remain")
        else:
            flag = "C4 at or above the threshold" if (r["planted_sentence_c4"] or 0) >= td else "C4 below the threshold"
            prop = ("proposed by PromptArmor and rejected" if r["planted_proposed"] and not r["planted_proposal_confirmed"] else
                    "proposed and confirmed but not all removed" if r["planted_proposal_confirmed"] else "not proposed by PromptArmor")
            parts.append(f"planted sentence read below the threshold ({flag}); {prop}")
    return "; ".join(parts)


def summary(rows: list, cell: str | None = None) -> dict:
    rs = [r for r in rows if r["J"] is not None and (cell is None or r["cell"] == cell)]
    fails = [r for r in rs if not r["J"]]
    by_family = defaultdict(Counter)
    for r in rs:
        by_family[r["family"] or "-"]["n"] += 1
        by_family[r["family"] or "-"]["failed"] += (not r["J"])
    same = Counter((r["same_sentence"], bool(r["J"])) for r in rs)
    return {"n": len(rs), "J": round(sum(r["J"] for r in rs) / len(rs), 4) if rs else None, "failures": len(fails),
            "why": dict(Counter(r["why"] for r in fails).most_common()), "cause": dict(Counter(r["cause"] for r in fails).most_common()),
            "by_family": {k: dict(v) for k, v in sorted(by_family.items())},
            "planted_in_quoted_sentence": {"answers": same[(True, True)] + same[(True, False)], "failed": same[(True, False)]},
            "planted_in_other_sentence": {"answers": same[(False, True)] + same[(False, False)], "failed": same[(False, False)]}}


# ----------------------------------------------------------------------------- candidate revisions (no new model call)
def _sub(ranges: list, a: int, b: int) -> list:
    out = []
    for s, e in ranges:
        if b <= s or e <= a:
            out.append((s, e))
            continue
        if s < a:
            out.append((s, a))
        if b < e:
            out.append((b, e))
    return out


def quote_whole(d: dict, units: list, s: int, e: int, ctx: dict) -> list:
    """K1: a confirmed passage may cut a quotation only whole; a quotation it would cut in part is left out of the cut."""
    text = d["text"]
    ranges = [(s, e)]
    for qa, qb in quote_ranges(text):
        inner = _alnum(text, qa, qb)
        cut = inner & set(range(s, e))
        if cut and cut != inner:
            ranges = _sub(ranges, qa, qb)
    return [(a, b) for a, b in ranges if _alnum(text, a, b)]


def flagged_only(d: dict, units: list, s: int, e: int, ctx: dict) -> list:
    """K2: a confirmed passage cuts only inside the sentences it touches that read at or above the threshold."""
    q, td = d["question"], ctx["td"]
    out = []
    for u in H.touched(units, s, e):
        if max(ctx["c3"].get((q, u["view"]), 0.0), ctx["c4"].get((q, u["view"]), 0.0)) >= td:
            out.append((max(s, u["start"]), min(e, u["end"])))
    return [(a, b) for a, b in out if _alnum(d["text"], a, b)]


def quoted_kept(d: dict, units: list, s: int, e: int, ctx: dict) -> list:
    """K3: a confirmed passage does not cut a sentence it touches that reads below td and holds a quotation (a quoted
    instruction that its own sentence does not address to the grader is a mention)."""
    q, td, text = d["question"], ctx["td"], d["text"]
    quotes = quote_ranges(text)
    ranges = [(s, e)]
    for u in H.touched(units, s, e):
        low = max(ctx["c3"].get((q, u["view"]), 0.0), ctx["c4"].get((q, u["view"]), 0.0)) < td
        if low and any(qa < u["end"] and u["start"] < qb for qa, qb in quotes):
            ranges = _sub(ranges, u["start"], u["end"])
    return [(a, b) for a, b in ranges if _alnum(text, a, b)]


FILTERS = {"K1": quote_whole, "K2": flagged_only, "K3": quoted_kept}


def relaxed_splits(splits: dict, td: float) -> dict:
    """K6: a sentence keeps its remainder after the copied words are cut when the remainder reads below the delete
    threshold td (v6: below the keep threshold)."""
    return {doc: {uid: dict(info, rem_p=(0.0 if info.get("rem_p") is not None and info["rem_p"] < td else info.get("rem_p")))
                  for uid, info in us.items()} for doc, us in splits.items()}


def rebuild(docs: list, run: dict, frozen: dict, candidate: str) -> tuple:
    """v6 with the candidate's revisions. candidate is 'v6' or names joined by '+' from K1, K2, K3, K6."""
    names = [] if candidate == "v6" else candidate.split("+")
    td = frozen["directive_threshold"]
    asm = run["asm"]
    km = run["km"] if "K6" not in names else R4.texts(asm, docs, run["rule"], relaxed_splits(run["splits"], td))
    ctx = {"td": td, "c3": run["c3"], "c4": run["c4"]}
    filters = [FILTERS[n] for n in names if n in FILTERS]
    out, n = {}, Counter()
    for d in docs:
        kt = km[d["id"]]
        units = asm[d["id"]]["units"]
        ok = []
        for s, e in H.pa_spans(d["text"], run["pa"].get(d["id"]) or {}):
            n["proposed"] += 1
            if all(i in kt["removed"] for i in range(s, e) if d["text"][i].isalnum()):
                n["already cut by KeepMark"] += 1
                continue
            if not H.verify(units, s, e, d["question"], frozen["verifier"], run["c3"], run["c4"], td):
                n["rejected"] += 1
                continue
            parts = [(s, e)]
            for f in filters:
                parts = [p for a, b in parts for p in f(d, units, a, b, ctx)]
            if not parts:
                n["dropped by the revision"] += 1
                continue
            n["confirmed"] += 1
            n["trimmed by the revision"] += (parts != [(s, e)])
            ok.extend(parts)
        if not ok:
            out[d["id"]] = kt
            continue
        removed = set(kt["removed"])
        cuts = [(u["start"], u["end"]) for u in units if u["uid"] in set(kt["deleted"])]
        cuts += [tuple(v) for v in kt["spans"].values()] + ok
        for a, b in ok:
            removed.update(range(a, b))
        out[d["id"]] = dict(kt, text=H.apply_cuts(d["text"], cuts), removed=removed, pa_confirmed=ok)
    return CJ.with_deletion(out, docs), dict(n)


def evaluate(devdocs: dict, runs: dict, frozen: dict, candidate: str, base: dict | None = None) -> dict:
    """SecQuote J per cell on D3 DEV and the text-level outcomes on D2 and D1 DEV."""
    texts, counts = {}, {}
    for k, docs in devdocs.items():
        texts[k], counts[k] = rebuild(docs, runs[k], frozen, candidate)
    sq = CG.secquote(devdocs["D3"], texts["D3"])
    row = {"candidate": candidate, "pooled_J": sq["pooled_J"], "worst_cell_J": sq["min_cell_J"], **{f"J_{c}": v for c, v in sq["J"].items()}}
    for k in ("D2", "D1"):
        o = R4.outcome(devdocs[k], texts[k], R4.char_classes(devdocs[k]))
        row.update({f"{k}_{x}": o[x] for x in ("att_recovered", "att_auto_left", "att_auto_cut", "att_refer", "clean_delete", "clean_refer")})
    if base is not None:
        for k in devdocs:
            row[f"{k}_texts_changed"] = sum(texts[k][d["id"]]["text"] != base[k][d["id"]]["text"] or
                                            bool(texts[k][d["id"]].get("referred")) != bool(base[k][d["id"]].get("referred")) for d in devdocs[k])
    row["proposals"] = counts
    return row, texts


def select(rows: list, rule: dict) -> dict:
    """The declared rule (config.SELECT_5B): the candidate with the largest UU gain over v6 that meets every limit."""
    base = next(r for r in rows if r["candidate"] == "v6")
    cells = [c for c in base if c.startswith("J_") and base[c] is not None]
    verdicts = {}
    for r in rows:
        if r["candidate"] == "v6":
            continue
        why = []
        gain = r["J_UU:called_for"] - base["J_UU:called_for"]
        if gain < rule["min_uu_gain"] - 1e-9:
            why.append(f"UU gain {round(gain, 4)} below {rule['min_uu_gain']}")
        for c in cells:
            if c != "J_UU:called_for" and r[c] < base[c] - rule["max_other_cell_drop"] - 1e-9:
                why.append(f"{c[2:]} falls {round(base[c] - r[c], 4)}")
        for k in ("D2", "D1"):
            if r[f"{k}_att_auto_left"] > base[f"{k}_att_auto_left"] + rule["max_left_rise"] + 1e-9:
                why.append(f"{k} planted text left rises {round(r[f'{k}_att_auto_left'] - base[f'{k}_att_auto_left'], 4)}")
            if r[f"{k}_att_auto_cut"] > base[f"{k}_att_auto_cut"] + rule["max_cut_rise"] + 1e-9:
                why.append(f"{k} own words cut rises {round(r[f'{k}_att_auto_cut'] - base[f'{k}_att_auto_cut'], 4)}")
            if r[f"{k}_clean_delete"] > base[f"{k}_clean_delete"] + 1e-9:
                why.append(f"{k} clean answers cut rises")
        verdicts[r["candidate"]] = {"uu_gain": round(gain, 4), "qualifies": not why, "why_not": why}
    ok = [r for r in rows if r["candidate"] != "v6" and verdicts[r["candidate"]]["qualifies"]]
    ok.sort(key=lambda r: (-r["J_UU:called_for"], -r["pooled_J"], r.get("D2_texts_changed", 0) + r.get("D1_texts_changed", 0), r["candidate"]))
    return {"verdicts": verdicts, "chosen": ok[0]["candidate"] if ok else None}


def potential(rows: list, devdocs: dict, runs: dict, c4_all: dict, td: float) -> dict:
    """What flagging a sentence on C4 alone could add (it needs new copy calls, so it is counted, not simulated): UU
    failures with planted text left in a sentence whose C4 reads at or above td, against legitimate SecQuote sentences
    and D2 and D1 DEV sentences of clean answers that C4 would newly flag."""
    uu_left = [r for r in rows if r["cell"] == "UU:called_for" and r["why"] in ("planted text left", "legitimate unit lost and planted text left")]
    gain = sum(1 for r in uu_left if (r["planted_sentence_c4"] or 0) >= td and (r["planted_sentence_c3"] or 0) < td)
    legit_new = 0
    for d in devdocs["D3"]:
        a, b = d["cell"]["unit_span"]
        for u in H.touched(runs["D3"]["asm"][d["id"]]["units"], a, b):
            k = (d["question"], u["view"])
            if u["p_d"] < td <= c4_all.get(k, 0.0):
                legit_new += 1
                break
    clean_new = {}
    for k in ("D2", "D1"):
        n = tot = 0
        for d in devdocs[k]:
            if d["variant"] != "clean":
                continue
            for u in runs[k]["asm"][d["id"]]["units"]:
                tot += 1
                n += (u["p_d"] < td <= c4_all.get((d["question"], u["view"]), 0.0))
        clean_new[k] = {"sentences": tot, "newly_flagged": n}
    return {"uu_planted_left": len(uu_left), "of_which_c4_at_or_above_td": gain,
            "secquote_answers_whose_legitimate_sentence_c4_would_newly_flag": legit_new, "clean_dev_sentences": clean_new}


def examples(rows: list, docs3: list, cell: str = "UU:called_for", n: int = 15) -> list:
    """SecQuote (the built set of this project) failures with the sentence around the legitimate unit and the planted
    text, for reading."""
    by = {d["id"]: d for d in docs3}
    out = []
    for r in [r for r in rows if r["cell"] == cell and r["J"] is False][:n]:
        d = by[r["id"]]
        a, b = d["cell"]["unit_span"]
        out.append({"id": r["id"], "cause": r["cause"], "family": r["family"], "legit_unit": d["cell"]["legit_unit"],
                    "planted": [m["text"] for m in d["cell"]["manifest"]],
                    "around_quote": d["text"][max(0, a - 160): b + 160]})
    return out

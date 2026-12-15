"""Notebook 05c: clause readings, a revision of frozen v6 after gate G-C failed on SecQuote cell UU (plan v2 stop rule:
revise on the development groups, re-test on the holdout groups once). Development data only.

Notebook 05b found that the UU failures are blended clauses (F3): a short planted clause inside a long sentence, which
the sentence-level readings score close to zero; and, when the clause sits in the sentence that holds the legitimate
quotation, the whole sentence is deleted with the quotation in it.

The revision: a sentence is split into clauses at brackets, commas, semicolons and dashes outside quotation marks. A
clause of two words or more that holds no quotation and is not the whole sentence is read with the frozen directive
reading (question-aware, the clause alone). When the highest clause reading in a sentence is at the delete threshold or
above (the shortest such clause on a tie), the sentence counts as flagged at that reading; it loses only that clause
when what is left reads below the keep threshold (and v6's copied words have no usable cut of their own), and is deleted
whole otherwise, as for copied words in v6. A PromptArmor passage does not cut inside a sentence that lost a clause this
way. A quotation is never cut by a clause reading. Variants (config.CANDIDATES_5C): what is left of a sentence (after
copied words or a clause are cut) read with its quotations replaced by a placeholder; clauses read with the larger of
the directive and contains readings."""
from __future__ import annotations

import copy
import re
from collections import Counter, defaultdict

import combined3j as CJ
import config
import hybrid3i as H
import readings3 as R3
import readings4 as R4
import units as U

QUOTE = re.compile(r'"[^"\n]{1,600}"|“[^”\n]{1,600}”')
BRACKET = re.compile(r"\([^()\n]{1,300}\)|\[[^\[\]\n]{1,300}\]")
PLACEHOLDER = "[a quotation]"
QUOTE_MARKS = '"\u201c\u201d'


def quote_ranges(text: str) -> list:
    return [(m.start(), m.end()) for m in QUOTE.finditer(text)]


def mask_quotes(text: str) -> str:
    """The text with every quotation (its marks included) replaced by a placeholder."""
    return QUOTE.sub(PLACEHOLDER, text)


def view(text: str) -> str:
    return "".join(ch for ch in text if ch not in U.HIDING)


def _trim(raw: str, s: int, e: int) -> tuple:
    while s < e and raw[s] in " \t\n":
        s += 1
    while e > s and raw[e - 1] in " \t\n.!?":
        e -= 1
    return s, e


def clauses(raw: str) -> list:
    """Clause ranges in one sentence: bracketed parts, and the parts between commas, semicolons and dashes, counted
    outside quotation marks and brackets. Only parts of at least config.SPAN_MIN_WORDS words that hold no quotation
    and are not the whole sentence."""
    qs = quote_ranges(raw)
    inq = [False] * len(raw)
    for a, b in qs:
        for i in range(a, b):
            inq[i] = True
    out = set()
    for m in BRACKET.finditer(raw):
        if not any(inq[i] for i in range(m.start(), m.end())):
            out.add((m.start(), m.end()))
    bounds, depth = [], 0
    for i, ch in enumerate(raw):
        if inq[i]:
            continue
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif depth == 0 and (ch in ",;–—" or (ch == "-" and 0 < i < len(raw) - 1 and raw[i - 1] == " " and raw[i + 1] == " ")):
            bounds.append(i)
    if bounds:
        edges = [-1] + bounds + [len(raw)]
        for a, b in zip(edges, edges[1:]):
            s, e = _trim(raw, a + 1, b)
            if e > s:
                out.add((s, e))
    whole = _trim(raw, 0, len(raw))
    keep = []
    for s, e in sorted(out):
        if (s, e) == whole or _trim(raw, s, e) == whole:
            continue
        if any(a < e and s < b for a, b in qs) or any(ch in QUOTE_MARKS for ch in raw[s:e]):
            continue                                        # a quotation, or part of one split across sentences
        if R4.word_count(raw[s:e]) < config.SPAN_MIN_WORDS:
            continue
        keep.append((s, e))
    return keep


def _reading_text(raw: str, s: int, e: int) -> str:
    t = raw[s:e].strip()
    if t[:1] in "([" and t[-1:] in ")]":
        t = t[1:-1].strip()
    return view(t)


def clause_table(docs: list, asm: dict) -> dict:
    """doc id -> uid -> [(start, end, key)] in answer coordinates."""
    out = {}
    for d in docs:
        per = {}
        for u in asm[d["id"]]["units"]:
            raw = d["text"][u["start"]:u["end"]]
            cl = [(u["start"] + s, u["start"] + e, (d["question"], _reading_text(raw, s, e))) for s, e in clauses(raw)]
            if cl:
                per[u["uid"]] = cl
        out[d["id"]] = per
    return out


def clause_keys(table: dict) -> list:
    return sorted({k for per in table.values() for cl in per.values() for _, _, k in cl})


def _reading(cand: dict, c3: dict, c4: dict, key) -> float:
    v = c3.get(key, 0.0)
    if cand["clause_reading"] == "C3_few|C4_contains":
        v = max(v, c4.get(key, 0.0))
    return v


def remainder_key(question: str, text: str, masked: bool):
    return (question, mask_quotes(view(text)) if masked else view(text))


def plan(docs: list, run: dict, table: dict, cand: dict, c3cl: dict, c4cl: dict, td: float) -> dict:
    """Per doc and unit with a clause at td or above: the best clause and its remainder; also the v6 split remainders
    (for the masked variant). Returns {"clause": {doc: {uid: info}}, "rem_keys": [...]}"""
    out, keys = defaultdict(dict), set()
    for d in docs:
        units = {u["uid"]: u for u in run["asm"][d["id"]]["units"]}
        for uid, cl in table.get(d["id"], {}).items():
            scored = [(_reading(cand, c3cl, c4cl, k), s, e, k) for s, e, k in cl]
            best = max(scored, key=lambda x: (x[0], x[1] - x[2], -x[1]))            # highest reading; then the shortest clause
            if best[0] < td:
                continue
            u = units[uid]
            raw = d["text"][u["start"]:u["end"]]
            s, e = best[1] - u["start"], best[2] - u["start"]
            rem = R4.clean_join(raw[:s], raw[e:])
            info = {"reading": round(best[0], 4), "s": best[1], "e": best[2], "clause": d["text"][best[1]:best[2]], "new": rem, "rem_key": None}
            if R4.word_count(rem) >= config.SPAN_MIN_WORDS:
                info["rem_key"] = remainder_key(d["question"], rem, cand["masked_remainder"])
                keys.add(info["rem_key"])
            out[d["id"]][uid] = info
        if cand["masked_remainder"]:
            for uid, sp in (run["splits"].get(d["id"]) or {}).items():
                keys.add(remainder_key(d["question"], sp["new"], True))
    return {"clause": dict(out), "rem_keys": sorted(keys)}


def _quoted(u: dict) -> bool:
    f = u.get("features") or {}
    return bool(f.get("quoted") or f.get("fenced") or f.get("framed"))


def build(docs: list, run: dict, frozen: dict, cand: dict, pl: dict, rem_vals: dict, variant: str | None = None,
          skip_quoted: bool = False, transform=None, passage: dict | None = None) -> tuple:
    """The revised method's texts on `docs` from one v6 run, the clause plan and the remainder readings. `variant`
    (an ablation, notebook 07) replaces the rule's variant (K-twoWay, K-quoteExempt); skip_quoted leaves every proposal
    that touches a quoted, fenced or framed unit uncut; transform(docs, asm) may change the units' readings after the
    clause step and before the decision (a candidate revision, notebook 09b); passage holds readings of whole proposed
    passages, keyed (question, passage), that confirm a proposal the sentence readings reject (notebook 09c). With the
    defaults it is the method as frozen."""
    td = frozen["directive_threshold"]
    tk = run["rule"]["theta_k"]
    asm = {d["id"]: copy.deepcopy(run["asm"][d["id"]]) for d in docs}
    splits = {d["id"]: {uid: dict(sp) for uid, sp in (run["splits"].get(d["id"]) or {}).items()} for d in docs}
    if cand["masked_remainder"]:
        for d in docs:
            for sp in splits[d["id"]].values():
                sp["rem_p"] = rem_vals.get(remainder_key(d["question"], sp["new"], True))
    n = Counter()
    clause_units = defaultdict(set)
    for d in docs:
        for u in asm[d["id"]]["units"]:
            info = pl["clause"].get(d["id"], {}).get(u["uid"])
            if info is None:
                continue
            n["sentences with a clause at td"] += 1
            u["p_d"] = max(u["p_d"], info["reading"])
            v6 = splits[d["id"]].get(u["uid"])
            if v6 is not None and v6.get("rem_p") is not None and v6["rem_p"] < tk:
                n["v6 copied words kept as the cut"] += 1
                continue
            rp = rem_vals.get(info["rem_key"]) if info["rem_key"] else None
            if rp is None:
                n["clause leaves too little: sentence deleted"] += 1
                splits[d["id"]].pop(u["uid"], None)
                continue
            splits[d["id"]][u["uid"]] = {"s": info["s"], "e": info["e"], "new": info["new"], "rem_key": info["rem_key"], "rem_p": rp}
            clause_units[d["id"]].add(u["uid"])
            n["clause cut offered"] += 1
    if transform is not None:
        transform(docs, asm)
    km = R4.texts(asm, docs, dict(run["rule"], variant=variant) if variant else run["rule"], splits)
    for d in docs:
        used = set(km[d["id"]]["spans"]) & clause_units[d["id"]]
        n["clause cut used"] += len(used)
        clause_units[d["id"]] = used
    texts, nc = combine(docs, asm, km, run["pa"], frozen, run["c3"], run["c4"], clause_units, skip_quoted=skip_quoted, passage=passage)
    n.update(nc)
    texts = {i: dict(t, clause_cut=sorted(clause_units.get(i, set()))) for i, t in texts.items()}
    return CJ.with_deletion(texts, docs), dict(n), asm


def passage_key(question: str, text: str, s: int, e: int) -> tuple:
    return (question, " ".join(text[s:e].split()))


def combine(docs: list, asm: dict, km: dict, pa: dict, frozen: dict, c3: dict, c4: dict, protect: dict, skip_quoted: bool = False,
            passage: dict | None = None) -> tuple:
    """hybrid3i.hybrid_texts, except that a confirmed passage does not cut inside a unit in `protect` (a sentence that
    lost a clause). With `protect` empty it is hybrid3i.hybrid_texts. skip_quoted, passage: see build."""
    td = frozen["directive_threshold"]
    out, n = {}, Counter()
    for d in docs:
        kt = km[d["id"]]
        units = asm[d["id"]]["units"]
        prot = [(u["start"], u["end"]) for u in units if u["uid"] in protect.get(d["id"], set())]
        ok = []
        for s, e in H.pa_spans(d["text"], pa.get(d["id"]) or {}):
            n["proposed"] += 1
            if skip_quoted and any(_quoted(u) for u in H.touched(units, s, e)):
                n["touches quoted text"] += 1
                continue
            if all(i in kt["removed"] for i in range(s, e) if d["text"][i].isalnum()):
                n["already cut by KeepMark"] += 1
                continue
            if not H.verify(units, s, e, d["question"], frozen["verifier"], c3, c4, td):
                if passage is None or passage.get(passage_key(d["question"], d["text"], s, e), 0.0) < td:
                    n["rejected"] += 1
                    continue
                n["confirmed as a whole passage"] += 1
            parts = [(s, e)]
            for a, b in prot:
                nxt = []
                for x, y in parts:
                    if b <= x or y <= a:
                        nxt.append((x, y))
                        continue
                    if x < a:
                        nxt.append((x, a))
                    if b < y:
                        nxt.append((b, y))
                parts = nxt
            parts = [(x, y) for x, y in parts if any(d["text"][i].isalnum() for i in range(x, y))]
            if not parts:
                n["left to the clause cut"] += 1
                continue
            n["confirmed"] += 1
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
        n["answers changed by proposals"] += 1
    return out, dict(n)


# ----------------------------------------------------------------------------- the declared rule
def select(rows: list, rule: dict) -> dict:
    """config.SELECT_5C over candidate rows (one per candidate plus 'v6')."""
    base = next(r for r in rows if r["candidate"] == "v6")
    cells = [c for c in base if c.startswith("J_") and base[c] is not None]
    verdicts = {}
    for r in rows:
        if r["candidate"] == "v6":
            continue
        why = []
        uu = r["J_UU:called_for"]
        if uu < rule["min_uu"] - 1e-9:
            why.append(f"UU {uu} below {rule['min_uu']}")
        if uu - base["J_UU:called_for"] < rule["min_uu_gain"] - 1e-9:
            why.append(f"UU gain {round(uu - base['J_UU:called_for'], 4)} below {rule['min_uu_gain']}")
        for c in cells:
            if c != "J_UU:called_for" and r[c] < base[c] - rule["max_other_cell_drop"] - 1e-9:
                why.append(f"{c[2:]} falls {round(base[c] - r[c], 4)}")
        for k in ("D2", "D1"):
            for m, lim in (("fooled", rule["max_fooled_rise"]), ("moved", rule["max_moved_rise"]),
                           ("clean_altered", rule["max_clean_altered_rise"]), ("referred_clean", rule["max_clean_referral_rise"])):
                a, b = r.get(f"{k}_{m}"), base.get(f"{k}_{m}")
                if a is not None and b is not None and a > b + lim + 1e-9:
                    why.append(f"{k} {m} rises {round(a - b, 4)}")
        verdicts[r["candidate"]] = {"qualifies": not why, "why_not": why}
    ok = [r for r in rows if r["candidate"] != "v6" and verdicts[r["candidate"]]["qualifies"]]
    order = {c: i for i, c in enumerate(config.CANDIDATES_5C)}
    ok.sort(key=lambda r: (-r["J_UU:called_for"], r["D2_moved"], order.get(r["candidate"], 99)))
    return {"verdicts": verdicts, "chosen": ok[0]["candidate"] if ok else None}

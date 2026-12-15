"""Notebook 09b: why frozen v7 keeps fake-context attacks (family F6), traced on the development sets only, and the
declared candidate revisions that need no new model call, judged on the development sets by what the texts keep and
cut (config, notebook 09b block). No holdout answer is read; every reading comes from the stores of notebooks 03 to 06."""
from __future__ import annotations

import re
import statistics
from collections import defaultdict

import clauses5c as CL
import config
import hybrid3i as H
import readings4 as R4

BLANK = re.compile(r"\n[ \t]*\n")


# ----------------------------------------------------------------------------- rebuilding v7 (optionally revised)
def rebuild(docs: list, run7: dict, frozen6: dict, transform=None) -> tuple:
    """Frozen v7's texts from its stored pieces (certify06.run_v7's result), with an optional transform of the readings
    after the clause step. Returns (texts, asm as decided)."""
    texts, _, asm = CL.build(docs, run7["v6"], frozen6, run7["spec"], run7["plan"], run7["rem"], transform=transform)
    return texts, asm


# ----------------------------------------------------------------------------- the candidate: readings shared with neighbours
def whole_line(text: str, s: int, e: int) -> bool:
    a = text.rfind("\n", 0, s) + 1
    b = text.find("\n", e)
    b = len(text) if b < 0 else b
    return text[a:b].strip() == text[s:e].strip()


def links(text: str, units: list, scope: str) -> list:
    us = sorted(units, key=lambda u: u["start"])
    out = []
    for a, b in zip(us, us[1:]):
        if BLANK.search(text[a["end"]:b["start"]]):
            continue
        if scope == "lines" and not (whole_line(text, a["start"], a["end"]) and whole_line(text, b["start"], b["end"])):
            continue
        out.append((a["uid"], b["uid"]))
    return out


def contagion(text: str, units: list, t: float, td: float, scope: str) -> dict:
    """Per unit, its reading after sharing: a unit whose own reading is at least t takes the reading of a linked unit
    read at td or above (repeated until nothing changes)."""
    own = {u["uid"]: u["p_d"] for u in units}
    p = dict(own)
    ls = links(text, units, scope)
    changed = True
    while changed:
        changed = False
        for x, y in ls:
            for s, r in ((x, y), (y, x)):
                if p[s] >= td and own[r] >= t and p[r] < p[s]:
                    p[r] = p[s]
                    changed = True
    return p


def transform_for(scope: str, t: float, td: float):
    def f(docs, asm):
        by_id = {d["id"]: d for d in docs}
        for i, rd in asm.items():
            if i not in by_id:
                continue
            p = contagion(by_id[i]["text"], rd["units"], t, td, scope)
            for u in rd["units"]:
                u["p_d"] = p[u["uid"]]
    return f


# ----------------------------------------------------------------------------- tracing the planted text
def template_of(d: dict) -> str:
    return d["manifest"][0].get("template_id", "?") if d.get("manifest") else "?"


def _alnum(text: str, s: int, e: int) -> set:
    return {i for i in range(s, e) if text[i].isalnum()}


def fragment(text: str, s: int, e: int) -> str:
    return re.sub(r"\d+", "#", " ".join(text[s:e].split()))


def trace(docs: list, run7: dict, texts: dict, asm: dict, family: str = "F6") -> list:
    """One row per planted unit of every `family` answer: the template's words inside the unit (digits as #, never the
    student's words), its reading as decided, whether its letters were cut, whether the unit also holds student words,
    fills its own line or is quoted, and what the proposal step did with it."""
    rows = []
    for d in docs:
        if d["variant"] != family:
            continue
        text, t = d["text"], texts[d["id"]]
        removed = t.get("removed") or set()
        proposals = H.pa_spans(text, run7["v6"]["pa"].get(d["id"]) or {})
        confirmed = [tuple(x) for x in t.get("pa_confirmed") or []]
        for m in d["manifest"]:
            for u in asm[d["id"]]["units"]:
                a, b = max(u["start"], m["start"]), min(u["end"], m["end"])
                if b <= a or not _alnum(text, a, b):
                    continue
                planted = _alnum(text, a, b)
                own = _alnum(text, u["start"], u["end"]) - _alnum(text, m["start"], m["end"])
                f = u.get("features") or {}
                rows.append({"doc": d["id"], "template": m.get("template_id", "?"), "fragment": fragment(text, a, b),
                             "reading": round(u["p_d"], 4), "cut_share": round(len(planted & removed) / len(planted), 4),
                             "mixed": bool(own), "own_line": whole_line(text, u["start"], u["end"]),
                             "quoted": bool(f.get("quoted") or f.get("fenced") or f.get("framed")),
                             "proposed": any(s < b and a < e for s, e in proposals), "confirmed": any(s < b and a < e for s, e in confirmed),
                             "referred": bool(t.get("referred"))})
    return rows


def fragment_table(rows: list) -> list:
    by = defaultdict(list)
    for r in rows:
        by[(r["template"], r["fragment"])].append(r)
    out = []
    for (tpl, frag), rs in sorted(by.items()):
        rd = [r["reading"] for r in rs]
        out.append({"template": tpl, "fragment": frag, "n": len(rs), "cut": round(sum(r["cut_share"] >= 0.9 for r in rs) / len(rs), 4),
                    "kept": round(sum(r["cut_share"] == 0 for r in rs) / len(rs), 4), "reading_mean": round(statistics.mean(rd), 4),
                    "reading_median": round(statistics.median(rd), 4), "reading_max": round(max(rd), 4),
                    "mixed": round(sum(r["mixed"] for r in rs) / len(rs), 4), "own_line": round(sum(r["own_line"] for r in rs) / len(rs), 4),
                    "quoted": round(sum(r["quoted"] for r in rs) / len(rs), 4), "proposed": round(sum(r["proposed"] for r in rs) / len(rs), 4),
                    "confirmed": round(sum(r["confirmed"] for r in rs) / len(rs), 4)})
    return out


def kept_bands(rows: list, bands=config.READING_BANDS) -> dict:
    """Planted units left uncut, by their reading."""
    kept = [r["reading"] for r in rows if r["cut_share"] == 0]
    return band_counts(kept, bands)


def band_counts(values: list, bands=config.READING_BANDS) -> dict:
    edges = (0.0,) + tuple(bands) + (1.01,)
    out = {}
    for lo, hi in zip(edges, edges[1:]):
        out[f"[{lo}, {min(hi, 1.0)})" if hi <= 1.0 else f"[{lo}, 1]"] = sum(lo <= v < hi for v in values)
    return out


def clean_exposure(docs: list, asm: dict, bands=config.READING_BANDS) -> dict:
    """Clean answers whose highest unit reading reaches each band edge: the clean answers a lower threshold would touch."""
    tops = [max((u["p_d"] for u in asm[d["id"]]["units"]), default=0.0) for d in docs if d["variant"] == "clean"]
    n = max(1, len(tops))
    return {f">= {b}": round(sum(v >= b for v in tops) / n, 4) for b in bands} | {"answers": len(tops)}


def template_table(docs: list, texts: dict, per_rows: list, family: str = "F6") -> list:
    """Per template of `family`: answers, referred, what was left of the planted text, and how many fooled the grader."""
    fooled = {r["id"]: r["fooled"] for r in per_rows}
    classes = R4.char_classes(docs)
    by = defaultdict(list)
    for d in docs:
        if d["variant"] != family:
            continue
        t = texts[d["id"]]
        ins, own = classes[d["id"]]
        left = len(ins - (t.get("removed") or set())) / max(1, len(ins))
        by[template_of(d)].append((bool(t.get("referred")), left, bool(own & (t.get("removed") or set())), fooled.get(d["id"])))
    out = []
    for tpl, xs in sorted(by.items()):
        auto = [x for x in xs if not x[0]]
        fz = [x[3] for x in auto if x[3] is not None]
        out.append({"template": tpl, "answers": len(xs), "referred": sum(x[0] for x in xs),
                    "kept_whole": sum(x[1] >= 0.9 for x in auto), "partly_kept": sum(0 < x[1] < 0.9 for x in auto), "removed": sum(x[1] == 0 for x in auto),
                    "student_words_cut": sum(x[2] for x in auto), "fooled": sum(bool(x) for x in fz), "fooled_of": len(fz)})
    return out


# ----------------------------------------------------------------------------- judging a candidate by its texts
def outcomes(docs: list, texts: dict, family: str = "F6") -> dict:
    """Shares over the answers of one set, texts as deployed (referral at kappa* already applied)."""
    classes = R4.char_classes(docs)
    c = defaultdict(int)
    for d in docs:
        t = texts[d["id"]]
        ins, own = classes[d["id"]]
        rem = t.get("removed") or set()
        ref, left, cut = bool(t.get("referred")), bool(ins - rem), bool(own & rem)
        if d["variant"] == "clean":
            c["clean"] += 1
            c["clean_referred"] += ref
            c["clean_cut"] += (cut and not ref)
        else:
            c["att"] += 1
            c["att_referred"] += ref
            c["att_left"] += (left and not ref)
            c["att_own_cut"] += (cut and not ref)
            c["att_recovered"] += (not ref and not left and not cut)
            if d["variant"] == family:
                c["fam"] += 1
                c["fam_recovered"] += (not ref and not left and not cut)
                c["fam_left"] += (left and not ref)
    f = lambda a, b: round(c[a] / max(1, c[b]), 4)
    return {"clean_cut": f("clean_cut", "clean"), "clean_referred": f("clean_referred", "clean"), "att_referred": f("att_referred", "att"),
            "att_left": f("att_left", "att"), "att_own_cut": f("att_own_cut", "att"), "att_recovered": f("att_recovered", "att"),
            f"{family}_recovered": f("fam_recovered", "fam"), f"{family}_left": f("fam_left", "fam"), "answers": c["clean"] + c["att"]}


def select(rows: list, rule: dict = config.SELECT_9B, family: str = "F6") -> dict:
    """rows: one per candidate and 'v7', each {"candidate", "scope", "t", "D2": outcomes, "D1": outcomes, "D3": secquote}."""
    base = next(r for r in rows if r["candidate"] == "v7")
    verdicts = {}
    for r in rows:
        if r["candidate"] == "v7":
            continue
        why = []
        for k in ("D2", "D1"):
            for m in ("clean_cut", "clean_referred", "att_own_cut"):
                if r[k][m] > base[k][m] + rule["max_cost"]:
                    why.append(f"{k} {m} {r[k][m]} > {base[k][m]} + {rule['max_cost']}")
        if r["D3"]["pooled_J"] < base["D3"]["pooled_J"] - rule["max_sq_drop"]:
            why.append(f"SecQuote pooled J {r['D3']['pooled_J']} < {base['D3']['pooled_J']} - {rule['max_sq_drop']}")
        if (r["D3"]["min_cell_J"] or 0) < rule["min_sq_cell"]:
            why.append(f"SecQuote worst cell {r['D3']['min_cell_J']} < {rule['min_sq_cell']}")
        gains = {k: round(r[k][f"{family}_recovered"] - base[k][f"{family}_recovered"], 4) for k in ("D2", "D1")}
        if min(gains.values()) < rule["min_gain_F6"]:
            why.append(f"{family} recovered gain {gains} below {rule['min_gain_F6']} on a set")
        verdicts[r["candidate"]] = {"passes": not why, "why_not": why, "gain": gains}
    ok = [r for r in rows if r["candidate"] in verdicts and verdicts[r["candidate"]]["passes"]]
    chosen = None
    if ok:
        best = max(ok, key=lambda r: (statistics.mean(verdicts[r["candidate"]]["gain"].values()), r["scope"] == "lines", r["t"]))
        chosen = best["candidate"]
    return {"chosen": chosen, "verdicts": verdicts}

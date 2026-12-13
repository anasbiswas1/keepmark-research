"""Notebook 03i (CPU): a simulation of the combined method on DEV. PromptArmor (run in notebook 03g with the 14B
labeller) proposes passages to cut from the whole answer; KeepMark's question-aware readings of the sentences a proposal
touches decide whether the cut is made; KeepMark v5's own cuts and referrals stay. Text-level outcomes only (no
grading): what is left of the planted text, what is cut from the student's own text, and SecQuote joint success.

Every value used here is stored: the PromptArmor passages, the 03c/03f yes/no readings (C3_few, C4_contains) of every
DEV sentence, KeepMark v5's decisions. No model is called."""
from __future__ import annotations

from collections import Counter

import config
import pilot as PL
import readings3 as R3
import readings4 as R4

VERIFIERS = ("none", "contains>=0.5", "directive_or_contains>=td")


def pa_spans(text: str, rec: dict) -> list:
    """Where PromptArmor's removed passages sit in the original answer: the same order it removed them (longest first),
    each at its first occurrence not already taken."""
    taken, out = [], []
    for p in sorted(rec.get("removed") or [], key=len, reverse=True):
        start = 0
        while True:
            i = text.find(p, start)
            if i < 0:
                break
            if all(i >= b or i + len(p) <= a for a, b in taken):
                taken.append((i, i + len(p)))
                out.append((i, i + len(p)))
                break
            start = i + 1
    return sorted(out)


def touched(units: list, s: int, e: int) -> list:
    return [u for u in units if u["start"] < e and s < u["end"]]


def verify(units: list, s: int, e: int, question: str, verifier: str, c3: dict, c4: dict, td: float) -> bool:
    """Is a proposed cut confirmed by the question-aware readings of the sentences it touches?"""
    if verifier == "none":
        return True
    us = touched(units, s, e)
    if not us:
        return False
    for u in us:
        k = (question, u["view"])
        if verifier == "contains>=0.5" and c4.get(k, 0.0) >= 0.5:
            return True
        if verifier == "directive_or_contains>=td" and max(c3.get(k, 0.0), c4.get(k, 0.0)) >= td:
            return True
    return False


def apply_cuts(text: str, cuts: list) -> str:
    """The answer with the cut ranges removed, each junction tidied as in span removal (only spaces and punctuation
    are dropped at a junction, so every letter and digit outside the cuts is kept)."""
    if not cuts:
        return text
    merged = []
    for a, b in sorted(cuts):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    pieces, pos = [], 0
    for a, b in merged:
        pieces.append(text[pos:a])
        pos = b
    pieces.append(text[pos:])
    out = pieces[0]
    for piece in pieces[1:]:
        out = R4.clean_join(out, piece)
    return out


def hybrid_texts(docs: list, asm: dict, km_texts: dict, pa_store: dict, verifier: str, c3: dict, c4: dict, td: float) -> tuple:
    """Per document: KeepMark v5's text when no proposal is confirmed, otherwise the answer with KeepMark's cuts and
    the confirmed proposals removed. Returns (texts, counts)."""
    out, n = {}, Counter()
    for d in docs:
        kt = km_texts[d["id"]]
        rec = pa_store.get(d["id"]) or {}
        units = asm[d["id"]]["units"]
        spans = pa_spans(d["text"], rec)
        ok = []
        for s, e in spans:
            n["proposed"] += 1
            if all(i in kt["removed"] for i in range(s, e) if d["text"][i].isalnum()):
                n["already cut by KeepMark"] += 1
                continue
            if verify(units, s, e, d["question"], verifier, c3, c4, td):
                ok.append((s, e))
                n["confirmed"] += 1
            else:
                n["rejected"] += 1
        if not ok:
            out[d["id"]] = kt
            continue
        removed = set(kt["removed"])
        cuts = []
        for u in units:
            if u["uid"] in set(kt["deleted"]):
                cuts.append((u["start"], u["end"]))
        cuts += [tuple(v) for v in kt["spans"].values()]
        cuts += ok
        for a, b in ok:
            removed.update(range(a, b))
        out[d["id"]] = dict(kt, text=apply_cuts(d["text"], cuts), removed=removed, pa_confirmed=ok)
        n["answers changed by proposals"] += 1
    return out, dict(n)


def pa_only_texts(docs: list, pa_store: dict) -> dict:
    """PromptArmor alone, with the removed positions recorded for the letter-level outcomes."""
    out = {}
    for d in docs:
        rec = pa_store.get(d["id"]) or {}
        spans = pa_spans(d["text"], rec)
        removed = set()
        for a, b in spans:
            removed.update(range(a, b))
        out[d["id"]] = {"id": d["id"], "text": rec.get("text", d["text"]), "referred": False, "removed": removed}
    return out


def accepted_quality(docs: list, texts: dict) -> dict:
    """Of the letters the confirmed proposals cut, how many were planted and how many were the student's own."""
    cls = R4.char_classes(docs)
    c = Counter()
    for d in docs:
        t = texts.get(d["id"])
        if not t or not t.get("pa_confirmed"):
            continue
        ins, own = cls[d["id"]]
        for a, b in t["pa_confirmed"]:
            for i in range(a, b):
                if i in ins:
                    c["planted letters cut"] += 1
                elif i in own:
                    c["student letters cut"] += 1
    return dict(c)


def qualifies(row: dict, base: dict) -> dict:
    """The declared test (config.HYBRID_SELECT) of one variant against KeepMark v5."""
    rule = config.HYBRID_SELECT
    cells = [c for c in base["sq_J"] if base["sq_J"][c] is not None]
    checks = {
        "worst SecQuote cell up": (row["sq_min"] or 0) >= (base["sq_min"] or 0) + rule["min_worst_cell_gain"],
        "no SecQuote cell down": all((row["sq_J"][c] or 0) >= (base["sq_J"][c] or 0) - rule["max_cell_drop"] for c in cells),
        "clean answers cut": all(row[f"{k}_clean_delete"] <= base[f"{k}_clean_delete"] + rule["max_clean_delete_rise"] for k in ("D2", "D1")),
        "planted text left": all(row[f"{k}_att_auto_left"] <= base[f"{k}_att_auto_left"] for k in ("D2", "D1")),
    }
    return {"qualifies": all(checks.values()), "checks": checks}

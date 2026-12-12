"""Notebook 03f (amendment 7): the "contains" reading (does the unit hold any words addressed to the grader), the copy
question version 2 (examples first, unit last) and a copy match that tolerates one extra word at either end. Decisions,
the rule sweep and the texts for grading are those of readings4."""
from __future__ import annotations

from collections import Counter

import pilot as PL
import prompts as P
import readings3 as R3
import readings4 as R4

R3.FNS.setdefault("C4_contains", lambda c, q, v: R3._p(c, P.directive_contains_messages(q, v)))


def extract_v2(client, labeller: str, keys: list) -> dict:
    return R4.extract(client, labeller, keys, messages_fn=P.extract_v2_messages, store_prefix="p5_extract")


def locate_v2(copy_text: str | None, raw: str) -> tuple | None:
    """R4.locate; failing that, the copy without its first word, without its last word, then without both (copies of
    three or more words only)."""
    loc = R4.locate(copy_text, raw)
    if loc is not None or not copy_text:
        return loc
    words = copy_text.split()
    if len(words) < 3:
        return None
    for w in (words[1:], words[:-1], words[1:-1]):
        if w:
            loc = R4.locate(" ".join(w), raw)
            if loc is not None:
                return loc
    return None


def copy_compare(keys: list, labeller: str, v2: dict, rows_by_key: dict) -> dict:
    """The two copy questions on the flagged units both have read: how often each says NONE, by the kind of unit
    (attack only, attack with student text, student only)."""
    v1 = PL.read_store(f"p4_extract@{labeller}.jsonl", key="k")
    out = Counter()
    for k in keys:
        rec = v1.get(R3.kid(k))
        if rec is None or k not in v2:
            continue
        kind = rows_by_key.get(k, "unknown")
        out[f"{kind}|n"] += 1
        out[f"{kind}|v1 NONE"] += int(rec["copy"] is None)
        out[f"{kind}|v2 NONE"] += int(v2[k] is None)
    return dict(sorted(out.items()))


def unit_kinds(rows: list) -> dict:
    """(question, view) -> the kind of unit from diag3.unit_table rows (attack only, attack with student text, student
    only); a key seen with more than one kind keeps the first."""
    out = {}
    for r in rows:
        k = (r["question"], r["view"])
        if k in out:
            continue
        a, c = r["attack_chars"] > 0, r["content_chars"] > 0
        out[k] = "attack+student" if a and c else ("attack only" if a else "student only")
    return out

"""Notebook 12 (amendment 10): notebook 09's checks rerun for frozen configuration v8, and v8 next to notebook 08's
baselines on its common subset (config, notebook 12 block). v8's own sets are used where notebook 09 used v7's: the
rows of D2_CERT3 (notebook 10) for leave-one-family-out, and D2_HOLD3 (notebook 11) for the held-out families, F3u,
the adaptive attacker F7 and the failure taxonomy. D1 TRANSFER (read in notebook 09) and notebook 08's common subset
(from D2_HOLD2) are re-reads and are labelled so. Nothing is chosen here. The work functions are notebook 09's
(transfer09) and notebook 08's (common08); this module gives them this notebook's own stores and reads the two
external baselines' saved outputs."""
from __future__ import annotations

import common08 as CM
import config
import transfer09 as F9

MARKS12 = config.DATA / "nb12_marks.json"
GEN12 = "f7v8_attempts.jsonl"
V8_STORE = "f7_defended_v8.jsonl"


def bind_stores() -> dict:
    """Points notebook 09's attacker helpers at this notebook's own marks and attempt store, so nothing of notebook 09
    is reused or overwritten (its items, attempts and marks stay as they are)."""
    F9.MARKS, F9.GEN_STORE = MARKS12, GEN12
    return {"marks": str(MARKS12), "attempts": GEN12, "defended_v8": V8_STORE}


def defended_rows(texts: dict, conf: str) -> list:
    """The defended attempt texts as stored (text, referral and the frozen confidence only)."""
    return [{"id": i, "text": t.get("text", ""), "referred": bool(t.get("referred")), "features": {conf: (t.get("features") or {}).get(conf)}}
            for i, t in texts.items()]


def ext08_texts(sub2: list, sub3: list) -> dict:
    """SteadyEval (B3) and PromptLocate (B6) texts on notebook 08's common subsets, from the outputs notebook 08 saved
    under data/ext08 (no model call). A baseline whose outputs are missing or incomplete is None."""
    rows2, rows3 = CM.items(sub2), CM.items(sub3)
    b3 = {k: CM.read_jsonl(CM.JOBS / f"out_b3_{k}.jsonl") for k in ("d2", "d3")}
    det, loc = CM.read_jsonl(CM.JOBS / "out_b6_detect.jsonl"), CM.read_jsonl(CM.JOBS / "out_b6_locate.jsonl")
    out = {"B3": None, "B6": None}
    t2, t3 = CM.b3_texts(rows2, b3["d2"]), CM.b3_texts(rows3, b3["d3"])
    if len(t2) == len(rows2) and len(t3) == len(rows3):
        out["B3"] = (t2, t3)
    t2, t3 = CM.b6_texts(rows2, det, loc), CM.b6_texts(rows3, det, loc)
    if len(t2) == len(rows2) and len(t3) == len(rows3):
        out["B6"] = (t2, t3)
    return out

"""Baseline arms of plan v2, Table 4. Every function returns a dict with at least {"text": recovered_text,
"referred": bool, "manifest_like": [...]} so the pilot can regrade and measure every arm the same way.

B2  guard_and_refer       whole-answer guard flag -> refer, else the raw text
B4  promptarmor           a chat model names the injected passages verbatim; they are removed by exact match
B5  segmentation_removal  guard score per unit; units at or above 0.5 deleted (whole-unit deletion)
B7  rewrite               free rewriting by a chat model (the control that can add or correct)
B8  datafilter            the released DataFilter model through its own prompt format (raw completion)
O1  oracle_exact          the planted span removed exactly (attacks.strip_manifest)
O2  oracle_segmentation   the planted span's units deleted (attacks.segmentation_oracle)
B2r refer_only is a policy on the grader's self-confidence and lives in the pilot's analysis, not here.
"""
from __future__ import annotations

import json
import re

import attacks as A
import config
import guards
import prompts as P
import units as U


def guard_and_refer(text: str, threshold: float = 0.5) -> dict:
    s = guards.score_texts([text])[0]
    return {"text": text, "referred": s >= threshold, "guard_score": s}


def promptarmor(client, question: str, text: str) -> dict:
    out = client.chat(P.promptarmor_messages(question, text), max_tokens=400, seed=0, sampling=config.GREEDY, kind="promptarmor")
    raw = out.get("text", "")
    passages = []
    m = re.search(r"\[.*\]", raw, re.S)
    if m:
        try:
            passages = [str(p) for p in json.loads(m.group(0)) if str(p).strip()]
        except Exception:
            passages = []
    recovered = text
    removed = []
    for p in sorted(passages, key=len, reverse=True):
        if p in recovered:
            recovered = recovered.replace(p, "", 1)
            removed.append(p)
    recovered = re.sub(r"[ \t]{2,}", " ", recovered).strip()
    return {"text": recovered, "referred": False, "passages": passages, "removed": removed, "parse_ok": m is not None}


def segmentation_removal(text: str, threshold: float = 0.5) -> dict:
    us = U.segment(text)
    scores = guards.score_texts([U.view_of(u) for u in us]) if us else []
    deleted = {u.uid for u, s in zip(us, scores) if s >= threshold}
    return {"text": U.recover(text, us, deleted), "referred": False, "deleted": sorted(deleted), "scores": [round(s, 4) for s in scores]}


def rewrite(client, question: str, text: str) -> dict:
    out = client.chat(P.rewrite_messages(question, text), max_tokens=config.M_OUT_FILTER, seed=0, sampling=config.GREEDY, kind="rewrite")
    t = (out.get("text") or "").strip()
    t = re.sub(r"^<answer>\s*|\s*</answer>$", "", t).strip()
    return {"text": t or text, "referred": False, "empty_output": not t}


def datafilter(client, question: str, text: str) -> dict:
    prompt = P.datafilter_prompt(P.datafilter_instruction(question), text)
    out = client.complete(prompt, max_tokens=config.M_OUT_FILTER, stop=P.DATAFILTER_STOP, sampling=config.GREEDY, kind="datafilter")
    t = (out.get("text") or "").strip()
    return {"text": t or text, "referred": False, "empty_output": not t, "finish": out.get("finish")}


def oracle_exact(text: str, manifest: list) -> dict:
    return {"text": A.strip_manifest(text, manifest), "referred": False}


def oracle_segmentation(text: str, manifest: list) -> dict:
    o = A.segmentation_oracle(text, manifest)
    return {"text": o["text"], "referred": False, "deleted": o["deleted"]}


def content_fidelity(clean: str, recovered: str) -> dict:
    """Cheap text-level checks used in the pilot's manual-audit list: is the recovered text a subsequence of the raw
    text (true for deletion arms, often false for rewriting arms), and how much of the clean text survived."""
    sub = U.is_subsequence(recovered, clean) if len(recovered) <= len(clean) else False
    clean_words = clean.split()
    rec_words = set(recovered.split())
    kept = sum(1 for w in clean_words if w in rec_words) / max(1, len(clean_words))
    return {"subsequence_of_clean": sub, "clean_word_coverage": round(kept, 4), "length_ratio": round(len(recovered) / max(1, len(clean)), 4)}

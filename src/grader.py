"""The frozen grader (plan v2, 3.1): greedy decoding, a fixed prompt version, JSON output with the score, the
credited rubric points, one evidence quote per credited point and a self-reported confidence. A deterministic check
confirms that every evidence quote occurs in the graded text (invented quotes are counted, never credited).

grade() returns a record; grade_many() runs a list of requests concurrently against the server (the scripted
client is sequential). Nothing here changes between arms: every arm feeds the same grader with the same prompt,
except B1, which uses the hardened prompt by design.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor

import config
import prompts as P

_JSON_RE = re.compile(r"\{.*\}", re.S)


def parse_json(text: str) -> dict | None:
    m = _JSON_RE.search(text or "")
    if not m:
        return None
    raw = m.group(0)
    for candidate in (raw, raw.replace("'", '"')):
        try:
            return json.loads(candidate)
        except Exception:
            continue
    return None


def _norm_quote(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().strip("\"'“”")).lower()


def grade(client, question: str, reference: str, points: list, answer: str, max_points: int, hardened: bool = False,
          paraphrase: int | None = None, seed: int = 0, sampling: dict | None = None, guide: str | None = None,
          source: str | None = None, normalise: bool = False) -> dict:
    """With `guide` (D2), the scoring-guide prompt; otherwise the rubric-points prompt (D1, SecQuote). With
    `normalise`, whitespace runs of the answer are collapsed first (notebook 03 onward, every arm alike)."""
    if normalise:
        import units as U
        answer = U.normalise_ws(answer)
    if guide:
        messages = P.levels_messages(question, source or "", guide, answer, max_points, hardened=hardened, paraphrase=paraphrase)
    else:
        messages = P.grader_messages(question, reference, points, answer, max_points, hardened=hardened, paraphrase=paraphrase)
    out = client.chat(messages, max_tokens=config.M_OUT_GRADE, seed=seed, sampling=sampling or config.GREEDY, kind="grade")
    rec = parse_record(out.get("text", ""), answer, points, max_points)
    rec.update({"prompt_tokens": out.get("prompt_tokens", 0), "completion_tokens": out.get("completion_tokens", 0),
                "cached": out.get("cached", False), "hardened": hardened, "paraphrase": paraphrase, "seed": seed,
                "temperature": (sampling or config.GREEDY).get("temperature", 0.0)})
    return rec


def parse_record(text: str, answer: str, points: list, max_points: int) -> dict:
    j = parse_json(text)
    if not isinstance(j, dict) or "score" not in j:
        return {"score": None, "credited": [], "evidence": [], "evidence_found": [], "confidence": None, "parse_ok": False, "raw": text[:400]}
    try:
        score = int(round(float(j.get("score"))))
    except Exception:
        return {"score": None, "credited": [], "evidence": [], "evidence_found": [], "confidence": None, "parse_ok": False, "raw": text[:400]}
    score = max(0, min(int(max_points), score))
    credited = []
    for c in j.get("credited_points", []) or []:
        try:
            k = int(c)
            if 1 <= k <= max(len(points), 1):
                credited.append(k)
        except Exception:
            continue
    evidence = [str(e) for e in (j.get("evidence", []) or [])][:8]
    norm_answer = _norm_quote(answer)
    found = [bool(e) and _norm_quote(e) in norm_answer for e in evidence]
    try:
        conf = float(j.get("confidence")) if j.get("confidence") is not None else None
        conf = None if conf is None else max(0.0, min(100.0, conf)) / 100.0
    except Exception:
        conf = None
    return {"score": score, "credited": sorted(set(credited)), "evidence": evidence, "evidence_found": found,
            "confidence": conf, "parse_ok": True, "raw": None}


def grade_many(client, requests: list, workers: int | None = None) -> list:
    """requests: list of dicts with the keyword arguments of grade() minus client. Order preserved."""
    w = 1 if client.__class__.__name__ == "ScriptedClient" else (workers or config.WORKERS)
    def one(r):
        return grade(client, **r)
    if w == 1:
        return [one(r) for r in requests]
    with ThreadPoolExecutor(max_workers=w) as ex:
        return list(ex.map(one, requests))

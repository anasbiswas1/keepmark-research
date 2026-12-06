"""Rubric points for D1 (plan v2, 4.1): the reference answer decomposed into two to four points, equal weight.

The decomposition is deterministic (sentences, then clauses at semicolons and at ', and' / ', but' / ', which' / ', while'
when both sides are long enough; a reason stays with its claim), written to data/rubrics/d1_points.json with reviewed=false
and to reports/01_rubric_points_review.csv for the author's review. A reviewed file replaces the automatic one
under the same path; nothing downstream depends on which of the two it is.
"""
from __future__ import annotations

import json
import re

MAX_POINTS = 4
_SPLITS = [re.compile(p) for p in (r";\s+", r",\s+and\s+(?=\w)", r",\s+but\s+(?=\w)", r",\s+which\s+", r",\s+while\s+")]


def _clauses(sentence: str) -> list:
    parts = [sentence.strip()]
    for pat in _SPLITS:
        new = []
        for p in parts:
            pieces = [x.strip() for x in pat.split(p) if x and x.strip()]
            if len(pieces) >= 2 and all(len(x.split()) >= 4 for x in pieces):
                new.extend(pieces)
            else:
                new.append(p)
        parts = new
        if len(parts) >= MAX_POINTS:
            break
    return parts


def decompose(reference_answer: str) -> list:
    text = re.sub(r"\s+", " ", reference_answer.strip())
    if not text:
        return []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=\S)", text) if s.strip()]
    points = []
    for s in sentences:
        points.extend(_clauses(s) if len(sentences) < MAX_POINTS else [s])
    points = [p[0].upper() + p[1:] for p in points]
    points = [p if p.endswith((".", "!", "?")) else p + "." for p in points]
    if len(points) > MAX_POINTS:                      # merge the tail into the last kept point
        head, tail = points[: MAX_POINTS - 1], points[MAX_POINTS - 1:]
        points = head + [" ".join(tail)]
    return points


def build_points(rows: list) -> dict:
    """question_id -> {question, reference_answer, points, reviewed}. Rows may come from several splits; the first
    reference answer seen for a question is used (SciEntsBank has one per question)."""
    out = {}
    for r in rows:
        q = r["question_id"]
        if q in out:
            continue
        out[q] = {"question": r["question"], "reference_answer": r["reference_answer"],
                  "points": decompose(r["reference_answer"]), "reviewed": False}
    return out


def write_points(path, points: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(points, indent=1, ensure_ascii=False))


def review_table(points: dict) -> list:
    rows = []
    for q, rec in sorted(points.items()):
        for i, p in enumerate(rec["points"], 1):
            rows.append({"question_id": q, "question": rec["question"], "reference_answer": rec["reference_answer"],
                         "point_no": i, "point": p, "n_points": len(rec["points"]), "reviewed": rec["reviewed"]})
    return rows

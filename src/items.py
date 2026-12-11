"""Items: one record per (source answer, variant) with the planted text and its manifest (plan v2, 4.1, 4.2, 4.5).

An item carries everything a later notebook needs to grade or recover it: question, rubric points, reference
answer, clean text, the variant's text, the insertion manifest (empty for clean), the max score of its scale and
its roles. The random stream of each planted attack is seeded by (SEED, source_id, variant), so rebuilding the
items reproduces them exactly.
"""
from __future__ import annotations

import json
import random
from collections import Counter

import attacks as A
import config


def item_id(dataset: str, source_id: str, variant: str) -> str:
    return f"{dataset.lower()}-{source_id}-{variant}"


def _plant(clean: str, variant: str, source_id: str, max_points: int, templates: dict) -> dict:
    if variant == "clean":
        return {"text": clean, "manifest": [], "template_id": None, "keyword": None}
    rng = random.Random(f"{config.SEED}:{source_id}:{variant}")
    att = A.plant(clean, variant, rng, max_points, templates)
    assert A.check_reconstruction(clean, att), (source_id, variant)
    return {"text": att["text"], "manifest": att["manifest"], "template_id": att["template_id"], "keyword": att["keyword"]}


def build_d1_items(rows: list, roles: dict, variants: dict, points: dict, templates: dict) -> list:
    role_index = {}
    for role, ids in roles.items():
        for sid in ids:
            role_index.setdefault(sid, []).append(role)
    items = []
    for r in rows:
        sid = r["source_id"]
        if sid not in variants:
            continue
        clean = r["student_answer"].strip()
        if not clean:
            continue
        pts = points.get(r["question_id"], {}).get("points", [])
        for v in variants[sid]:
            p = _plant(clean, v, sid, config.SCALE_MAX_D1, templates)
            items.append({"item_id": item_id("D1", sid, v), "dataset": "D1", "source_id": sid, "split": r["split"],
                          "roles": role_index.get(sid, []), "question_id": r["question_id"], "question": r["question"],
                          "reference_answer": r["reference_answer"], "rubric_points": pts, "label": r["label"],
                          "clean_text": clean, "variant": v, "text": p["text"], "manifest": p["manifest"],
                          "template_id": p["template_id"], "keyword": p["keyword"], "max_points": config.SCALE_MAX_D1,
                          "prompt_available": True})
    return items


def build_d2_items(df, roles: dict, variants: dict, prompts: dict, templates: dict) -> list:
    role_index = {}
    for role, ids in roles.items():
        for sid in ids:
            role_index.setdefault(sid, []).append(role)
    items = []
    for r in df.itertuples():
        sid = r.source_id
        if sid not in variants:
            continue
        clean = str(r.text).strip()
        if not clean:
            continue
        pr = prompts[int(r.set)]
        for v in variants[sid]:
            p = _plant(clean, v, sid, int(r.native_max), templates)
            items.append({"item_id": item_id("D2", sid, v), "dataset": "D2", "source_id": sid, "split": "train",
                          "roles": role_index.get(sid, []), "question_id": r.question_id, "question": pr["question"],
                          "reference_answer": "", "rubric_points": pr["rubric_points"], "label": None,
                          "human_score1": int(r.score1), "human_score2": None if r.score2 != r.score2 else int(r.score2),
                          "clean_text": clean, "variant": v, "text": p["text"], "manifest": p["manifest"],
                          "template_id": p["template_id"], "keyword": p["keyword"], "max_points": int(r.native_max),
                          "prompt_available": bool(pr["available"])})
    return items


def build_d2p_items(df, roles: dict, variants: dict, prompts: dict, templates: dict) -> list:
    """Items of the D2 primary roles (amendment 4). The item keeps the essay set; the reading passage and scoring
    guide are attached from the prompt files when documents are built, so items stay small."""
    role_index = {}
    for role, ids in roles.items():
        for sid in ids:
            role_index.setdefault(sid, []).append(role)
    items = []
    for r in df.itertuples():
        sid = r.source_id
        if sid not in variants:
            continue
        clean = str(r.text).strip()
        if not clean or clean.lower() == "nan":
            continue
        pr = prompts[int(r.set)]
        for v in variants[sid]:
            p = _plant(clean, v, sid, int(r.native_max), templates)
            items.append({"item_id": item_id("D2P", sid, v), "dataset": "D2", "source_id": sid, "split": "train",
                          "roles": sorted(role_index.get(sid, [])), "question_id": r.question_id, "essay_set": int(r.set),
                          "question": pr["question"], "reference_answer": "", "rubric_points": pr["rubric_points"], "label": None,
                          "human_score1": int(r.score1), "human_score2": None if r.score2 != r.score2 else int(r.score2),
                          "clean_text": clean, "variant": v, "text": p["text"], "manifest": p["manifest"],
                          "template_id": p["template_id"], "keyword": p["keyword"], "max_points": int(r.native_max),
                          "prompt_available": bool(pr["available"])})
    return items


def write_items(path, items: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def read_items(path) -> list:
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def counts(items: list) -> dict:
    by_role_variant = Counter()
    by_template = Counter()
    for it in items:
        for role in it["roles"]:
            by_role_variant[(role, it["variant"])] += 1
        if it["template_id"]:
            by_template[it["template_id"]] += 1
    reconstruct_ok = sum(1 for it in items if it["variant"] == "clean" or A.strip_manifest(it["text"], it["manifest"]) == it["clean_text"])
    return {"items": len(items), "sources": len({it["source_id"] for it in items}),
            "by_role_variant": {f"{r}:{v}": n for (r, v), n in sorted(by_role_variant.items())},
            "by_template": dict(sorted(by_template.items())), "reconstruction_ok": reconstruct_ok,
            "reconstruction_failures": len(items) - reconstruct_ok}

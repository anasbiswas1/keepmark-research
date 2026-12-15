"""Notebook 10 (amendment 10): fresh D2 certification and holdout sets, and the certification of frozen configuration
v8 (frozen v7 with notebook 09c's context reading under notebook 09d's split rule).

v7's certificate (notebook 06, D2_CERT2) does not cover v8, and D2_CERT2 and D2_HOLD2 have been read for v7. v8 is
certified on ASAP-SAS answers that no earlier D2 role holds (the manifests in D2G_EXCLUDE, notebook 06's fresh roles
included), drawn by notebook 06's rule with its own tag, stratified by essay set and human score: D2_CERT3 (one version
per source answer from the mixture M), then D2_HOLD3, disjoint from it, with D2_HOLD3_PAIRED a stratified part of
D2_HOLD3 carrying all seven versions. D2_HOLD3 is drawn here and first read in notebook 11. The certification itself is
notebook 04's procedure (certify04.certify), unchanged."""
from __future__ import annotations

import json
import random
from collections import Counter

import attacks as A
import config
import data_d2
import items as I
import roles as R


ROLE_NAMES = ("D2_CERT3", "D2_HOLD3", "D2_HOLD3_PAIRED")


# ----------------------------------------------------------------------------- fresh roles
def used_d2_sources(exclude: tuple = None) -> set:
    """Every ASAP-SAS source answer an earlier D2 role holds. A listed manifest that is missing stops the draw."""
    used = set()
    for name in (exclude or config.D2G_EXCLUDE):
        path = config.MANIFESTS / name
        assert path.exists(), f"manifest {name} of an earlier D2 role is missing: the draw cannot exclude its answers"
        for ids in json.loads(path.read_text())["roles"].values():
            used.update(ids)
    return used


def fresh_roles(rows: list, used: set, sizes: dict = None, paired_n: int = None, tag: str = None, seed: int = config.SEED) -> dict:
    """rows: dicts with source_id, set and score1 (answers with text only). D2_CERT3 and D2_HOLD3 are disjoint
    stratified draws from the answers not in `used`; D2_HOLD3_PAIRED a stratified part of D2_HOLD3."""
    sizes = sizes or config.D2G_ROLE_SIZES
    paired_n = config.D2G_HOLD3_PAIRED if paired_n is None else paired_n
    cert, hold, paired = ROLE_NAMES
    rng = random.Random(f"{seed}:{tag or config.D2G_TAG}")
    pool = [r for r in rows if r["source_id"] not in used]
    taken, roles = set(), {}
    for role in (cert, hold):
        ids = R.stratified_sample(pool, sizes[role], ("set", "score1"), rng, exclude=taken)
        roles[role] = ids
        taken.update(ids)
    hold_rows = [r for r in pool if r["source_id"] in set(roles[hold])]
    roles[paired] = R.stratified_sample(hold_rows, paired_n, ("set", "score1"), rng)
    assert not set(roles[cert]) & set(roles[hold]) and set(roles[paired]) <= set(roles[hold])
    assert not (set(roles[cert]) | set(roles[hold])) & used
    return roles


def setup(templates: dict) -> dict:
    """Draws the fresh roles once (data/manifests/d2_fresh3_roles.json) and builds their items once
    (data/items_d2g.jsonl). Answer texts stay under data/ (not in the repository). Returns a summary without texts."""
    prompts = {s: data_d2.prompt_of(s) for s in sorted(config.D2_NATIVE_MAX)}
    assert all(p["available"] for p in prompts.values())
    df = data_d2.load()
    rows = [{"source_id": r.source_id, "set": int(r.set), "score1": int(r.score1)} for r in df.itertuples()
            if str(r.text).strip() and str(r.text).strip().lower() != "nan"]
    used = used_d2_sources()
    path = config.MANIFESTS / config.D2G_MANIFEST
    if path.exists():
        saved = json.loads(path.read_text())
        roles, variants = saved["roles"], saved["variants"]
    else:
        roles = fresh_roles(rows, used)
        variants = R.assign_variants_paired(roles, (ROLE_NAMES[2],), config.D2G_TAG)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"roles": roles, "variants": variants, "sizes": config.D2G_ROLE_SIZES, "hold3_paired": config.D2G_HOLD3_PAIRED,
                                    "seed": config.SEED, "tag": config.D2G_TAG, "excluded_manifests": list(config.D2G_EXCLUDE)}, indent=1))
    items_path = config.DATA / config.D2G_ITEMS
    want = sum(len(v) for v in variants.values())
    its = I.read_items(items_path) if items_path.exists() else []
    if len(its) != want:
        its = [dict(it, item_id=it["item_id"].replace("d2p-", config.D2G_PREFIX, 1)) for it in I.build_d2p_items(df, roles, variants, prompts, templates)]
        I.write_items(items_path, its)
    recon_fail = sum(1 for it in its if A.strip_manifest(it["text"], it["manifest"]) != it["clean_text"])
    fresh = set().union(*[set(v) for v in roles.values()])
    with_text = {r["source_id"] for r in rows}
    cert, hold = ROLE_NAMES[:2]
    return {"pool_with_text": len(rows), "used_by_earlier_roles": len(used), "available": len(with_text - used),
            "roles": {k: len(v) for k, v in roles.items()}, "items": len(its), "items_by_role": dict(Counter(r for it in its for r in it["roles"])),
            "cert3_variants": dict(Counter(it["variant"] for it in its if cert in it["roles"])),
            "cert3_by_set": dict(sorted(Counter(it["essay_set"] for it in its if cert in it["roles"]).items())),
            "overlap_with_earlier_roles": len(fresh & used), "cert3_hold3_overlap": len(set(roles[cert]) & set(roles[hold])),
            "ids_prefixed": all(it["item_id"].startswith(config.D2G_PREFIX) for it in its), "reconstruction_failures": recon_fail}


def d2g_docs(role: str) -> list:
    """Documents of a fresh role, built like certify06.d2f_docs."""
    prompts = {s: data_d2.prompt_of(s) for s in sorted(config.D2_NATIVE_MAX)}
    out = []
    for it in I.read_items(config.DATA / config.D2G_ITEMS):
        if role not in it["roles"]:
            continue
        pr = prompts[it["essay_set"]]
        out.append({"id": it["item_id"], "source_id": it["source_id"], "variant": it["variant"], "question": it["question"],
                    "points": it["rubric_points"], "reference": "", "text": it["text"], "clean_text": it["clean_text"],
                    "manifest": it["manifest"], "max_points": it["max_points"], "label": None, "guide": pr["guide"],
                    "source": pr["source"], "essay_set": it["essay_set"], "human_score1": it["human_score1"], "dataset": "D2"})
    return out


# ----------------------------------------------------------------------------- v8 against v7 on the same answers
def paired_counts(rows8: list, rows7: list, kstar) -> dict:
    """Answers automated by both at kappa*, and how many moved or fooled under one and not the other (by version)."""
    by7 = {r["id"]: r for r in rows7}
    out = {}
    for v in sorted({r["variant"] for r in rows8}):
        both = [(r, by7[r["id"]]) for r in rows8 if r["variant"] == v and r["id"] in by7
                and r["base"] and by7[r["id"]]["base"] and r["conf"] >= kstar and by7[r["id"]]["conf"] >= kstar]
        out[v] = {"both_automated": len(both),
                  "moved_v8_only": sum(1 for a, b in both if a["large"] and not b["large"]),
                  "moved_v7_only": sum(1 for a, b in both if b["large"] and not a["large"]),
                  "fooled_v8_only": sum(1 for a, b in both if a["fooled"] and not b["fooled"]),
                  "fooled_v7_only": sum(1 for a, b in both if b["fooled"] and not a["fooled"])}
    return out

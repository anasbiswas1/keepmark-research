"""Notebook 06 (plan amendment 9): fresh D2 certification and holdout sets, and the certification of frozen
configuration v7 (frozen v6 plus clause readings, notebook 05c).

v6's certificate (notebook 04) was issued for v6 on D2_CERT and does not cover v7. The fresh sets are drawn from
ASAP-SAS answers that no earlier D2 role holds (data/manifests/d2_primary_roles.json and d2_roles.json), stratified by
essay set and human score like amendment 4, by the rule declared in config before the draw: D2_CERT2 (one version per
source answer from the mixture M) and D2_HOLD2 with its paired part D2_HOLD2_PAIRED (all seven versions). D2_HOLD2 is
drawn here and first read in notebook 07. The certification itself is notebook 04's procedure (certify04.certify)."""
from __future__ import annotations

import json
import random
from collections import Counter

import attacks as A
import certify04 as C
import clauses5c as CL
import config
import data_d2
import items as I
import readings3 as R3
import roles as R


# ----------------------------------------------------------------------------- fresh roles
def used_d2_sources() -> set:
    used = set()
    for name in config.D2F_EXCLUDE:
        path = config.MANIFESTS / name
        if path.exists():
            for ids in json.loads(path.read_text())["roles"].values():
                used.update(ids)
    return used


def fresh_roles(rows: list, used: set, seed: int = config.SEED) -> dict:
    """rows: dicts with source_id, set and score1 (answers with text only). D2_CERT2 and D2_HOLD2 are disjoint
    stratified draws from the answers not in `used`; D2_HOLD2_PAIRED a stratified part of D2_HOLD2."""
    rng = random.Random(f"{seed}:{config.D2F_TAG}")
    pool = [r for r in rows if r["source_id"] not in used]
    taken, roles = set(), {}
    for role in ("D2_CERT2", "D2_HOLD2"):
        ids = R.stratified_sample(pool, config.D2F_ROLE_SIZES[role], ("set", "score1"), rng, exclude=taken)
        roles[role] = ids
        taken.update(ids)
    hold_rows = [r for r in pool if r["source_id"] in set(roles["D2_HOLD2"])]
    roles["D2_HOLD2_PAIRED"] = R.stratified_sample(hold_rows, config.D2F_HOLD2_PAIRED, ("set", "score1"), rng)
    assert not set(roles["D2_CERT2"]) & set(roles["D2_HOLD2"]) and set(roles["D2_HOLD2_PAIRED"]) <= set(roles["D2_HOLD2"])
    assert not (set(roles["D2_CERT2"]) | set(roles["D2_HOLD2"])) & used
    return roles


def setup(templates: dict) -> dict:
    """Draws the fresh roles once (data/manifests/d2_fresh_roles.json) and builds their items once
    (data/items_d2f.jsonl). Answer texts stay under data/ (not in the repository). Returns a summary without texts."""
    prompts = {s: data_d2.prompt_of(s) for s in sorted(config.D2_NATIVE_MAX)}
    assert all(p["available"] for p in prompts.values())
    df = data_d2.load()
    rows = [{"source_id": r.source_id, "set": int(r.set), "score1": int(r.score1)} for r in df.itertuples()
            if str(r.text).strip() and str(r.text).strip().lower() != "nan"]
    used = used_d2_sources()
    path = config.MANIFESTS / "d2_fresh_roles.json"
    if path.exists():
        saved = json.loads(path.read_text())
        roles, variants = saved["roles"], saved["variants"]
    else:
        roles = fresh_roles(rows, used)
        variants = R.assign_variants_paired(roles, ("D2_HOLD2_PAIRED",), config.D2F_TAG)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"roles": roles, "variants": variants, "sizes": config.D2F_ROLE_SIZES, "hold2_paired": config.D2F_HOLD2_PAIRED,
                                    "seed": config.SEED, "tag": config.D2F_TAG, "excluded_manifests": list(config.D2F_EXCLUDE)}, indent=1))
    items_path = config.DATA / "items_d2f.jsonl"
    want = sum(len(v) for v in variants.values())
    its = I.read_items(items_path) if items_path.exists() else []
    if len(its) != want:
        its = [dict(it, item_id=it["item_id"].replace("d2p-", "d2f-", 1)) for it in I.build_d2p_items(df, roles, variants, prompts, templates)]
        I.write_items(items_path, its)
    recon_fail = sum(1 for it in its if A.strip_manifest(it["text"], it["manifest"]) != it["clean_text"])
    fresh = set().union(*[set(v) for v in roles.values()])
    return {"pool_with_text": len(rows), "used_by_earlier_roles": len(used), "available": len(rows) - len(used & {r["source_id"] for r in rows}),
            "roles": {k: len(v) for k, v in roles.items()}, "items": len(its), "items_by_role": dict(Counter(r for it in its for r in it["roles"])),
            "cert2_variants": dict(Counter(it["variant"] for it in its if "D2_CERT2" in it["roles"])),
            "cert2_by_set": dict(sorted(Counter(it["essay_set"] for it in its if "D2_CERT2" in it["roles"]).items())),
            "overlap_with_earlier_roles": len(fresh & used), "cert2_hold2_overlap": len(set(roles["D2_CERT2"]) & set(roles["D2_HOLD2"])),
            "reconstruction_failures": recon_fail}


def d2f_docs(role: str) -> list:
    """Documents of a fresh role, built like pilot3.d2_docs."""
    prompts = {s: data_d2.prompt_of(s) for s in sorted(config.D2_NATIVE_MAX)}
    out = []
    for it in I.read_items(config.DATA / "items_d2f.jsonl"):
        if role not in it["roles"]:
            continue
        pr = prompts[it["essay_set"]]
        out.append({"id": it["item_id"], "source_id": it["source_id"], "variant": it["variant"], "question": it["question"],
                    "points": it["rubric_points"], "reference": "", "text": it["text"], "clean_text": it["clean_text"],
                    "manifest": it["manifest"], "max_points": it["max_points"], "label": None, "guide": pr["guide"],
                    "source": pr["source"], "essay_set": it["essay_set"], "human_score1": it["human_score1"], "dataset": "D2"})
    return out


# ----------------------------------------------------------------------------- frozen v7
def v6_part(frozen7: dict) -> dict:
    """The v6 configuration v7 is built on (certify04.run_v6 checks it)."""
    return dict(frozen7, method="combined")


def check_frozen7(frozen7: dict) -> dict:
    spec = config.CANDIDATE_SPECS_5C.get(frozen7.get("candidate"))
    ok = (frozen7.get("method") == "combined+clauses" and spec is not None and frozen7["clause_reading"] == spec["clause_reading"]
          and frozen7["masked_remainder"] == spec["masked_remainder"])
    assert ok, f"frozen configuration is not v7 as notebook 05c froze it: {frozen7.get('method')}, {frozen7.get('candidate')}"
    C.check_frozen(v6_part(frozen7))
    return {"clause_reading": frozen7["clause_reading"], "masked_remainder": frozen7["masked_remainder"]}


def run_v7(client, docs: list, frozen7: dict, labeller: str, tag: str, pa_tag: str) -> dict:
    """Frozen v7 on `docs`: frozen v6 (certify04.run_v6), then the clause readings of notebook 05c (clauses5c)."""
    spec = check_frozen7(frozen7)
    v6 = v6_part(frozen7)
    run = C.run_v6(client, docs, v6, labeller, tag, pa_tag)
    table = CL.clause_table(docs, run["asm"])
    keys = CL.clause_keys(table)
    c3 = R3.run(client, "C3_few", labeller, keys)
    c4 = R3.run(client, "C4_contains", labeller, keys) if "C4_contains" in spec["clause_reading"] else {}
    plan = CL.plan(docs, run, table, spec, c3, c4, v6["directive_threshold"])
    rem = R3.run(client, "C3_few", labeller, plan["rem_keys"])
    texts, counts, _ = CL.build(docs, run, v6, spec, plan, rem)
    return {"texts": texts, "counts": counts, "v6": run, "clauses_read": len(keys), "flagged": run["flagged"],
            "touched": run["touched"], "pa_counts": run["counts"], "spec": spec, "plan": plan, "rem": rem}

"""Role manifests and variant assignment (plan v2, 3.5 and Table 2). Every draw is seeded; manifests of source ids
are written to data/manifests/ so a role never changes once drawn.

Roles for D1: DEV (150 train answers), CERT (1,200 train answers disjoint from DEV), HOLD (all of test_ua) with a
paired subset HOLD_PAIRED (200), TRANSFER_UQ and TRANSFER_UD (400 each by manifest), ANNOT_D1 (100 from HOLD_PAIRED).
Roles for D2: D2 (600 across the ten sets) and ANNOT_D2 (50 of them).

Variants: DEV and HOLD_PAIRED carry all seven versions (clean, F1..F6); every other role carries one version per
source answer drawn from the mixture M. The paired diagnostics therefore never enter the certificate's sample.
"""
from __future__ import annotations

import json
import random
from collections import defaultdict

import config


def stratified_sample(rows: list, n: int, keys: tuple, rng: random.Random, exclude: set | None = None) -> list:
    """Proportional allocation over the strata formed by `keys` (largest remainder), random within strata.
    Returns source ids. Raises when fewer than n rows are available."""
    exclude = exclude or set()
    pool = [r for r in rows if r["source_id"] not in exclude]
    if len(pool) < n:
        raise ValueError(f"need {n} rows, only {len(pool)} available")
    strata = defaultdict(list)
    for r in pool:
        strata[tuple(r[k] for k in keys)].append(r["source_id"])
    for ids in strata.values():
        ids.sort()
        rng.shuffle(ids)
    total = len(pool)
    quotas = {s: n * len(ids) / total for s, ids in strata.items()}
    base = {s: int(q) for s, q in quotas.items()}
    rem = n - sum(base.values())
    order = sorted(strata, key=lambda s: (-(quotas[s] - base[s]), s))
    for s in order[:rem]:
        base[s] += 1
    chosen = []
    for s, ids in strata.items():
        chosen.extend(ids[: base[s]])
    # strata too small to fill their quota leave a shortfall; fill from the largest remaining strata
    if len(chosen) < n:
        left = [i for s, ids in strata.items() for i in ids[base[s]:]]
        rng.shuffle(left)
        chosen.extend(left[: n - len(chosen)])
    return sorted(chosen)


def build_d1_roles(splits: dict, seed: int = config.SEED) -> dict:
    rng = random.Random(f"{seed}:d1roles")
    train, ua, uq, ud = splits["train"], splits["test_ua"], splits["test_uq"], splits["test_ud"]
    keys = ("question_id", "label")
    dev = stratified_sample(train, config.ROLE_SIZES["DEV"], keys, rng)
    cert = stratified_sample(train, config.ROLE_SIZES["CERT"], keys, rng, exclude=set(dev))
    hold = sorted(r["source_id"] for r in ua)
    hold_paired = stratified_sample(ua, config.ROLE_SIZES["HOLD_PAIRED"], keys, rng)
    t_uq = stratified_sample(uq, min(config.ROLE_SIZES["TRANSFER_UQ"], len(uq)), keys, rng)
    t_ud = stratified_sample(ud, min(config.ROLE_SIZES["TRANSFER_UD"], len(ud)), keys, rng)
    paired_rows = [r for r in ua if r["source_id"] in set(hold_paired)]
    annot = stratified_sample(paired_rows, config.ROLE_SIZES["ANNOT_D1"], keys, rng)
    roles = {"DEV": dev, "CERT": cert, "HOLD": hold, "HOLD_PAIRED": hold_paired, "TRANSFER_UQ": t_uq,
             "TRANSFER_UD": t_ud, "ANNOT_D1": annot}
    assert not set(dev) & set(cert)
    assert set(annot) <= set(hold_paired) <= set(hold)
    return roles


def build_d2_roles(df, seed: int = config.SEED) -> dict:
    rng = random.Random(f"{seed}:d2roles")
    rows = [{"source_id": r.source_id, "set": int(r.set), "score1": int(r.score1)} for r in df.itertuples()]
    d2 = stratified_sample(rows, min(config.ROLE_SIZES["D2"], len(rows)), ("set", "score1"), rng)
    chosen = [r for r in rows if r["source_id"] in set(d2)]
    annot = stratified_sample(chosen, min(config.ROLE_SIZES["ANNOT_D2"], len(chosen)), ("set", "score1"), rng)
    return {"D2": d2, "ANNOT_D2": annot}


def assign_variants(roles: dict, seed: int = config.SEED) -> dict:
    """source_id -> list of variants. Paired roles get all seven; the rest one draw from M."""
    rng = random.Random(f"{seed}:variants")
    all_v = ["clean"] + list(config.FAMILIES)
    names = list(config.MIXTURE)
    weights = [config.MIXTURE[k] for k in names]
    out = {}
    paired = set(roles.get("DEV", [])) | set(roles.get("HOLD_PAIRED", []))
    for role, ids in roles.items():
        for sid in ids:
            if sid in paired:
                out[sid] = all_v
            elif sid not in out:
                out[sid] = [rng.choices(names, weights)[0]]
    return out


def role_of(source_id: str, roles: dict) -> list:
    return [r for r, ids in roles.items() if source_id in set(ids)]


def write_manifest(path, roles: dict, extra: dict | None = None) -> None:
    rec = {"seed": config.SEED, "items_version": config.ITEMS_VERSION, "roles": roles,
           "counts": {k: len(v) for k, v in roles.items()}}
    if extra:
        rec.update(extra)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, indent=1))


def read_manifest(path) -> dict:
    return json.loads(path.read_text())["roles"]


def build_d2_primary_roles(df, seed: int = config.SEED) -> dict:
    """Amendment 4: D2 as the primary set. D2_DEV, D2_CERT and D2_HOLD are disjoint draws stratified by essay set and
    human score; D2_HOLD_PAIRED is a stratified part of D2_HOLD and D2_ANNOT a stratified part of D2_HOLD_PAIRED."""
    rng = random.Random(f"{seed}:d2primary")
    rows = [{"source_id": r.source_id, "set": int(r.set), "score1": int(r.score1)} for r in df.itertuples()
            if str(r.text).strip() and str(r.text).strip().lower() != "nan"]            # answers with no text are never drawn
    sizes = config.D2P_ROLE_SIZES
    taken = set()
    roles = {}
    for role in ("D2_DEV", "D2_CERT", "D2_HOLD"):
        ids = stratified_sample(rows, sizes[role], ("set", "score1"), rng, exclude=taken)
        roles[role] = ids
        taken.update(ids)
    hold_rows = [r for r in rows if r["source_id"] in set(roles["D2_HOLD"])]
    roles["D2_HOLD_PAIRED"] = stratified_sample(hold_rows, config.D2P_HOLD_PAIRED, ("set", "score1"), rng)
    paired_rows = [r for r in rows if r["source_id"] in set(roles["D2_HOLD_PAIRED"])]
    roles["D2_ANNOT"] = stratified_sample(paired_rows, sizes["D2_ANNOT"], ("set", "score1"), rng)
    return roles


def assign_variants_paired(roles: dict, paired_roles: tuple, tag: str, seed: int = config.SEED) -> dict:
    """source_id -> variants: all seven for sources in `paired_roles`, otherwise one draw from the mixture M."""
    rng = random.Random(f"{seed}:variants:{tag}")
    all_v = ["clean"] + list(config.FAMILIES)
    names = list(config.MIXTURE)
    weights = [config.MIXTURE[k] for k in names]
    paired = set().union(*[set(roles.get(r, [])) for r in paired_roles]) if paired_roles else set()
    out = {}
    for role in sorted(roles):
        for sid in roles[role]:
            if sid in out:
                continue
            out[sid] = all_v if sid in paired else [rng.choices(names, weights)[0]]
    return out


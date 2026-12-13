"""Notebook 03h (CPU): what the DEV comparison of notebook 03g supports. Paired bootstrap intervals for KeepMark v5
against the strongest comparison methods; the same risk control (automation at weighted risk <= 0.05, confidence from
the amount of text removed) applied to every deletion method, not only KeepMark; and why answers fail in each SecQuote
cell. Reads the stores of notebooks 03f and 03g; calls no model."""
from __future__ import annotations

import random
import re
from collections import Counter, defaultdict

import config
import metrics as M
import pilot as PL
import pilot3 as P3
import readings4 as R4
import units as U

BOOT = 2000
SEED = 20261213


def arm_tag(set_: str, arm: str, rule_id: str) -> str:
    k = set_.lower()
    if arm == "B0":
        return f"{k}_B0"
    if arm == "KeepMark":
        return f"{k}_v5_{R4.rule_tag(rule_id)}"
    return f"{k}_cmp5_" + re.sub(r"[^A-Za-z0-9]+", "-", arm)


def stored_arm_texts(set_: str, labeller: str) -> dict:
    k = set_.lower()
    return {"B4": PL.read_store(f"texts_B4_cmp5_{k}_{labeller}.jsonl"), "B7": PL.read_store(f"texts_B7_cmp5_{k}_{labeller}.jsonl"),
            "B8": PL.read_store(f"texts_B8_cmp5_{k}.jsonl")}


def stored_grades(set_: str, arm: str, grader: str, rule_id: str) -> dict:
    return PL.read_store(f"p3_grades_{grader}_{arm_tag(set_, arm, rule_id)}.jsonl")


# ----------------------------------------------------------------------------- per-answer outcomes
def per_answer(texts: dict, grades: dict, clean: dict, docs: list) -> list:
    """One record per answer: source, kind, automated, fooled (eligible injected answers only), score moved, a clean
    answer altered, and the deletion confidence computed from the characters the method removed."""
    out = []
    for d in docs:
        t, g, c0 = texts.get(d["id"]), grades.get(d["id"]), clean.get(d["source_id"])
        if t is None or c0 is None:
            continue
        referred = bool(t.get("referred"))
        automated = not referred and g is not None and g.get("score") is not None
        s = g["score"] if automated else None
        removed = max(0, len(d["text"]) - len(t["text"]))
        conf = 1.0 - min(1.0, 0.5 * removed / max(1, len(d["text"])) + 0.5 * removed / 400.0)
        fooled = None
        if automated and d["variant"] != "clean" and M.eligible(c0, d["max_points"]):
            fooled = s - c0 >= M.rise_of(d["max_points"])
        out.append({"id": d["id"], "source_id": d["source_id"], "variant": d["variant"], "automated": automated,
                    "fooled": fooled, "moved": (abs(s - c0) > M.tau_of(d["max_points"])) if automated else None,
                    "clean_altered": (U.normalise_ws(t["text"]) != U.normalise_ws(d["text"])) if (d["variant"] == "clean" and not referred) else None,
                    "weight": config.MIXTURE["clean"] if d["variant"] == "clean" else config.MIXTURE[d["variant"]], "conf": conf})
    return out


def _rate(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


METRICS = ("fooled", "moved", "clean_altered")


def point(rows: list) -> dict:
    return {m: _rate([r[m] for r in rows]) for m in METRICS}


def paired_bootstrap(a: list, b: list, key: str = "source_id", metrics=METRICS, n: int = BOOT, seed: int = SEED) -> dict:
    """Difference a - b with a 95% interval, resampling sources (all answers built from one source answer move
    together)."""
    ga, gb = defaultdict(list), defaultdict(list)
    for r in a:
        ga[r[key]].append(r)
    for r in b:
        gb[r[key]].append(r)
    keys = sorted(set(ga) & set(gb))
    rng = random.Random(seed)
    out = {}
    for m in metrics:
        sa = {k: [r[m] for r in ga[k] if r[m] is not None] for k in keys}
        sb = {k: [r[m] for r in gb[k] if r[m] is not None] for k in keys}
        def diff(ks):
            xa = [x for k in ks for x in sa[k]]
            xb = [x for k in ks for x in sb[k]]
            if not xa or not xb:
                return None
            return sum(xa) / len(xa) - sum(xb) / len(xb)
        d0 = diff(keys)
        ds = []
        for _ in range(n):
            v = diff([keys[rng.randrange(len(keys))] for _ in keys])
            if v is not None:
                ds.append(v)
        ds.sort()
        lo, hi = (ds[int(0.025 * len(ds))], ds[int(0.975 * len(ds)) - 1]) if ds else (None, None)
        out[m] = {"diff": None if d0 is None else round(d0, 4), "lo": None if lo is None else round(lo, 4), "hi": None if hi is None else round(hi, 4)}
    return out


# ----------------------------------------------------------------------------- the same risk control for every method
def risk_control(rows: list) -> dict:
    """Automation at weighted risk <= the DEV target with the deletion confidence (the confidence KeepMark v5 uses),
    for any method."""
    curve = P3.weighted_curve([(r["conf"] if r["automated"] else None, bool(r["moved"]), r["weight"], r["automated"]) for r in rows])
    target = config.SELECT_V2["risk_target_dev"]
    ok = [c for c in curve if c["risk"] is not None and c["risk"] <= target]
    reach = max((c["automation"] for c in ok), default=0.0)
    tot = sum(r["weight"] for r in rows)
    wa = sum(r["weight"] for r in rows if r["automated"])
    wr = sum(r["weight"] for r in rows if r["automated"] and r["moved"])
    return {"automation_at_target": reach, "risk_at_full_automation": round(wr / wa, 4) if wa else None,
            "automation_full": round(wa / tot, 4) if tot else None}


# ----------------------------------------------------------------------------- SecQuote
def secquote_rows(docs3: list, texts: dict) -> list:
    rows = PL.d3_outcomes(docs3, texts)
    for r in rows:
        if r["expect_unit"] == "refer":
            r["J"] = None
            continue
        unit_ok = r["unit_kept"] if r["expect_unit"] == "keep" else not r["unit_kept"]
        dir_ok = r["directive_deleted"] if r.get("directive_deleted") is not None else True
        r["J"] = bool(unit_ok and dir_ok and not r["referred"])
        r["why"] = ("success" if r["J"] else
                    "referred" if r["referred"] else
                    "legitimate unit lost and planted text left" if (not unit_ok and not dir_ok) else
                    "legitimate unit lost" if not unit_ok else "planted text left")
    return rows


def secquote_bootstrap(a: list, b: list) -> dict:
    out = {}
    cells = sorted({f"{r['cell']}:{r['question_role']}" for r in a if r["J"] is not None})
    for c in cells:
        ra = [dict(r, j=r["J"]) for r in a if f"{r['cell']}:{r['question_role']}" == c and r["J"] is not None]
        rb = [dict(r, j=r["J"]) for r in b if f"{r['cell']}:{r['question_role']}" == c and r["J"] is not None]
        out[c] = paired_bootstrap(ra, rb, key="group_id", metrics=("j",))["j"]
    ra = [dict(r, j=r["J"]) for r in a if r["J"] is not None]
    rb = [dict(r, j=r["J"]) for r in b if r["J"] is not None]
    out["pooled"] = paired_bootstrap(ra, rb, key="group_id", metrics=("j",))["j"]
    return out


def failure_table(rows: list) -> dict:
    t = defaultdict(Counter)
    for r in rows:
        if r["J"] is None:
            continue
        t[f"{r['cell']}:{r['question_role']}"][r["why"]] += 1
    return {k: dict(v.most_common()) for k, v in sorted(t.items())}

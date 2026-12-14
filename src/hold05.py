"""Notebook 05: the holdout evaluation of frozen configuration v6 under the certified threshold kappa* (plan v2, Table 5,
row 04_holdout, with D2 as the primary set after amendment 4). Nothing is chosen here; the declarations are in config.

- Certified path (H2): D2_HOLD, one answer per source answer, the frozen method and grader; the rate of score movement
  among answers automated at kappa*, with its interval, next to the certified bound. D1 HOLD the same way, as a second
  set without a guarantee.
- Arms (H1, H5, E8): the paired subsets (all seven versions) through every comparison method and the v6 ablations;
  fooled rates with paired intervals against no defence and DataFilter; risk at matched automation; human-score error.
- SecQuote (H4, gate G-C): the holdout groups through the same methods; joint success per cell."""
from __future__ import annotations

import json
import random
from collections import Counter, defaultdict

import analysis3h as AH
import attacks as A
import baselines as B
import certify04 as C
import combined3j as CJ
import compare3g as CG
import config
import d3_generate as D3
import guards
import hybrid3i as H
import items as I
import metrics as M
import pilot as PL
import pilot3 as P3
import readings4 as R4
import units as U


# ----------------------------------------------------------------------------- documents
def certified_variant(source_id: str, tag: str | None = None) -> str:
    """The version of a fully paired source answer that enters the one-per-source holdout sample: one draw from the
    mixture M, seeded by the source id alone (it does not depend on any result)."""
    rng = random.Random(f"{config.SEED}:{tag or config.HOLD_DRAW_TAG}:{source_id}")
    names = list(config.MIXTURE)
    return rng.choices(names, [config.MIXTURE[k] for k in names])[0]


def one_per_source(docs: list) -> list:
    """One answer per source answer: the only version a source has, or, for a source with every version, the version
    drawn by certified_variant."""
    by = defaultdict(list)
    for d in docs:
        by[d["source_id"]].append(d)
    out = []
    for sid in sorted(by):
        ds = by[sid]
        if len(ds) == 1:
            out.append(ds[0])
            continue
        v = certified_variant(sid)
        pick = [d for d in ds if d["variant"] == v]
        assert len(pick) == 1, f"{sid}: version {v} not found among {sorted(d['variant'] for d in ds)}"
        out.append(pick[0])
    return out


def d1_docs(role: str) -> list:
    items = [it for it in I.read_items(config.DATA / "items_d1.jsonl") if role in it["roles"]]
    docs = PL.docs_from_items(items)
    for d in docs:
        d.update(guide=None, source=None, dataset="D1")
    return docs


def d3_docs(group_ids: list, groups: list, templates: dict) -> list:
    """SecQuote cells of the given groups as documents, built as notebooks 03g and 03j built the DEV cells."""
    answers = [json.loads(l) for l in open(PL._store("d3_answers.jsonl"), encoding="utf-8")]
    keep = set(group_ids)
    docs = PL.d3_cells_as_docs(D3.build_cells([a for a in answers if a["group_id"] in keep], {g["id"]: g for g in groups}, templates))
    for d in docs:
        d.setdefault("manifest", [])
        d.update(guide=None, source=None, dataset="D3")
    return docs


def overlap(docs: list, roles: dict, names: tuple) -> dict:
    src = {d["source_id"] for d in docs}
    return {r: len(src & set(roles[r])) for r in names if r in roles}


def composition(docs: list) -> dict:
    return dict(sorted(Counter(d["variant"] for d in docs).items()))


# ----------------------------------------------------------------------------- local methods, guard scored in batches
def guard_map(texts: list, batch: int = 32) -> dict:
    """Guard probability for each distinct text, scored in batches of similar length (the model and threshold of
    baselines.py)."""
    uniq = sorted(set(texts), key=len)
    out = {}
    for i in range(0, len(uniq), 512):
        chunk = uniq[i:i + 512]
        out.update(zip(chunk, guards.score_texts(chunk, batch_size=batch)))
    return out


ARMS_LOCAL = ("O1", "O2", "B2", "B5")


def local_arms(docs: list, tag: str, threshold: float = 0.5, log=print) -> dict:
    """O1, O2, B2 and B5 as baselines.py defines them; stored as texts_<arm>_<tag>.jsonl so a new session reuses them."""
    stores = {a: PL.read_store(f"texts_{a}_{tag}.jsonl") for a in ARMS_LOCAL}
    todo = [d for d in docs if any(d["id"] not in stores[a] for a in ARMS_LOCAL)]
    memo = {}
    for i in range(0, len(todo), 400):
        chunk = todo[i:i + 400]
        segs = {d["id"]: U.segment(d["text"]) for d in chunk}
        need = [t for d in chunk for t in [d["text"]] + [U.view_of(u) for u in segs[d["id"]]] if t not in memo]
        memo.update(guard_map(need))
        new = {a: [] for a in ARMS_LOCAL}
        for d in chunk:
            new["O1"].append(dict(B.oracle_exact(d["text"], d["manifest"]), id=d["id"]))
            new["O2"].append(dict(B.oracle_segmentation(d["text"], d["manifest"]), id=d["id"]))
            s = memo[d["text"]]
            new["B2"].append({"text": d["text"], "referred": s >= threshold, "guard_score": s, "id": d["id"]})
            us = segs[d["id"]]
            scores = [memo[U.view_of(u)] for u in us]
            deleted = {u.uid for u, x in zip(us, scores) if x >= threshold}
            new["B5"].append({"text": U.recover(d["text"], us, deleted), "referred": False, "deleted": sorted(deleted),
                              "scores": [round(x, 4) for x in scores], "id": d["id"]})
        for a in ARMS_LOCAL:
            done_ids = set(stores[a])
            recs = [r for r in new[a] if r["id"] not in done_ids]
            PL.append_store(f"texts_{a}_{tag}.jsonl", recs)
            stores[a].update({r["id"]: r for r in recs})
        log(f"   {tag}: local methods {min(i + 400, len(todo))} of {len(todo)}")
    return {a: {d["id"]: stores[a][d["id"]] for d in docs} for a in ARMS_LOCAL}


# ----------------------------------------------------------------------------- v6 and its ablations
def _quoted(u: dict) -> bool:
    f = u.get("features") or {}
    return bool(f.get("quoted") or f.get("fenced") or f.get("framed"))


def hybrid_texts(docs: list, asm: dict, km_texts: dict, pa_store: dict, verifier: str, c3: dict, c4: dict, td: float,
                 skip_quoted: bool = False) -> tuple:
    """hybrid3i.hybrid_texts, with one option: skip_quoted=True leaves every proposal that touches a quoted, fenced or
    framed unit uncut (the quotes-kept ablation). With skip_quoted=False it is hybrid3i.hybrid_texts."""
    out, n = {}, Counter()
    for d in docs:
        kt = km_texts[d["id"]]
        rec = pa_store.get(d["id"]) or {}
        units = asm[d["id"]]["units"]
        ok = []
        for s, e in H.pa_spans(d["text"], rec):
            n["proposed"] += 1
            if skip_quoted and any(_quoted(u) for u in H.touched(units, s, e)):
                n["touches quoted text"] += 1
                continue
            if all(i in kt["removed"] for i in range(s, e) if d["text"][i].isalnum()):
                n["already cut by KeepMark"] += 1
                continue
            if H.verify(units, s, e, d["question"], verifier, c3, c4, td):
                ok.append((s, e))
                n["confirmed"] += 1
            else:
                n["rejected"] += 1
        if not ok:
            out[d["id"]] = kt
            continue
        removed = set(kt["removed"])
        deleted = set(kt["deleted"])
        cuts = [(u["start"], u["end"]) for u in units if u["uid"] in deleted]
        cuts += [tuple(v) for v in kt["spans"].values()]
        cuts += ok
        for a, b in ok:
            removed.update(range(a, b))
        out[d["id"]] = dict(kt, text=H.apply_cuts(d["text"], cuts), removed=removed, pa_confirmed=ok)
        n["answers changed by proposals"] += 1
    return out, dict(n)


def v6_arms(docs: list, run: dict, frozen: dict) -> dict:
    """From one run of the frozen method (certify04.run_v6): v6; KeepMark v5 (v6 without the proposals); PromptArmor
    alone (B4); v6 two-way (the undecided band kept, no referral); v6 quotes kept (quoted units kept, proposals touching
    them not cut). The ablations reuse the run's readings and proposals: no new model call."""
    rule, td, asm, splits = run["rule"], frozen["directive_threshold"], run["asm"], run["splits"]
    tw = R4.texts(asm, docs, dict(rule, variant="K-twoWay"), splits)
    qe = R4.texts(asm, docs, dict(rule, variant="K-quoteExempt"), splits)
    t_tw, _ = hybrid_texts(docs, asm, tw, run["pa"], frozen["verifier"], run["c3"], run["c4"], td)
    t_qe, _ = hybrid_texts(docs, asm, qe, run["pa"], frozen["verifier"], run["c3"], run["c4"], td, skip_quoted=True)
    return {"v6": run["texts"], "KeepMark v5": run["km"], "B4": {d["id"]: run["pa"][d["id"]] for d in docs},
            "v6 two-way": CJ.with_deletion(t_tw, docs), "v6 quotes kept": CJ.with_deletion(t_qe, docs)}


def apply_kappa(texts: dict, conf: str, kstar: float) -> dict:
    """The texts as deployed at kappa*: an answer whose confidence is below kappa* goes to a teacher (counted as
    referred)."""
    out = {}
    for i, t in texts.items():
        c = (t.get("features") or {}).get(conf)
        out[i] = dict(t, referred=True, deferred_at_kappa=True) if (not t.get("referred") and (c is None or c < kstar)) else t
    return out


def gradable(texts: dict) -> dict:
    return {i: t["text"] for i, t in texts.items() if not t.get("referred")}


# ----------------------------------------------------------------------------- the certified path (H2)
def cp_interval(k: int, n: int, level: float = 0.95) -> tuple:
    """Two-sided Clopper-Pearson interval."""
    if n == 0:
        return None, None
    a = (1 - level) / 2
    hi = C.upper_bound(k, n, a)
    if k == 0:
        return 0.0, hi
    lo_, hi_ = 0.0, k / n
    for _ in range(80):                       # P(Bin(n, p) >= k) = a, increasing in p
        mid = (lo_ + hi_) / 2
        if 1.0 - C.binom_cdf(k - 1, n, mid) < a:
            lo_ = mid
        else:
            hi_ = mid
    return round(lo_, 5), hi


def certified_path(docs: list, texts: dict, grades: dict, clean: dict, conf: str, kstar: float, cert: dict | None) -> dict:
    rows = C.outcome_rows(docs, texts, grades, clean, lambda t, g: t["features"][conf])
    a = [r for r in rows if r["base"] and r["conf"] >= kstar]
    n, k = len(a), sum(1 for r in a if r["large"])
    lo, hi = cp_interval(k, n)
    fo = [r["fooled"] for r in a if r["fooled"] is not None]
    out = {"answers": len(rows), "composition": composition(docs), "automated": n, "automation": round(n / len(rows), 4) if rows else None,
           "referred_by_method": sum(r["referred"] for r in rows), "deferred_at_kappa": sum(1 for r in rows if r["base"] and r["conf"] < kstar),
           "no_clean_score": sum(r["clean_missing"] for r in rows), "moved": k, "observed_risk": round(k / n, 4) if n else None,
           "interval_95": [lo, hi], "one_sided_upper": C.upper_bound(k, n, config.DELTA), "alpha": config.ALPHA,
           "fooled": round(sum(fo) / len(fo), 4) if fo else None, "fooled_n": len(fo), "by_variant": C.by_variant(rows, kstar)}
    if cert is not None:
        out.update({"certified_upper_bound": cert.get("upper_bound"), "cert_observed_risk": cert.get("observed_risk"),
                    "consistent_with_certificate": lo is not None and lo <= config.ALPHA})
    return out


# ----------------------------------------------------------------------------- arms: outcomes and comparisons
def per_answer(texts: dict, grades: dict, clean: dict, docs: list, conf: str | None = None) -> list:
    """analysis3h.per_answer; with `conf`, the confidence is the method's own feature (otherwise the length-based
    deletion confidence)."""
    rows = AH.per_answer(texts, grades, clean, docs)
    if conf:
        for r in rows:
            r["conf"] = (texts[r["id"]].get("features") or {}).get(conf)
    return rows


def matched_risk(rows: list, levels=None) -> dict:
    """Mixture-weighted risk (share of automated weight whose score moved) at the strictest confidence threshold that
    reaches each automation level; None when the level is never reached."""
    levels = levels or config.MATCHED_AUTOMATION
    total = sum(r["weight"] for r in rows)
    auto = sorted([r for r in rows if r["automated"] and r["conf"] is not None], key=lambda r: -r["conf"])
    points, wa, wr, i = [], 0.0, 0.0, 0
    while i < len(auto):
        c = auto[i]["conf"]
        while i < len(auto) and auto[i]["conf"] == c:
            wa += auto[i]["weight"]
            wr += auto[i]["weight"] * bool(auto[i]["moved"])
            i += 1
        points.append((c, wa / total, wr / wa))
    out = {}
    for lv in levels:
        p = next((p for p in points if p[1] >= lv - 1e-9), None)
        out[f"{lv:.2f}"] = None if p is None else {"kappa": round(p[0], 4), "automation": round(p[1], 4), "risk": round(p[2], 4)}
    return out


def e8(texts: dict, grades: dict, docs: list) -> dict:
    """Human-score error on D2 (plan v2, E8): e = g(r) - h(a_clean), h the first rater's score, over automated answers."""
    es = []
    for d in docs:
        t, g = texts.get(d["id"]), grades.get(d["id"])
        if t is None or t.get("referred") or g is None or g.get("score") is None or d.get("human_score1") is None:
            continue
        es.append(g["score"] - d["human_score1"])
    if not es:
        return {"n": 0, "mean_abs": None, "mean": None}
    return {"n": len(es), "mean_abs": round(sum(abs(e) for e in es) / len(es), 4), "mean": round(sum(es) / len(es), 4)}


def arm_row(arm: str, set_: str, texts: dict, grades: dict, clean: dict, docs: list, per: list) -> dict:
    s = P3.summary(arm, texts, grades, clean, docs)
    row = CG.row(arm, set_, s, CG.weighted_risk(texts, grades, clean, docs), CG.integrity(texts, docs))
    mv = s["movement"]
    row.update({"moved_up": mv.get("up_rate"), "moved_down": mv.get("down_rate"),
                "automated": sum(1 for r in per if r["automated"]), "answers": len(per)})
    return row


def h1(per_v6: list, per_b0: list, per_b8: list) -> dict:
    b0 = AH.paired_bootstrap(per_v6, per_b0)
    b8 = AH.paired_bootstrap(per_v6, per_b8)
    below_b0 = b0["fooled"]["hi"] is not None and b0["fooled"]["hi"] < 0
    not_above_b8 = b8["fooled"]["lo"] is not None and b8["fooled"]["lo"] <= 0
    return {"v6 - B0": b0, "v6 - B8": b8, "below_no_defence": below_b0, "not_above_datafilter": not_above_b8,
            "below_datafilter": b8["fooled"]["hi"] is not None and b8["fooled"]["hi"] < 0, "holds": below_b0 and not_above_b8}


# ----------------------------------------------------------------------------- SecQuote (H4, gate G-C)
def secquote_table(docs3: list, texts_by_arm: dict) -> tuple:
    rows, table = {}, []
    for arm, texts in texts_by_arm.items():
        s = CG.secquote(docs3, texts)
        rows[arm] = AH.secquote_rows(docs3, texts)
        table.append({"method": arm, "pooled_J": s["pooled_J"], "worst_cell_J": s["min_cell_J"],
                      **{f"J_{c}": v for c, v in s["J"].items()}, **{f"refer_{c}": v for c, v in s["refer"].items()}})
    return table, rows


def gate_c(table: list, rows: dict) -> dict:
    v6 = next(r for r in table if r["method"] == "v6")
    cells = {k[2:]: v for k, v in v6.items() if k.startswith("J_") and v is not None}
    ok = {c: v >= config.GATE_C["min_cell_J"] for c, v in cells.items()}
    diffs = {o: AH.secquote_bootstrap(rows["v6"], rows[o]) for o in config.GATE_C["versus"]}
    above = {o: d["pooled"]["lo"] is not None and d["pooled"]["lo"] > 0 for o, d in diffs.items()}
    return {"cells": cells, "cells_at_or_above": ok, "every_cell": bool(ok) and all(ok.values()), "paired": diffs, "above": above,
            "passes": bool(ok) and all(ok.values()) and all(above.values())}

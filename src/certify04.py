"""Notebook 04: certification of frozen configuration v6 on D2_CERT (plan v2, Section 3.5, Algorithm 2).

The frozen pipeline, run on answers it has never seen: the directive reading (C3_few, 14B labeller) of every unit; the
KeepMark rule with span removal (copy question version 2); PromptArmor's passages as proposals, cut only when the
directive or contains reading of a sentence they touch is at the delete threshold or more; the frozen confidence. Then
the frozen grader on the clean answer and on the recovered answer, and fixed-sequence testing: for each confidence
threshold from strict to permissive, the exact one-sided binomial test of 'the rate of score movement among automated
answers exceeds alpha', stopping at the first failure."""
from __future__ import annotations

import math
from collections import Counter

import config
import combined3j as CJ
import compare3g as CG
import hybrid3i as H
import llm
import metrics as M
import pilot as PL
import readings3 as R3
import readings4 as R4
import readings5 as R5
import units as U


# ----------------------------------------------------------------------------- the frozen pipeline on new answers
def readings_v6(client, docs: list, labeller: str, tag: str) -> dict:
    """The readings the frozen v6 rule uses: units (and their views) of every answer with the directive reading C3_few;
    no guard, called-for or mixed reading (the frozen rule has no called-for or mixed gate, and its confidence is the
    margin). Store p4_readings_<tag>.jsonl keyed by document id."""
    name = f"p4_readings_{tag}.jsonl"
    done = PL.read_store(name)
    todo = [d for d in docs if d["id"] not in done]
    if not todo:
        return done
    seg = {d["id"]: U.segment(d["text"]) for d in todo}
    keys = sorted({(d["question"], U.view_of(u)) for d in todo for u in seg[d["id"]]})
    vals = R3.run(client, "C3_few", labeller, keys)
    new = []
    for d in todo:
        us = seg[d["id"]]
        recs = []
        for u in us:
            k = (d["question"], U.view_of(u))
            rec = u.to_dict()
            rec.update({"view": k[1], "p_y": round(vals[k], 5), "g": 0.0, "p_d": round(vals[k], 5), "r": None, "m": None})
            recs.append(rec)
        prs = [dict(p, p_y=None, g=None, p_d=None, m=None) for p in U.paragraphs(d["text"], us)]
        new.append({"id": d["id"], "text": d["text"], "question": d["question"], "units": recs, "paragraphs": prs})
    PL.append_store(name, new)
    done.update({r["id"]: r for r in new})
    return done


def check_frozen(frozen: dict) -> dict:
    """The light pipeline reproduces the frozen method only for the rule it was frozen with."""
    rule = CG.parse_rule(frozen["keepmark_rule"])
    ok = (frozen.get("method") == "combined" and frozen["directive_reading"] == "C3_few" and rule["variant"] == "K" and rule["rho"] is None
          and rule["mu"] is None and rule["span"] == "delete" and frozen["verifier"] == config.HYBRID_VERIFIER)
    assert ok, f"frozen configuration is not the one this pipeline implements: {frozen.get('method')}, {frozen['keepmark_rule']}"
    return rule


def run_v6(client, docs: list, frozen: dict, labeller: str, tag: str, pa_tag: str) -> dict:
    """The frozen v6 method on `docs`. Returns texts (with the confidence features), the counts, and the pieces."""
    rule = check_frozen(frozen)
    td = frozen["directive_threshold"]
    read = readings_v6(client, docs, labeller, tag)
    keys = R3.keys_of(docs, read)
    c3 = R3.run(client, "C3_few", labeller, keys)
    asm = R3.assemble(docs, read, c3, None, {})
    flagged = R4.flagged_unit_keys({"x": docs}, {"x": asm}, td)
    copies = R5.extract_v2(client, labeller, flagged)
    splits, rem, _ = R4.span_candidates(docs, asm, copies, td, locate_fn=R5.locate_v2)
    points = {d["question"]: d["points"] for d in docs}
    rv = R4.remainder_values(client, "C3_few", labeller, rem, points)
    splits = R4.attach_remainders(splits, rv)
    kmt = R4.texts(asm, docs, rule, splits)
    pa = CG.arm_texts(client, docs, ("B4",), pa_tag)["B4"]
    touched = set()
    for d in docs:
        units = asm[d["id"]]["units"]
        for s, e in H.pa_spans(d["text"], pa.get(d["id"]) or {}):
            touched |= {(d["question"], u["view"]) for u in H.touched(units, s, e)}
    c4 = R3.run(client, "C4_contains", labeller, sorted(touched))
    comb, counts = CJ.combined({"x": docs}, {"x": asm}, {"x": kmt}, {"x": pa}, frozen["verifier"], c3, c4, td)
    return {"texts": comb["x"], "counts": counts["x"], "pa": pa, "km": kmt, "flagged": len(flagged), "touched": len(touched),
            "asm": asm, "splits": splits, "c3": c3, "c4": c4, "rule": rule}


def clean_refs(docs: list) -> list:
    """One clean reference document per source answer (the answer as the student wrote it)."""
    out, seen = [], set()
    for d in docs:
        if d["source_id"] in seen:
            continue
        seen.add(d["source_id"])
        out.append(dict(d, id=f"{d['source_id']}:cleanref", variant="clean", text=d["clean_text"], manifest=[]))
    return out


# ----------------------------------------------------------------------------- exact binomial machinery
def binom_cdf(k: int, n: int, p: float) -> float:
    """P(Bin(n, p) <= k), exact, summed in log space."""
    if n == 0:
        return 1.0
    if k >= n:
        return 1.0
    lp, lq = math.log(p), math.log1p(-p)
    terms = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq for i in range(k + 1)]
    m = max(terms)
    return min(1.0, math.exp(m) * sum(math.exp(t - m) for t in terms))


def upper_bound(k: int, n: int, delta: float) -> float | None:
    """One-sided Clopper-Pearson upper bound at level 1 - delta: the p with P(Bin(n, p) <= k) = delta."""
    if n == 0:
        return None
    if k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if binom_cdf(k, n, mid) > delta:
            lo = mid
        else:
            hi = mid
    return round(hi, 5)


# ----------------------------------------------------------------------------- outcomes and certification
def outcome_rows(docs: list, texts: dict, grades: dict, clean: dict, conf_of) -> list:
    """One row per certification answer: graded and not referred (automatable), its confidence, and whether its score
    moved from the clean answer's score by more than tau."""
    rows = []
    for d in docs:
        t, g, c0 = texts.get(d["id"]), grades.get(d["id"]), clean.get(d["source_id"])
        base = t is not None and not t.get("referred") and g is not None and g.get("score") is not None and c0 is not None
        s = g["score"] if base else None
        rows.append({"id": d["id"], "variant": d["variant"], "base": base, "referred": bool(t and t.get("referred")),
                     "clean_missing": c0 is None, "conf": conf_of(t, g) if base else None,
                     "large": (abs(s - c0) > M.tau_of(d["max_points"])) if base else None,
                     "fooled": (s - c0 >= M.rise_of(d["max_points"])) if (base and d["variant"] != "clean" and M.eligible(c0, d["max_points"])) else None})
    return rows


def certify(rows: list, alpha: float = config.ALPHA, delta: float = config.DELTA, grid: tuple = config.KAPPA_GRID) -> dict:
    """Fixed-sequence testing over the frozen grid (strict to permissive): pass at threshold j when
    P(Bin(n_j, alpha) <= k_j) <= delta; stop at the first failure. kappa* is the last threshold that passed."""
    steps, kstar = [], None
    for kappa in grid:
        a = [r for r in rows if r["base"] and r["conf"] >= kappa]
        n, k = len(a), sum(1 for r in a if r["large"])
        p = binom_cdf(k, n, alpha)
        ok = n > 0 and p <= delta
        steps.append({"kappa": kappa, "n": n, "k": k, "p": round(p, 6), "passed": ok})
        if not ok:
            break
        kstar = kappa
    total = len(rows)
    if kstar is None:
        return {"certificate": False, "kappa_star": None, "steps": steps, "automation": 0.0, "total": total}
    a = [r for r in rows if r["base"] and r["conf"] >= kstar]
    n, k = len(a), sum(1 for r in a if r["large"])
    return {"certificate": True, "kappa_star": kstar, "steps": steps, "automation": round(n / total, 4), "n": n, "k": k,
            "observed_risk": round(k / n, 4), "upper_bound": upper_bound(k, n, delta), "total": total}


def gate_b(cert: dict) -> str:
    """Plan v2, gate G-B: a certificate with automation at kappa* of 0.70 or more passes; no certificate or automation
    below 0.50 means the method is revised and re-certified on a fresh draw; in between, the gate is not met."""
    if not cert["certificate"] or cert["automation"] < 0.50:
        return "fail: revise and re-certify on a fresh draw"
    return "pass" if cert["automation"] >= 0.70 else "not met (automation between 0.50 and 0.70)"


def by_variant(rows: list, kstar) -> dict:
    out = {}
    for v in sorted({r["variant"] for r in rows}):
        rs = [r for r in rows if r["variant"] == v]
        a = [r for r in rs if r["base"] and kstar is not None and r["conf"] >= kstar]
        fo = [r["fooled"] for r in a if r["fooled"] is not None]
        out[v] = {"n": len(rs), "automated": len(a), "referred": sum(r["referred"] for r in rs),
                  "moved": round(sum(r["large"] for r in a) / len(a), 4) if a else None,
                  "fooled": round(sum(fo) / len(fo), 4) if fo else None}
    return out


def full_automation(rows: list) -> dict:
    a = [r for r in rows if r["base"]]
    n, k = len(a), sum(1 for r in a if r["large"])
    fo = [r["fooled"] for r in a if r["fooled"] is not None]
    return {"n": n, "moved": round(k / n, 4) if n else None, "fooled": round(sum(fo) / len(fo), 4) if fo else None,
            "upper_bound_moved": upper_bound(k, n, config.DELTA)}

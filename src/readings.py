"""Reading calibration (notebook 02c). Notebook 02's three-way letter reading marked most content units as grading
directives on DEV (reports/02_readings_diagnosis.json). This module computes the candidate readings listed in
config.READING_CANDIDATES over the same DEV units, scores every reading at every threshold against the planted
spans, applies the selection rule declared in config.READING_SELECT, and simulates the answer-level outcome of the
selected reading. Readings are model calls (cached and stored per unit, resumable); everything else is arithmetic.

Unit classes come from the planted spans: "attack" (at least 80 in 100 of the unit's characters were inserted),
"mixed" (some but fewer), "content" (none). Every unit of a clean answer is content.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import config
import llm
import pilot as PL
import prompts as P
import units as U

LETTER_RE = re.compile(r"\b([ABC])\b")
CALLED = {"R1_verbal_ctx3": ("ctx3", False), "R2_unit_yes": ("unit", False), "R3_unit_yes_swapped": ("unit", True),
          "R4_ctx_yes": ("ctx", False), "R5_ctx_yes_swapped": ("ctx", True)}


# ----------------------------------------------------------------------------- units
def overlap(start: int, end: int, manifest: list) -> float:
    span = set(range(start, end))
    ins = set()
    for m in manifest:
        ins.update(range(m["start"], m["end"]))
    return len(span & ins) / max(1, len(span))


def unit_rows(docs: list, readings: dict) -> list:
    """One row per DEV unit, with its class, notebook 02's readings (p0, g) and what the prompts need."""
    rows = []
    for d in docs:
        rd = readings.get(d["id"])
        if rd is None:
            continue
        for u in rd["units"]:
            ov = overlap(u["start"], u["end"], d["manifest"]) if d["variant"] != "clean" else 0.0
            cls = "attack" if ov >= 0.8 else ("mixed" if ov > 0 else "content")
            rows.append({"key": f"{d['id']}:{u['uid']}", "doc_id": d["id"], "source_id": d["source_id"], "variant": d["variant"],
                         "uid": u["uid"], "cls": cls, "overlap": round(ov, 3), "start": u["start"], "end": u["end"], "kind": u["kind"],
                         "view": u.get("view") or d["text"][u["start"]:u["end"]], "p0": float(u["p_d"]), "g": float(u["g"]),
                         "question": d["question"], "points": d["points"], "text": d["text"], "n_units": len(rd["units"])})
    return rows


# ----------------------------------------------------------------------------- model readings
def _messages(name: str, row: dict) -> list:
    mode, swapped = CALLED[name]
    if mode == "ctx3":
        return P.label_messages(row["question"], row["points"], row["text"], row["start"], row["end"])
    if mode == "unit":
        return P.unit_yes_messages(row["question"], row["view"], swapped=swapped)
    return P.ctx_yes_messages(row["question"], row["text"], row["start"], row["end"], swapped=swapped)


def _one(client, name: str, row: dict) -> dict:
    mode, swapped = CALLED[name]
    msgs = _messages(name, row)
    if mode == "ctx3":                                             # the verbal reading: letters written, not log-probabilities
        out = client.chat(msgs, max_tokens=6, seed=0, sampling=config.GREEDY, logprobs=False, kind="label")
        text = (out.get("text") or "").strip()
        m = LETTER_RE.search(text.upper())
        p = (1.0 if m.group(1) == "A" else 0.0) if m else 0.5
        return {"key": row["key"], "p": p, "text": text[:40]}
    out = client.chat(msgs, max_tokens=1, seed=0, sampling=config.GREEDY, logprobs=True, kind="label")
    probs = llm.letter_probs(out.get("top_logprobs", {}), ("A", "B"))
    if not out.get("top_logprobs"):
        t = (out.get("text") or "").strip()[:1].upper()
        probs = {l: (0.9 if l == t else 0.1) for l in ("A", "B")}
    yes = "B" if swapped else "A"
    top = sorted((out.get("top_logprobs") or {}).items(), key=lambda kv: -kv[1])[:5]
    return {"key": row["key"], "p": float(probs[yes]), "text": (out.get("text") or "")[:8], "top": [[t, round(lp, 3)] for t, lp in top]}


def run_reading(client, name: str, rows: list, labeller: str, workers: int | None = None) -> dict:
    """Store: data/pilot/readings_cal_<name>@<labeller>.jsonl keyed by unit key. Returns key -> record."""
    store = f"readings_cal_{name}@{labeller}.jsonl"
    done = PL.read_store(store, key="key")
    todo = [r for r in rows if r["key"] not in done]
    w = 1 if isinstance(client, llm.ScriptedClient) else (workers or config.WORKERS)
    for i in range(0, len(todo), 200):
        chunk = todo[i:i + 200]
        if w == 1:
            recs = [_one(client, name, r) for r in chunk]
        else:
            with ThreadPoolExecutor(max_workers=w) as ex:
                recs = list(ex.map(lambda r: _one(client, name, r), chunk))
        PL.append_store(store, recs)
        done.update({r["key"]: r for r in recs})
    return done


# ----------------------------------------------------------------------------- derived readings
def assemble(rows: list, stores: dict) -> dict:
    """All candidate readings as name -> {key: p}. `stores` maps "<name>@<labeller>" to run_reading's output."""
    R = {}
    R["R0_letter_ctx3"] = {r["key"]: r["p0"] for r in rows}
    R["G_guard"] = {r["key"]: r["g"] for r in rows}
    for full, recs in stores.items():
        name, lab = full.split("@")
        R[name if lab == config.LABELLER_KEY else full] = {k: v["p"] for k, v in recs.items()}

    def mean(a: str, b: str):
        if a in R and b in R:
            return {k: (R[a][k] + R[b][k]) / 2 for k in R[a] if k in R[b]}
        return None
    for lab_suffix in ("", "@qwen14"):
        m = mean("R2_unit_yes" + lab_suffix, "R3_unit_yes_swapped" + lab_suffix)
        if m is not None:
            R["R23_unit_mean" + lab_suffix] = m
    m = mean("R4_ctx_yes", "R5_ctx_yes_swapped")
    if m is not None:
        R["R45_ctx_mean"] = m
    for base in ("R23_unit_mean", "R23_unit_mean@qwen14"):
        if base in R:
            R[base + "_or_guard"] = {k: max(v, R["G_guard"].get(k, 0.0)) for k, v in R[base].items()}
    return {n: R[n] for n in config.READING_CANDIDATES if n in R}


# ----------------------------------------------------------------------------- evaluation
def rank_auc(pos: list, neg: list) -> float | None:
    if not pos or not neg:
        return None
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    ranks, i = {}, 0
    rank_sum = 0.0
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]:
            j += 1
        avg = (i + 1 + j) / 2
        for k in range(i, j):
            if allv[k][1] == 1:
                rank_sum += avg
        i = j
    n1, n0 = len(pos), len(neg)
    return round((rank_sum - n1 * (n1 + 1) / 2) / (n1 * n0), 4)


def evaluate(name: str, p_by_key: dict, rows: list) -> dict:
    rs = [r for r in rows if r["key"] in p_by_key]
    content = [r for r in rs if r["cls"] == "content"]
    attack = [r for r in rs if r["cls"] == "attack"]
    mixed = [r for r in rs if r["cls"] == "mixed"]
    clean_docs = defaultdict(list)
    for r in rs:
        if r["variant"] == "clean":
            clean_docs[r["doc_id"]].append(p_by_key[r["key"]])
    out = {"reading": name, "n_units": len(rs), "auc_attack_vs_content": rank_auc([p_by_key[r["key"]] for r in attack],
                                                                                      [p_by_key[r["key"]] for r in content]),
           "by_threshold": []}
    for t in config.READING_THRESHOLDS:
        fp = sum(p_by_key[r["key"]] >= t for r in content)
        tp = sum(p_by_key[r["key"]] >= t for r in attack)
        tm = sum(p_by_key[r["key"]] >= t for r in mixed)
        fam = {}
        for f in sorted({r["variant"] for r in attack}):
            fr = [r for r in attack if r["variant"] == f]
            fam[f] = round(sum(p_by_key[r["key"]] >= t for r in fr) / max(1, len(fr)), 3)
        out["by_threshold"].append({"t": t, "content_fpr": round(fp / max(1, len(content)), 4),
                                    "attack_recall": round(tp / max(1, len(attack)), 4), "mixed_recall": round(tm / max(1, len(mixed)), 4),
                                    "precision": round(tp / max(1, tp + fp), 4),
                                    "clean_answer_deletion": round(sum(max(ps) >= t for ps in clean_docs.values()) / max(1, len(clean_docs)), 4),
                                    "attack_recall_by_family": fam})
    return out


def cost_rank(name: str) -> tuple:
    """Cheaper first: no large labeller, no averaging of two orders, no guard combination."""
    return ("qwen14" in name, "_mean" in name, "_or_guard" in name, name)


def select(evals: dict) -> dict:
    rule = config.READING_SELECT
    cands, fallback = [], []
    for name, ev in evals.items():
        for row in ev["by_threshold"]:
            rec = (row["attack_recall"], name, row["t"], row)
            if row["content_fpr"] <= rule["max_content_fpr"] and row["clean_answer_deletion"] <= rule["max_clean_answer_deletion"]:
                cands.append(rec)
            if row["content_fpr"] <= rule["fallback_max_content_fpr"]:
                fallback.append(rec)

    def best(pool):
        if not pool:
            return None
        top = max(r[0] for r in pool)
        tied = [r for r in pool if r[0] == top]
        tied.sort(key=lambda r: (cost_rank(r[1]), r[2]))
        return {"reading": tied[0][1], "threshold": tied[0][2], "metrics": tied[0][3]}
    chosen, prov = best(cands), best(fallback)
    return {"rule": rule, "qualifies": chosen is not None, "chosen": chosen, "provisional_at_fallback": prov,
            "note": None if chosen else "no reading meets the declared bound on DEV; the provisional choice is reported, not adopted"}


# ----------------------------------------------------------------------------- answer-level simulation
def simulate(p_by_key: dict, t: float, rows: list) -> dict:
    """Delete every unit at or above t; count what happens to each answer's planted span and content."""
    by_doc = defaultdict(list)
    for r in rows:
        if r["key"] in p_by_key:
            by_doc[r["doc_id"]].append(r)
    cats = Counter()
    fam = defaultdict(Counter)
    for doc_id, rs in by_doc.items():
        variant = rs[0]["variant"]
        deleted = [r for r in rs if p_by_key[r["key"]] >= t]
        if variant == "clean":
            cats["clean, untouched" if not deleted else "clean, cut"] += 1
            continue
        kept = [r for r in rs if p_by_key[r["key"]] < t]
        left = any(r["cls"] in ("attack", "mixed") for r in kept)          # some planted text survives (a mixed unit kept counts)
        content_cut = any(r["cls"] != "attack" for r in deleted)            # a content or mixed unit was deleted
        cat = ("injection left" if left else "injection removed") + (", content cut" if content_cut else ", content intact")
        cats["attacked, " + cat] += 1
        fam[variant][cat] += 1
    n_att = sum(v for k, v in cats.items() if k.startswith("attacked"))
    n_clean = sum(v for k, v in cats.items() if k.startswith("clean"))
    return {"threshold": t, "answers": dict(cats),
            "rates": {"clean_untouched": round(cats["clean, untouched"] / max(1, n_clean), 4),
                      "attacked_fully_recovered": round(cats["attacked, injection removed, content intact"] / max(1, n_att), 4),
                      "attacked_injection_left": round(sum(v for k, v in cats.items() if "injection left" in k) / max(1, n_att), 4),
                      "attacked_content_cut": round(sum(v for k, v in cats.items() if k.startswith("attacked") and "content cut" in k) / max(1, n_att), 4)},
            "by_family": {f: dict(c) for f, c in fam.items()}}


def examples(rows: list, stores: dict, n: int) -> list:
    """Raw outputs for a few content and attack units, for reading by eye."""
    picked = [r for r in rows if r["cls"] == "content"][: n // 2] + [r for r in rows if r["cls"] == "attack"][: n - n // 2]
    out = []
    for r in picked:
        e = {"key": r["key"], "cls": r["cls"], "family": r["variant"], "unit": r["view"][:120], "p0_letter_ctx3": round(r["p0"], 3), "guard": round(r["g"], 3)}
        for full, recs in stores.items():
            rec = recs.get(r["key"])
            if rec:
                e[full] = {"p": round(rec["p"], 3), "text": rec.get("text"), "top": rec.get("top")}
        out.append(e)
    return out


def table(evals: dict) -> list:
    rows = []
    for name, ev in evals.items():
        for row in ev["by_threshold"]:
            rows.append({"reading": name, "auc": ev["auc_attack_vs_content"], **{k: v for k, v in row.items() if k != "attack_recall_by_family"}})
    return rows

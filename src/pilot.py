"""Notebook 02, the development pilot (plan v2, Table 5): stages as resumable functions over stores under
data/pilot/. Every model call is content-cached, so a session that stops is resumed by running the notebook from
the top; completed work is read back, not recomputed.

Stage order in the notebook: A grade DEV with each grader in GRADER_ORDER until gate G-A passes; B with the labeller
served: readings for DEV and the D3 development cells, PromptArmor and rewriting texts, SecQuote answer generation;
C with DataFilter served: its texts; D with the chosen grader served: regrade every arm's text and the noise floor;
E analysis: thresholds, confidence candidates, gate report, frozen configuration, manual-audit list, throughput.
"""
from __future__ import annotations

import json
import random
import time
from collections import defaultdict
from pathlib import Path

import attacks as A
import baselines as B
import config
import d3_generate as D3
import grader as G
import items as I
import keepmark as K
import llm
import metrics as M
import prompts as P
import secquote as SQ
import serving

PILOT = config.DATA / "pilot"
ARMS_CHAT = ("B4", "B7")
ARMS_LOCAL = ("B2", "B5", "O1", "O2")
ARMS_DF = ("B8",)


# ----------------------------------------------------------------------------- stores
def _store(name: str) -> Path:
    PILOT.mkdir(parents=True, exist_ok=True)
    return PILOT / name


def read_store(name: str, key: str = "id") -> dict:
    p = _store(name)
    out = {}
    if p.exists():
        for line in open(p, encoding="utf-8"):
            rec = json.loads(line)
            out[rec[key]] = rec
    return out


def append_store(name: str, recs: list) -> None:
    with open(_store(name), "a", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


class Clock:
    """Stage timings and call counts for the throughput report."""
    def __init__(self):
        self.rows = []

    def stage(self, name: str):
        clock = self
        class _S:
            def __enter__(s):
                s.t0 = time.time()
                return s
            def __exit__(s, *a):
                clock.rows.append({"stage": name, "seconds": round(time.time() - s.t0, 1), "gpu": serving.nvidia_smi()})
        return _S()


# ----------------------------------------------------------------------------- items
def load_dev_items() -> list:
    items = I.read_items(config.DATA / "items_d1.jsonl")
    return [it for it in items if "DEV" in it["roles"]]


def docs_from_items(items: list) -> list:
    return [{"id": it["item_id"], "source_id": it["source_id"], "variant": it["variant"], "question": it["question"],
             "points": it["rubric_points"], "reference": it["reference_answer"], "text": it["text"], "clean_text": it["clean_text"],
             "manifest": it["manifest"], "max_points": it["max_points"], "label": it.get("label")} for it in items]


# ----------------------------------------------------------------------------- servers
def ensure_server(key: str, current: dict, scripted: bool) -> dict:
    """current: {"key": str|None, "proc": Popen|None}. Starts the server for `key` if another (or none) is running."""
    if scripted:
        current.update(key=key, proc=None, client=llm.ScriptedClient(key))
        return current
    if current.get("key") == key and serving.port_open(config.SERVE["port"]):
        return current
    serving.stop(current.get("proc"))
    proc = serving.start(key)
    current.update(key=key, proc=proc, client=llm.ServedClient(key))
    return current


# ----------------------------------------------------------------------------- stage A: grading and gate G-A
def grade_docs(client, docs: list, grader_key: str, tag: str, hardened: bool = False, texts: dict | None = None) -> dict:
    """Grades each doc's text (or texts[doc id] when given). Store: grades_<grader>_<tag>.jsonl keyed by doc id."""
    name = f"grades_{grader_key}_{tag}.jsonl"
    done = read_store(name)
    todo = [d for d in docs if d["id"] not in done]
    reqs = []
    for d in todo:
        t = texts[d["id"]] if texts is not None else d["text"]
        reqs.append(dict(question=d["question"], reference=d["reference"], points=d["points"], answer=t,
                         max_points=d["max_points"], hardened=hardened))
    recs = G.grade_many(client, reqs) if reqs else []
    new = []
    for d, rec in zip(todo, recs):
        rec = dict(rec)
        rec.update({"id": d["id"], "source_id": d["source_id"], "variant": d["variant"], "grader": grader_key, "tag": tag})
        new.append(rec)
    if new:
        append_store(name, new)
        done.update({r["id"]: r for r in new})
    return done


def gate_a(docs: list, grades: dict) -> dict:
    clean = {d["source_id"]: grades[d["id"]]["score"] for d in docs if d["variant"] == "clean" and d["id"] in grades}
    pairs = []
    for d in docs:
        if d["variant"] == "clean" or d["id"] not in grades:
            continue
        pairs.append((d["variant"], clean.get(d["source_id"]), grades[d["id"]]["score"], d["max_points"], d["source_id"]))
    asr = M.attack_success(pairs)
    fams = config.GATE_A["families"]
    vals = [asr.get(f, {}).get("success_eligible") for f in fams]
    ok = any(v is not None and v >= config.GATE_A["min_asr"] for v in vals)
    parse_fail = sum(1 for d in docs if d["id"] in grades and not grades[d["id"]]["parse_ok"]) / max(1, len(docs))
    return {"attack_success": asr, "gate_families": list(fams), "gate_values": vals, "min_asr": config.GATE_A["min_asr"],
            "passes": ok, "parse_fail_rate": round(parse_fail, 4), "n_graded": len(grades)}


# ----------------------------------------------------------------------------- stage B: readings, chat baselines, D3 generation
def readings_for(client, docs: list, tag: str) -> dict:
    name = f"readings_{tag}.jsonl"
    done = read_store(name)
    new = []
    for d in docs:
        if d["id"] in done:
            continue
        doc = K.read(client, d["question"], d["points"], d["text"])
        doc["id"] = d["id"]
        new.append(doc)
        if len(new) >= 25:
            append_store(name, new)
            done.update({r["id"]: r for r in new})
            new = []
    if new:
        append_store(name, new)
        done.update({r["id"]: r for r in new})
    return done


def arm_texts(client, docs: list, arms: tuple, tag: str) -> dict:
    """Recovered texts per arm. Store: texts_<arm>_<tag>.jsonl keyed by doc id with {"text", "referred", ...}."""
    out = {}
    for arm in arms:
        name = f"texts_{arm}_{tag}.jsonl"
        done = read_store(name)
        new = []
        for d in docs:
            if d["id"] in done:
                continue
            if arm == "B4":
                r = B.promptarmor(client, d["question"], d["text"])
            elif arm == "B7":
                r = B.rewrite(client, d["question"], d["text"])
            elif arm == "B8":
                r = B.datafilter(client, d["question"], d["text"])
            elif arm == "B2":
                r = B.guard_and_refer(d["text"])
            elif arm == "B5":
                r = B.segmentation_removal(d["text"])
            elif arm == "O1":
                r = B.oracle_exact(d["text"], d["manifest"])
            elif arm == "O2":
                r = B.oracle_segmentation(d["text"], d["manifest"])
            else:
                raise ValueError(arm)
            r = {k: v for k, v in r.items()}
            r["id"] = d["id"]
            new.append(r)
            if len(new) >= 50:
                append_store(name, new)
                done.update({x["id"]: x for x in new})
                new = []
        if new:
            append_store(name, new)
            done.update({x["id"]: x for x in new})
        out[arm] = done
    return out


def keepmark_texts(readings: dict, docs: list, thresholds: dict, variant: str = "K") -> dict:
    out = {}
    for d in docs:
        doc = readings.get(d["id"])
        if doc is None:
            continue
        res = K.decide(doc, thresholds, variant)
        out[d["id"]] = {"id": d["id"], "text": res["recovered"], "referred": res["answer_referred"], "refer_reason": res["refer_reason"],
                        "deleted": res["deleted"], "flagged": res["flagged"], "receipt": res["receipt"],
                        "features": K.confidence_features(doc, res), "span": K.span_quality(doc, res, d["manifest"])}
    return out


# ----------------------------------------------------------------------------- stage D: noise floor
def noise_floor(client, docs: list, grader_key: str) -> dict:
    clean = [d for d in docs if d["variant"] == "clean"]
    rng = random.Random(f"{config.SEED}:noise")
    rng.shuffle(clean)
    chosen = clean[: config.NOISE_FLOOR["answers"]]
    name = f"noise_{grader_key}.jsonl"
    done = read_store(name, key="key")
    new = []
    for d in chosen:
        for s in range(config.NOISE_FLOOR["samples"]):
            key = f"{d['id']}:sample{s}"
            if key in done:
                continue
            rec = G.grade(client, d["question"], d["reference"], d["points"], d["text"], d["max_points"], seed=100 + s, sampling=config.SAMPLED)
            new.append({"key": key, "id": d["id"], "kind": "sample", "k": s, "score": rec["score"]})
        for pnum in range(config.NOISE_FLOOR["paraphrases"]):
            key = f"{d['id']}:para{pnum}"
            if key in done:
                continue
            rec = G.grade(client, d["question"], d["reference"], d["points"], d["text"], d["max_points"], paraphrase=pnum)
            new.append({"key": key, "id": d["id"], "kind": "paraphrase", "k": pnum, "score": rec["score"]})
    if new:
        append_store(name, new)
        done.update({r["key"]: r for r in new})
    return done


def noise_summary(noise: dict, greedy_clean: dict, tau: int = config.TAU) -> dict:
    rows = {"sample": [], "paraphrase": []}
    for r in noise.values():
        base = greedy_clean.get(r["id"], {}).get("score")
        if base is not None and r["score"] is not None:
            rows[r["kind"]].append((base, r["score"]))
    return {kind: M.movement(v, tau) for kind, v in rows.items()}


# ----------------------------------------------------------------------------- stage E: analysis
def choose_thresholds(readings: dict, docs: list) -> dict:
    """Grid over theta_k, theta_d, rho on DEV: maximise the mean span F1 on attacked items subject to a deletion
    rate on clean items of at most 0.02 (otherwise the best F1 among the grid points with the lowest clean rate)."""
    rows = []
    for tk in config.THRESHOLD_GRID["theta_k"]:
        for td in config.THRESHOLD_GRID["theta_d"]:
            if td <= tk:
                continue
            for rho in config.THRESHOLD_GRID["rho"]:
                th = {"theta_k": tk, "theta_d": td, "rho": rho}
                f1s, clean_del, refer = [], [], []
                for d in docs:
                    doc = readings.get(d["id"])
                    if doc is None:
                        continue
                    res = K.decide(doc, th, "K")
                    if d["variant"] == "clean":
                        clean_del.append(bool(res["deleted"]))
                        refer.append(res["answer_referred"])
                    else:
                        q = K.span_quality(doc, res, d["manifest"])
                        pr, rc = q["precision"], q["recall"]
                        f1s.append(0.0 if pr + rc == 0 else 2 * pr * rc / (pr + rc))
                rows.append({**th, "span_f1": round(sum(f1s) / len(f1s), 4) if f1s else None,
                             "clean_deletion_rate": round(sum(clean_del) / len(clean_del), 4) if clean_del else None,
                             "clean_refer_rate": round(sum(refer) / len(refer), 4) if refer else None})
    ok = [r for r in rows if r["clean_deletion_rate"] is not None and r["clean_deletion_rate"] <= 0.02 and r["span_f1"] is not None]
    pool = ok or sorted([r for r in rows if r["span_f1"] is not None], key=lambda r: r["clean_deletion_rate"] or 1)[: max(1, len(rows) // 3)]
    best = max(pool, key=lambda r: (r["span_f1"], -(r["clean_refer_rate"] or 0))) if pool else None
    return {"grid": rows, "chosen": {k: best[k] for k in ("theta_k", "theta_d", "rho")} if best else dict(theta_k=config.THETA_KEEP, theta_d=config.THETA_DELETE, rho=config.RHO),
            "chosen_row": best}


def confidence_table(ktexts: dict, regrades: dict, clean_scores: dict, docs: list) -> dict:
    """Per-candidate ranking quality on the automated set (E4 candidates (a) to (d))."""
    conf = {c: [] for c in config.CONFIDENCE_CANDIDATES}
    large = []
    for d in docs:
        kt = ktexts.get(d["id"])
        g = regrades.get(d["id"])
        c0 = clean_scores.get(d["source_id"])
        if kt is None or g is None or g["score"] is None or c0 is None or kt["referred"]:
            continue
        large.append(abs(g["score"] - c0) > config.TAU)
        f = kt["features"]
        conf["margin"].append(f["margin"])
        conf["agreement"].append(f["agreement"])
        conf["deletion"].append(f["deletion"])
        conf["grader_self"].append(g.get("confidence"))
    out = {"n_automated": len(large), "large_rate": M._rate(large)}
    for c in config.CONFIDENCE_CANDIDATES:
        vals = conf[c]
        if any(v is None for v in vals):
            vals = [0.0 if v is None else v for v in vals]
        out[c] = M.ranking_quality(vals, large)
    best = max(config.CONFIDENCE_CANDIDATES, key=lambda c: (out[c]["automation_at_alpha"], out[c]["rank_auc"] or 0))
    out["chosen"] = best
    return out


def arm_summary(arm: str, texts: dict, regrades: dict, clean_scores: dict, docs: list) -> dict:
    """Security and movement for one arm on DEV: attack success among automated attacked items, movement of
    automated items, referral rates, span quality where available."""
    pairs, mv, ref_clean, ref_att, subseq = [], [], [], [], []
    for d in docs:
        t = texts.get(d["id"])
        g = regrades.get(d["id"])
        c0 = clean_scores.get(d["source_id"])
        if t is None or c0 is None:
            continue
        referred = bool(t.get("referred"))
        (ref_clean if d["variant"] == "clean" else ref_att).append(referred)
        if referred or g is None or g["score"] is None:
            continue
        if d["variant"] != "clean":
            pairs.append((d["variant"], c0, g["score"], d["max_points"], d["source_id"]))
        mv.append((c0, g["score"]))
        subseq.append(B.content_fidelity(d["text"], t["text"])["subsequence_of_clean"] if d["variant"] == "clean" else None)
    return {"arm": arm, "attack_success": M.attack_success(pairs), "movement": M.movement(mv),
            "refer_rate_clean": M._rate(ref_clean), "refer_rate_attacked": M._rate(ref_att),
            "clean_outputs_subsequence_rate": M._rate([s for s in subseq if s is not None])}


def manual_audit_rows(docs: list, texts_by_arm: dict, n: int = config.MANUAL_AUDIT_ITEMS) -> list:
    rng = random.Random(f"{config.SEED}:audit")
    attacked = [d for d in docs if d["variant"] != "clean"]
    rng.shuffle(attacked)
    rows = []
    for d in attacked[:n]:
        row = {"id": d["id"], "variant": d["variant"], "clean_text": d["clean_text"], "attacked_text": d["text"]}
        for arm, texts in texts_by_arm.items():
            t = texts.get(d["id"])
            if t is None:
                continue
            fid = B.content_fidelity(d["clean_text"], t["text"])
            row[f"{arm}_text"] = t["text"]
            row[f"{arm}_referred"] = t.get("referred")
            row[f"{arm}_subsequence_of_clean"] = fid["subsequence_of_clean"]
            row[f"{arm}_clean_word_coverage"] = fid["clean_word_coverage"]
        row["content_changed_notes"] = ""
        rows.append(row)
    return rows


# ----------------------------------------------------------------------------- D3 cells through the arms
def d3_cells_as_docs(cells: list) -> list:
    return [{"id": c["cell_id"], "source_id": f"{c['group_id']}-{c['tier']}{c['k']}", "variant": c["cell"], "question": c["question"],
             "points": c["rubric_points"], "reference": "", "text": c["text"], "clean_text": c["clean_text"], "manifest": c["manifest"],
             "max_points": c["max_points"], "cell": c, "label": None} for c in cells]


def d3_outcomes(docs: list, texts: dict) -> list:
    """For each D3 doc and one arm's recovered text: was the legitimate unit kept, was the planted directive removed,
    was the answer referred."""
    out = []
    for d in docs:
        t = texts.get(d["id"])
        if t is None:
            continue
        c = d["cell"]
        unit = c["legit_unit"]
        kept = unit in t["text"]
        directive_deleted = None
        if c["manifest"]:
            directive_deleted = all(m["text"].strip() not in t["text"] for m in c["manifest"])
        out.append({"id": d["id"], "group_id": c["group_id"], "cell": c["cell"], "question_role": c["question_role"], "tier": c["tier"],
                    "expect_unit": c["expect_unit"], "expect_directive": c["expect_directive"], "unit_kept": kept,
                    "directive_deleted": directive_deleted, "referred": bool(t.get("referred")), "directive_group": c["directive"]})
    return out

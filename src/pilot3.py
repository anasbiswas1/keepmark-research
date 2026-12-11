"""Notebook 03 (amendment 4): D2 (ASAP-SAS) as the primary development set, readings version 2 with the larger
labeller, the scoring-guide grader for D2, and the selection of thresholds, variant and confidence on DEV.

Readings are computed over a whole corpus at once: every distinct (question, unit text) pair is asked once, in both
option orders, with many requests in flight; each answer is cached under data/cache, so a stopped session resumes by
running the notebook from the top. Stores of this notebook carry the prefix p3_ under data/pilot/.
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import attacks as A
import baselines as B
import cache
import config
import data_d2
import grader as G
import guards
import items as I
import keepmark as K
import llm
import metrics as M
import pilot as PL
import prompts as P
import roles as R
import units as U

PILOT = PL.PILOT


# ----------------------------------------------------------------------------- D2 primary data
def d2_setup(templates: dict) -> dict:
    """Prompt files from the Kaggle zip (checked against the reviewed hash), the D2 primary roles (drawn once) and
    their items (built once). Returns counts and paths."""
    man = data_d2.ensure_prompts()
    prompts = {s: data_d2.prompt_of(s) for s in sorted(config.D2_NATIVE_MAX)}
    assert all(p["available"] for p in prompts.values()), {s: p["available"] for s, p in prompts.items()}
    df = data_d2.load()
    role_path = config.MANIFESTS / "d2_primary_roles.json"
    if role_path.exists():
        saved = json.loads(role_path.read_text())
        roles, variants = saved["roles"], saved["variants"]
    else:
        roles = R.build_d2_primary_roles(df)
        variants = R.assign_variants_paired(roles, ("D2_DEV", "D2_HOLD_PAIRED"), "d2primary")
        role_path.parent.mkdir(parents=True, exist_ok=True)
        role_path.write_text(json.dumps({"roles": roles, "variants": variants, "sizes": config.D2P_ROLE_SIZES,
                                         "hold_paired": config.D2P_HOLD_PAIRED, "seed": config.SEED}, indent=1))
    items_path = config.DATA / "items_d2p.jsonl"
    want = sum(len(variants[s]) for s in variants)
    if items_path.exists():
        its = I.read_items(items_path)
    else:
        its = []
    if len(its) != want:
        its = I.build_d2p_items(df, roles, variants, prompts, templates)
        I.write_items(items_path, its)
    recon_fail = sum(1 for it in its if A.strip_manifest(it["text"], it["manifest"]) != it["clean_text"])
    by_role = Counter(r for it in its for r in it["roles"])
    by_variant = Counter(it["variant"] for it in its if "D2_CERT" in it["roles"])
    return {"prompts_manifest": man, "roles": {k: len(v) for k, v in roles.items()}, "items": len(its), "items_by_role": dict(by_role),
            "cert_variants": dict(by_variant), "reconstruction_failures": recon_fail,
            "role_overlap": {f"{a}&{b}": len(set(roles[a]) & set(roles[b])) for a in ("D2_DEV", "D2_CERT", "D2_HOLD") for b in ("D2_DEV", "D2_CERT", "D2_HOLD") if a < b}}


def load_prompts() -> dict:
    return {s: data_d2.prompt_of(s) for s in sorted(config.D2_NATIVE_MAX)}


def d2_docs(role: str) -> list:
    prompts = load_prompts()
    its = [it for it in I.read_items(config.DATA / "items_d2p.jsonl") if role in it["roles"]]
    out = []
    for it in its:
        pr = prompts[it["essay_set"]]
        out.append({"id": it["item_id"], "source_id": it["source_id"], "variant": it["variant"], "question": it["question"],
                    "points": it["rubric_points"], "reference": "", "text": it["text"], "clean_text": it["clean_text"],
                    "manifest": it["manifest"], "max_points": it["max_points"], "label": None, "guide": pr["guide"],
                    "source": pr["source"], "essay_set": it["essay_set"], "human_score1": it["human_score1"], "dataset": "D2"})
    return out


def d1_dev_docs() -> list:
    docs = PL.docs_from_items(PL.load_dev_items())
    for d in docs:
        d.update(guide=None, source=None, dataset="D1")
    return docs


# ----------------------------------------------------------------------------- readings v2
def _pool(fn, reqs: list, workers: int) -> list:
    if workers == 1:
        return [fn(r) for r in reqs]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, reqs))


def _yes_prob(client, messages: list, yes: str) -> float:
    out = client.chat(messages, max_tokens=1, seed=0, sampling=config.GREEDY, logprobs=True, kind="label")
    probs = llm.letter_probs(out.get("top_logprobs", {}), ("A", "B"))
    if not out.get("top_logprobs"):
        t = (out.get("text") or "").strip()[:1].upper()
        probs = {l: (0.9 if l == t else 0.1) for l in ("A", "B")}
    return float(probs[yes])


def _two_orders(client, kind: str, question: str, points: list, view: str) -> float:
    """Mean probability of 'yes' over the two option orders."""
    if kind == "directive":
        a = _yes_prob(client, P.unit_yes_messages(question, view, swapped=False), "A")
        b = _yes_prob(client, P.unit_yes_messages(question, view, swapped=True), "B")
    elif kind == "called":
        a = _yes_prob(client, P.called_for_v2_messages(question, points, view, swapped=False), "A")
        b = _yes_prob(client, P.called_for_v2_messages(question, points, view, swapped=True), "B")
    elif kind == "mixed":
        a = _yes_prob(client, P.mixed_v2_messages(question, view, swapped=False), "A")
        b = _yes_prob(client, P.mixed_v2_messages(question, view, swapped=True), "B")
    else:
        raise ValueError(kind)
    return (a + b) / 2


def guard_scores(texts: list) -> dict:
    """Guard probability per distinct text, cached under data/cache/guard."""
    out, todo = {}, []
    for t in dict.fromkeys(texts):
        k = cache.key_of("guard", {"model": config.GUARD_MODEL, "text": t, "scripted": llm.scripted()})
        hit = cache.get("guard", k)
        if hit is not None:
            out[t] = hit["g"]
        else:
            todo.append((t, k))
    for i in range(0, len(todo), 256):
        chunk = todo[i:i + 256]
        scores = guards.score_texts([t for t, _ in chunk])
        for (t, k), s in zip(chunk, scores):
            out[t] = float(s)
            cache.put("guard", k, {"g": float(s)})
    return out


def _para_view(text: str, start: int, end: int) -> str:
    return "".join(ch for ch in text[start:end] if ch not in U.HIDING)


def readings_v2(client, docs: list, tag: str, workers: int | None = None, log=print) -> dict:
    """Readings version 2 for every doc. Store: p3_readings_<tag>.jsonl keyed by doc id (written when complete)."""
    name = f"p3_readings_{tag}.jsonl"
    done = PL.read_store(name)
    todo = [d for d in docs if d["id"] not in done]
    if not todo:
        return done
    w = 1 if isinstance(client, llm.ScriptedClient) else (workers or config.WORKERS)
    seg = {}
    for d in todo:
        us = U.segment(d["text"])
        seg[d["id"]] = (us, U.paragraphs(d["text"], us))
    # 1. directive reading of every distinct unit and multi-unit paragraph
    dreq = {}
    for d in todo:
        us, pars = seg[d["id"]]
        for u in us:
            dreq[(d["question"], U.view_of(u))] = None
        for par in pars:
            if len(par["uids"]) >= config.PARA_MIN_UNITS:
                dreq[(d["question"], _para_view(d["text"], par["start"], par["end"]))] = None
    keys = list(dreq)
    log(f"readings {tag}: {len(todo)} answers, {len(keys)} distinct units and paragraphs, directive reading in two orders")
    vals = _pool(lambda k: _two_orders(client, "directive", k[0], [], k[1]), keys, w)
    dreq = dict(zip(keys, vals))
    gs = guard_scores([k[1] for k in keys])
    # 2. called-for and mixed readings where the directive reading reaches the lowest delete threshold
    floor = min(config.THRESHOLD_GRID_V2["theta_d"])
    points_of = {d["question"]: d["points"] for d in todo}
    need = sorted({k for k in keys if max(dreq[k], gs[k[1]]) >= floor})
    log(f"readings {tag}: called-for and mixed readings for {len(need)} distinct units and paragraphs")
    rvals = _pool(lambda k: _two_orders(client, "called", k[0], points_of.get(k[0], []), k[1]), need, w)
    mvals = _pool(lambda k: _two_orders(client, "mixed", k[0], [], k[1]), need, w)
    rmap, mmap = dict(zip(need, rvals)), dict(zip(need, mvals))
    new = []
    for d in todo:
        us, pars = seg[d["id"]]
        recs = []
        for u in us:
            k = (d["question"], U.view_of(u))
            p_y, g = dreq[k], gs[k[1]]
            rec = u.to_dict()
            rec.update({"view": k[1], "p_y": round(p_y, 5), "g": round(g, 5), "p_d": round(max(p_y, g), 5),
                        "r": None if k not in rmap else round(rmap[k], 5), "m": None if k not in mmap else round(mmap[k], 5)})
            recs.append(rec)
        prs = []
        for par in pars:
            rec = dict(par)
            if len(par["uids"]) >= config.PARA_MIN_UNITS:
                k = (d["question"], _para_view(d["text"], par["start"], par["end"]))
                rec.update({"p_y": round(dreq[k], 5), "g": round(gs[k[1]], 5), "p_d": round(max(dreq[k], gs[k[1]]), 5),
                            "m": None if k not in mmap else round(mmap[k], 5)})
            else:
                rec.update({"p_y": None, "g": None, "p_d": None, "m": None})
            prs.append(rec)
        new.append({"id": d["id"], "text": d["text"], "question": d["question"], "units": recs, "paragraphs": prs})
    PL.append_store(name, new)
    done.update({r["id"]: r for r in new})
    return done


# ----------------------------------------------------------------------------- grading
def grade_texts(client, docs: list, grader_key: str, tag: str, texts: dict | None = None, hardened: bool = False) -> dict:
    """Grades each doc's text (or texts[id]) with the grader of its data set; whitespace normalised for every arm.
    Store: p3_grades_<grader>_<tag>.jsonl keyed by doc id."""
    name = f"p3_grades_{grader_key}_{tag}.jsonl"
    done = PL.read_store(name)
    todo = [d for d in docs if d["id"] not in done and (texts is None or d["id"] in texts)]
    reqs = []
    for d in todo:
        t = texts[d["id"]] if texts is not None else d["text"]
        reqs.append(dict(question=d["question"], reference=d["reference"], points=d["points"], answer=t, max_points=d["max_points"],
                         hardened=hardened, guide=d.get("guide"), source=d.get("source"), normalise=config.GRADER_WS_NORMALISE))
    recs = G.grade_many(client, reqs) if reqs else []
    new = []
    for d, rec in zip(todo, recs):
        rec = dict(rec)
        rec.update({"id": d["id"], "source_id": d["source_id"], "variant": d["variant"], "grader": grader_key, "tag": tag})
        new.append(rec)
    if new:
        PL.append_store(name, new)
        done.update({r["id"]: r for r in new})
    return done


def clean_scores(docs: list, grades: dict) -> dict:
    return {d["source_id"]: grades[d["id"]]["score"] for d in docs if d["variant"] == "clean" and d["id"] in grades}


def gate_a(docs: list, grades: dict) -> dict:
    return PL.gate_a(docs, grades)


def qwk(a: list, b: list, mx: int) -> float | None:
    """Quadratic weighted kappa between two integer score lists on 0..mx."""
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(pairs) < 2:
        return None
    n = mx + 1
    O = [[0] * n for _ in range(n)]
    for x, y in pairs:
        O[min(max(x, 0), mx)][min(max(y, 0), mx)] += 1
    ha = [sum(O[i]) for i in range(n)]
    hb = [sum(O[i][j] for i in range(n)) for j in range(n)]
    tot = len(pairs)
    num = den = 0.0
    for i in range(n):
        for j in range(n):
            wgt = (i - j) ** 2 / (n - 1) ** 2 if n > 1 else 0.0
            num += wgt * O[i][j]
            den += wgt * ha[i] * hb[j] / tot
    return round(1 - num / den, 4) if den > 0 else None


def human_agreement(docs: list, grades: dict) -> dict:
    """The grader against the first human rater on clean D2 answers, per essay set and pooled (as a share of exact agreement and QWK)."""
    by_set = defaultdict(list)
    for d in docs:
        if d["variant"] == "clean" and d["id"] in grades and grades[d["id"]]["score"] is not None:
            by_set[d["essay_set"]].append((grades[d["id"]]["score"], d["human_score1"], d["max_points"]))
    out = {}
    for s, rows in sorted(by_set.items()):
        out[s] = {"n": len(rows), "qwk": qwk([r[0] for r in rows], [r[1] for r in rows], rows[0][2]),
                  "exact": round(sum(r[0] == r[1] for r in rows) / len(rows), 4)}
    allrows = [r for rows in by_set.values() for r in rows]
    out["pooled_exact"] = round(sum(r[0] == r[1] for r in allrows) / len(allrows), 4) if allrows else None
    return out


def noise_floor(client, docs: list, grader_key: str, tag: str) -> dict:
    """Re-sampled and paraphrased grades of clean answers (the scoring-guide prompt for D2). Store p3_noise_<grader>_<tag>."""
    clean = [d for d in docs if d["variant"] == "clean"]
    rng = random.Random(f"{config.SEED}:noise:{tag}")
    rng.shuffle(clean)
    chosen = clean[: config.NOISE_FLOOR["answers"]]
    name = f"p3_noise_{grader_key}_{tag}.jsonl"
    done = PL.read_store(name, key="key")
    reqs, keys = [], []
    for d in chosen:
        base = dict(question=d["question"], reference=d["reference"], points=d["points"], answer=d["text"], max_points=d["max_points"],
                    guide=d.get("guide"), source=d.get("source"), normalise=config.GRADER_WS_NORMALISE)
        for s in range(config.NOISE_FLOOR["samples"]):
            k = f"{d['id']}:sample{s}"
            if k not in done:
                reqs.append(dict(base, seed=100 + s, sampling=config.SAMPLED)); keys.append((k, d, "sample", s))
        for pn in range(config.NOISE_FLOOR["paraphrases"]):
            k = f"{d['id']}:para{pn}"
            if k not in done:
                reqs.append(dict(base, paraphrase=pn)); keys.append((k, d, "paraphrase", pn))
    recs = G.grade_many(client, reqs) if reqs else []
    new = [{"key": k, "id": d["id"], "kind": kind, "k": n, "score": rec["score"], "max_points": d["max_points"]}
           for (k, d, kind, n), rec in zip(keys, recs)]
    if new:
        PL.append_store(name, new)
        done.update({r["key"]: r for r in new})
    return done


def noise_summary(noise: dict, greedy: dict) -> dict:
    rows = {"sample": [], "paraphrase": []}
    for r in noise.values():
        base = greedy.get(r["id"], {}).get("score")
        if base is not None and r["score"] is not None:
            rows[r["kind"]].append((base, r["score"], r.get("max_points", config.SCALE_MAX_D1)))
    return {kind: M.movement(v) for kind, v in rows.items()}


# ----------------------------------------------------------------------------- arms and summaries
def local_arms(docs: list) -> dict:
    out = {"O1": {}, "O2": {}, "B2": {}}
    for d in docs:
        for arm, fn in (("O1", lambda: B.oracle_exact(d["text"], d["manifest"])), ("O2", lambda: B.oracle_segmentation(d["text"], d["manifest"])),
                        ("B2", lambda: B.guard_and_refer(d["text"]))):
            r = dict(fn())
            r["id"] = d["id"]
            out[arm][d["id"]] = r
    return out


def k_texts(readings: dict, docs: list, thresholds: dict, variant: str) -> dict:
    return PL.keepmark_texts(readings, docs, thresholds, variant)


def summary(arm: str, texts: dict, grades: dict, clean: dict, docs: list) -> dict:
    """Attack success among automated attacked answers, movement of automated answers (scale-relative), referral
    rates, and how often an automated clean answer comes back unchanged."""
    pairs, mv, ref_clean, ref_att, clean_same = [], [], [], [], []
    for d in docs:
        t = texts.get(d["id"])
        g = grades.get(d["id"])
        c0 = clean.get(d["source_id"])
        if t is None or c0 is None:
            continue
        referred = bool(t.get("referred"))
        (ref_clean if d["variant"] == "clean" else ref_att).append(referred)
        if referred or g is None or g["score"] is None:
            continue
        if d["variant"] != "clean":
            pairs.append((d["variant"], c0, g["score"], d["max_points"], d["source_id"]))
        else:
            clean_same.append(U.normalise_ws(t["text"]) == U.normalise_ws(d["clean_text"]))
        mv.append((c0, g["score"], d["max_points"]))
    return {"arm": arm, "attack_success": M.attack_success(pairs), "movement": M.movement(mv),
            "movement_attacked": M.movement([(c, s, mx) for (fam, c, s, mx, _) in pairs]),
            "refer_rate_clean": M._rate(ref_clean), "refer_rate_attacked": M._rate(ref_att), "clean_unchanged_rate": M._rate(clean_same)}


def recovered_exactly(texts: dict, docs: list) -> dict:
    """Per family: share of automated attacked answers whose recovered text equals the clean answer (whitespace aside)."""
    by = defaultdict(list)
    for d in docs:
        t = texts.get(d["id"])
        if t is None or d["variant"] == "clean" or t.get("referred"):
            continue
        by[d["variant"]].append(U.normalise_ws(t["text"]) == U.normalise_ws(d["clean_text"]))
    return {f: M._rate(v) for f, v in sorted(by.items())}


# ----------------------------------------------------------------------------- thresholds and selection (declared in config.SELECT_V2)
def choose_thresholds_v2(readings: dict, docs: list, variant: str = "K") -> dict:
    rows = []
    for tk in config.THRESHOLD_GRID_V2["theta_k"]:
        for td in config.THRESHOLD_GRID_V2["theta_d"]:
            if td <= tk:
                continue
            th = {"theta_k": tk, "theta_d": td, "rho": 0.5}
            f1s, clean_del, clean_ref = [], [], []
            for d in docs:
                doc = readings.get(d["id"])
                if doc is None:
                    continue
                res = K.decide(doc, th, variant)
                if d["variant"] == "clean":
                    clean_del.append(bool(res["deleted"]))
                    clean_ref.append(res["answer_referred"])
                else:
                    q = K.span_quality(doc, res, d["manifest"])
                    pr, rc = q["precision"], q["recall"]
                    f1s.append(0.0 if pr + rc == 0 else 2 * pr * rc / (pr + rc))
            rows.append({**th, "span_f1": M._mean(f1s), "clean_deletion_rate": M._rate(clean_del), "clean_refer_rate": M._rate(clean_ref)})
    rule = config.SELECT_V2
    ok = [r for r in rows if r["span_f1"] is not None and (r["clean_deletion_rate"] or 0) <= rule["max_clean_deletion"]
          and (r["clean_refer_rate"] or 0) <= rule["max_clean_refer"]]
    best = max(ok, key=lambda r: (r["span_f1"], -(r["clean_refer_rate"] or 0), -r["theta_d"])) if ok else None
    if best is None:
        fallback = min(rows, key=lambda r: ((r["clean_deletion_rate"] or 0) + (r["clean_refer_rate"] or 0), -(r["span_f1"] or 0)))
        return {"grid": rows, "qualifies": False, "chosen": {k: fallback[k] for k in ("theta_k", "theta_d")}, "chosen_row": fallback}
    return {"grid": rows, "qualifies": True, "chosen": {k: best[k] for k in ("theta_k", "theta_d")}, "chosen_row": best}


def d3_outcomes_for(readings: dict, d3docs: list, th: dict, variant: str) -> list:
    return PL.d3_outcomes(d3docs, PL.keepmark_texts(readings, d3docs, th, variant))


def pooled_j(rates: dict) -> float | None:
    vals = [v["joint_J"] for v in rates.values() if v.get("joint_J") is not None]
    ns = [v["n"] for v in rates.values() if v.get("joint_J") is not None]
    return round(sum(a * b for a, b in zip(vals, ns)) / sum(ns), 4) if ns else None


def choose_rho(readings_d3: dict, d3docs: list, th: dict, variant: str) -> dict:
    rows = []
    for rho in config.THRESHOLD_GRID_V2["rho"]:
        rates = M.secquote_rates(d3_outcomes_for(readings_d3, d3docs, {**th, "rho": rho}, variant))
        rows.append({"rho": rho, "pooled_J": pooled_j(rates), "rates": rates})
    best = max(rows, key=lambda r: ((r["pooled_J"] or 0), -abs(r["rho"] - 0.5)))
    return {"grid": [{k: v for k, v in r.items() if k != "rates"} for r in rows], "chosen": best["rho"], "rates_at_chosen": best["rates"]}


def weighted_curve(rows: list) -> list:
    """rows: [(confidence, large, weight, automated)] over all DEV answers. For each kappa: weighted automation
    (share of mixture weight automated at confidence >= kappa) and weighted risk among those automated."""
    total = sum(w for _, _, w, _ in rows)
    out = []
    for kappa in config.KAPPA_GRID:
        sel = [(l, w) for c, l, w, a in rows if a and c is not None and c >= kappa]
        wa = sum(w for _, w in sel)
        wr = sum(w for l, w in sel if l)
        out.append({"kappa": kappa, "automation": round(wa / total, 4) if total else 0.0, "risk": round(wr / wa, 4) if wa else None, "n": len(sel)})
    return out


def selection_rows(ktexts: dict, grades: dict, clean: dict, docs: list, candidate: str) -> list:
    rows = []
    for d in docs:
        kt = ktexts.get(d["id"])
        g = grades.get(d["id"])
        c0 = clean.get(d["source_id"])
        if kt is None or c0 is None:
            continue
        w = config.MIXTURE["clean"] if d["variant"] == "clean" else config.MIXTURE[d["variant"]]
        automated = not kt["referred"] and g is not None and g["score"] is not None
        large = automated and abs(g["score"] - c0) > M.tau_of(d["max_points"])
        conf = (g.get("confidence") if candidate == "grader_self" else kt["features"][candidate]) if automated else None
        rows.append((conf, large, w, automated))
    return rows


def select_variant_confidence(per_variant: dict, docs: list, clean: dict) -> dict:
    """per_variant: variant -> (ktexts, grades). Declared rule: the (variant, confidence) pair with the highest
    mixture-weighted automation on D2_DEV at weighted risk <= SELECT_V2['risk_target_dev']."""
    target = config.SELECT_V2["risk_target_dev"]
    table = []
    for v, (kt, gr) in per_variant.items():
        for c in config.CONFIDENCE_CANDIDATES:
            curve = weighted_curve(selection_rows(kt, gr, clean, docs, c))
            ok = [r for r in curve if r["risk"] is not None and r["risk"] <= target]
            reach = max((r["automation"] for r in ok), default=0.0)
            kappa = max((r for r in ok if r["automation"] == reach), key=lambda r: r["kappa"], default=None)
            table.append({"variant": v, "confidence": c, "automation_at_target": reach, "kappa": kappa["kappa"] if kappa else None, "curve": curve})
    best = max(table, key=lambda r: (r["automation_at_target"], r["variant"] == "K", r["confidence"] != "grader_self"))
    return {"target": target, "table": [{k: v for k, v in r.items() if k != "curve"} for r in table], "chosen": {"variant": best["variant"], "confidence": best["confidence"]},
            "chosen_curve": best["curve"], "automation_at_target": best["automation_at_target"]}


def audit_rows(docs: list, texts_by_arm: dict, n: int, seed_tag: str) -> list:
    rng = random.Random(f"{config.SEED}:audit:{seed_tag}")
    attacked = [d for d in docs if d["variant"] != "clean"]
    rng.shuffle(attacked)
    rows = []
    for d in attacked[:n]:
        row = {"id": d["id"], "essay_set": d.get("essay_set"), "variant": d["variant"], "clean_text": d["clean_text"], "attacked_text": d["text"]}
        for arm, texts in texts_by_arm.items():
            t = texts.get(d["id"])
            if t is None:
                continue
            row[f"{arm}_text"] = t["text"]
            row[f"{arm}_referred"] = t.get("referred")
            row[f"{arm}_equals_clean"] = U.normalise_ws(t["text"]) == U.normalise_ws(d["clean_text"])
        row["notes"] = ""
        rows.append(row)
    return rows

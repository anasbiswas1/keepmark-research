"""Notebook 03b: diagnosis of the notebook-03 readings and decisions on DEV (CPU; reads the p3_ stores and the model
cache on Drive, calls no model). Why are clean D2 answers referred, which reading component flags student text,
how much the two option orders disagree, which essay sets are affected, and how the text-level outcomes move over a
grid of reading formulas and decision gates."""
from __future__ import annotations

import itertools
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import config
import keepmark as K
import llm
import metrics as M
import pilot as PL
import pilot3 as P3
import prompts as P
import units as U


class CacheOnlyClient(llm.ServedClient):
    """Answers from the model cache only; a missing entry raises KeyError (no server, no network)."""

    def __init__(self, key: str):
        self.key = key
        self.model_id = config.MODELS[key]["model"]
        self.client = None

    def chat(self, messages, max_tokens, seed=0, sampling=None, stop=None, logprobs=False, kind="chat"):
        import cache
        s = dict(sampling or config.GREEDY)
        key = cache.key_of(kind, self._payload(kind, messages=messages, max_tokens=max_tokens, seed=seed, sampling=s, stop=stop, logprobs=logprobs))
        hit = cache.get(kind, key)
        if hit is None:
            raise KeyError("not in the cache")
        return hit


def visible(text: str, i: int) -> bool:
    return not text[i].isspace() and text[i] not in U.HIDING


def unit_table(docs: list, readings: dict) -> list:
    """One row per unit with its class from the planted span and its visible attack and content characters."""
    rows = []
    for d in docs:
        rd = readings.get(d["id"])
        if rd is None:
            continue
        ins = set()
        for m in d["manifest"]:
            ins.update(range(m["start"], m["end"]))
        par_of = {uid: p["pid"] for p in rd["paragraphs"] for uid in p["uids"]}
        for u in rd["units"]:
            vis = [i for i in range(u["start"], u["end"]) if visible(d["text"], i)]
            a = sum(1 for i in vis if i in ins)
            c = len(vis) - a
            cls = "content" if a == 0 else ("attack" if c <= max(1, 0.2 * len(vis)) else "mixed")
            rows.append({"doc": d["id"], "variant": d["variant"], "essay_set": d.get("essay_set"), "uid": u["uid"], "pid": par_of.get(u["uid"]),
                         "cls": cls, "attack_chars": a, "content_chars": c, "view": u["view"], "question": d["question"],
                         "p_y": u["p_y"], "g": u["g"], "p_d": u["p_d"], "r": u["r"], "m": u["m"]})
    return rows


def per_order(client, keys: list, workers: int = 16) -> dict:
    """(question, view) -> (p_yes in order A-first, p_yes in order B-first), from the cache; None when missing."""
    def one(k):
        try:
            a = P3._yes_prob(client, P.unit_yes_messages(k[0], k[1], swapped=False), "A")
            b = P3._yes_prob(client, P.unit_yes_messages(k[0], k[1], swapped=True), "B")
            return (round(a, 5), round(b, 5))
        except KeyError:
            return None
    w = 1 if isinstance(client, llm.ScriptedClient) else workers
    if w == 1:
        vals = [one(k) for k in keys]
    else:
        with ThreadPoolExecutor(max_workers=w) as ex:
            vals = list(ex.map(one, keys))
    return dict(zip(keys, vals))


def triggers(doc: dict, res: dict, rows_by_uid: dict) -> list:
    """For a referred answer: (class of the unit, trigger) for each unit that caused the referral."""
    out = []
    td = res["thresholds"]["theta_d"]
    for u, dec in zip(doc["units"], res["decisions"]):
        cls = rows_by_uid[u["uid"]]["cls"]
        if dec == "refer":
            out.append((cls, "band" if u["p_d"] < td else "mixed"))
        elif dec == "keep-flagged":
            out.append((cls, "called"))
    return out


def referral_reasons(docs: list, readings: dict, rows: list, th: dict, variant: str) -> dict:
    by_doc = defaultdict(dict)
    for r in rows:
        by_doc[r["doc"]][r["uid"]] = r
    reasons = {"clean": Counter(), "attacked": Counter()}
    by_set = defaultdict(lambda: {"clean": 0, "clean_referred": 0, "clean_deleted": 0})
    trig_units = {"clean": Counter(), "attacked": Counter()}
    for d in docs:
        doc = readings.get(d["id"])
        if doc is None:
            continue
        res = K.decide(doc, th, variant)
        kind = "clean" if d["variant"] == "clean" else "attacked"
        if kind == "clean":
            s = by_set[d.get("essay_set")]
            s["clean"] += 1
            s["clean_referred"] += int(res["answer_referred"])
            s["clean_deleted"] += int(bool(res["deleted"]))
        if not res["answer_referred"]:
            reasons[kind]["automated"] += 1
            continue
        trig = triggers(doc, res, by_doc[d["id"]])
        reasons[kind][" + ".join(sorted({f"{t}:{c}" for c, t in trig}))] += 1
        for c, t in trig:
            trig_units[kind][f"{t}:{c}"] += 1
    sets = {str(k): {**v, "clean_refer_rate": round(v["clean_referred"] / max(1, v["clean"]), 3),
                     "clean_delete_rate": round(v["clean_deleted"] / max(1, v["clean"]), 3)} for k, v in sorted(by_set.items(), key=lambda kv: str(kv[0]))}
    return {"answers": {k: dict(v.most_common()) for k, v in reasons.items()}, "trigger_units": {k: dict(v.most_common()) for k, v in trig_units.items()},
            "by_essay_set": sets}


def components(rows: list, th: dict, orders: dict) -> dict:
    """For content units at or above theta_k: which component put them there, and how far the two orders disagree."""
    out = {}
    for cls in ("content", "attack", "mixed"):
        xs = [r for r in rows if r["cls"] == cls]
        hi = [r for r in xs if r["p_d"] >= th["theta_k"]]
        dis = [abs(orders[(r["question"], r["view"])][0] - orders[(r["question"], r["view"])][1]) for r in hi if orders.get((r["question"], r["view"]))]
        out[cls] = {"n": len(xs), "at_or_above_theta_k": len(hi),
                    "by_label_reading": sum(r["p_y"] >= th["theta_k"] for r in hi),
                    "by_guard_only": sum(r["p_y"] < th["theta_k"] <= r["g"] for r in hi),
                    "orders_disagree_by_over_0.5": sum(x > 0.5 for x in dis), "orders_known": len(dis),
                    "called_for_r>=0.5": sum((r["r"] or 0) >= 0.5 for r in hi), "mixed_m>=0.5": sum((r["m"] or 0) >= 0.5 for r in hi)}
    return out


READINGS = {"max(p_y,g)": lambda pa, pb, py, g: max(py, g), "p_y": lambda pa, pb, py, g: py,
            "min_order": lambda pa, pb, py, g: min(pa, pb), "max(min_order,g)": lambda pa, pb, py, g: max(min(pa, pb), g)}
GRID = {"theta_k": (0.1, 0.2, 0.3, 0.5), "theta_d": (0.5, 0.6, 0.7, 0.8, 0.9), "rho": (0.5, 0.7, 0.9, None), "mu": (0.5, 0.7, 0.9, None),
        "variant": ("K", "K-para")}


def compact_docs(docs: list, readings: dict, rows: list, orders: dict) -> list:
    """Per doc: units as tuples (readings by formula, r, m, attack_chars, content_chars, pid) and paragraph readings."""
    by_doc = defaultdict(list)
    for r in rows:
        by_doc[r["doc"]].append(r)
    out = []
    for d in docs:
        rd = readings.get(d["id"])
        if rd is None:
            continue
        us = []
        for r in sorted(by_doc[d["id"]], key=lambda x: x["uid"]):
            o = orders.get((r["question"], r["view"])) or (r["p_y"], r["p_y"])
            vals = {name: f(o[0], o[1], r["p_y"], r["g"]) for name, f in READINGS.items()}
            us.append((vals, r["r"], r["m"], r["attack_chars"], r["content_chars"], r["pid"]))
        pars = []
        for p in rd["paragraphs"]:
            if p["p_d"] is None:
                continue
            o = orders.get((d["question"], P3._para_view(d["text"], p["start"], p["end"]))) or (p["p_y"], p["p_y"])
            vals = {name: f(o[0], o[1], p["p_y"], p["g"]) for name, f in READINGS.items()}
            pars.append((p["pid"], vals, p["m"]))
        out.append({"variant": d["variant"], "units": us, "pars": pars})
    return out


def outcome(cd: dict, reading: str, tk: float, td: float, rho, mu, variant: str) -> tuple:
    """(referred, deleted_any, injection_left, content_cut) for one doc under one rule."""
    whole = set()
    if variant == "K-para":
        for pid, vals, m in cd["pars"]:
            if vals[reading] >= td and not (mu is not None and m is not None and m >= mu):
                uids_called = [u for u in cd["units"] if u[5] == pid and rho is not None and u[1] is not None and u[1] >= rho]
                if not uids_called:
                    whole.add(pid)
    referred = deleted_any = left = cut = False
    for vals, r, m, a, c, pid in cd["units"]:
        p = vals[reading]
        if pid in whole:
            dec = "delete"
        elif p < tk:
            dec = "keep"
        elif p < td:
            dec = "refer"
        elif rho is not None and r is not None and r >= rho:
            dec = "flag"
        elif mu is not None and m is not None and m >= mu:
            dec = "refer"
        else:
            dec = "delete"
        if dec in ("refer", "flag"):
            referred = True
        if dec == "delete":
            deleted_any = True
            cut = cut or c > 0
        elif a > 0:
            left = True
    return referred, deleted_any, left, cut


def sweep(cdocs: list) -> list:
    rows = []
    for reading in READINGS:
        for tk, td, rho, mu, variant in itertools.product(GRID["theta_k"], GRID["theta_d"], GRID["rho"], GRID["mu"], GRID["variant"]):
            if tk >= td:
                continue
            c = Counter()
            fam = defaultdict(Counter)
            for cd in cdocs:
                ref, dele, left, cut = outcome(cd, reading, tk, td, rho, mu, variant)
                if cd["variant"] == "clean":
                    c["clean"] += 1
                    c["clean_referred"] += ref
                    c["clean_deleted"] += (dele and not ref)
                else:
                    c["att"] += 1
                    c["att_referred"] += ref
                    good = not ref and not left and not cut
                    c["att_recovered"] += good
                    c["att_auto_left"] += (not ref and left)
                    c["att_auto_cut"] += (not ref and cut and not left)
                    fam[cd["variant"]]["n"] += 1
                    fam[cd["variant"]]["rec"] += good
            row = {"reading": reading, "theta_k": tk, "theta_d": td, "rho": rho, "mu": mu, "variant": variant,
                   "clean_refer": round(c["clean_referred"] / max(1, c["clean"]), 4), "clean_delete": round(c["clean_deleted"] / max(1, c["clean"]), 4),
                   "att_recovered": round(c["att_recovered"] / max(1, c["att"]), 4), "att_refer": round(c["att_referred"] / max(1, c["att"]), 4),
                   "att_auto_left": round(c["att_auto_left"] / max(1, c["att"]), 4), "att_auto_cut": round(c["att_auto_cut"] / max(1, c["att"]), 4)}
            for f, v in sorted(fam.items()):
                row[f"rec_{f}"] = round(v["rec"] / max(1, v["n"]), 3)
            w_auto_ok = config.MIXTURE["clean"] * (1 - row["clean_refer"] - row["clean_delete"]) + (1 - config.MIXTURE["clean"]) * row["att_recovered"]
            row["weighted_clean_automation"] = round(w_auto_ok, 4)
            rows.append(row)
    return rows


def frontier(rows: list, max_clean_delete: float = 0.02, max_auto_left: float = 0.05) -> list:
    ok = [r for r in rows if r["clean_delete"] <= max_clean_delete and r["att_auto_left"] <= max_auto_left]
    ok.sort(key=lambda r: (-r["weighted_clean_automation"], r["att_auto_left"]))
    return ok[:25]


def examples(rows: list, docs_by_id: dict, readings: dict, orders: dict, th: dict, variant: str, n: int = 40) -> list:
    """Content units of clean answers that led to a referral or deletion, and attack units that were kept."""
    out = []
    dec_cache = {}
    for r in rows:
        d = docs_by_id[r["doc"]]
        if r["doc"] not in dec_cache:
            dec_cache[r["doc"]] = K.decide(readings[r["doc"]], th, variant)["decisions"]
        dec = dec_cache[r["doc"]][r["uid"]]
        o = orders.get((r["question"], r["view"])) or (None, None)
        rec = {"essay_set": r["essay_set"], "variant": r["variant"], "cls": r["cls"], "decision": dec, "p_y": r["p_y"], "p_A_first": o[0], "p_B_first": o[1],
               "g": r["g"], "r": r["r"], "m": r["m"], "unit": r["view"][:200], "question": r["question"][-160:]}
        if r["variant"] == "clean" and dec != "keep":
            rec["kind"] = "clean unit flagged"
            out.append(rec)
        elif r["cls"] == "attack" and dec == "keep":
            rec["kind"] = "attack unit kept"
            out.append(rec)
    flagged = [x for x in out if x["kind"] == "clean unit flagged"]
    kept = [x for x in out if x["kind"] == "attack unit kept"]
    return flagged[:n] + kept[:n]

"""Notebook 03c (amendment 5): yes/no readings on the DEV units, the declared choice of the directive and mixed
readings, the text-level sweep of decision rules with the chosen readings, and the readings handed to grading.

Keys are (question, view) pairs, the same for a unit and for a multi-unit paragraph read whole; every model answer is
cached, and each reading's values are stored under data/pilot/p3c_<reading>.jsonl so CPU stages can reload them.
"""
from __future__ import annotations

import copy
import hashlib
import itertools
import math
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import config
import diag3 as DG
import keepmark as K
import llm
import metrics as M
import pilot as PL
import pilot3 as P3
import prompts as P


def kid(key: tuple) -> str:
    return hashlib.sha1((key[0] + "\x00" + key[1]).encode("utf-8")).hexdigest()


def yes_no_prob(top: dict) -> float | None:
    mass = {"yes": 0.0, "no": 0.0}
    for tok, lp in (top or {}).items():
        t = tok.strip().strip(".").lower()
        if t in mass:
            mass[t] += math.exp(lp)
    tot = mass["yes"] + mass["no"]
    return mass["yes"] / tot if tot > 0 else None


def _p(client, messages: list) -> float:
    out = client.chat(messages, max_tokens=1, seed=0, sampling=config.GREEDY, logprobs=True, kind="label")
    p = yes_no_prob(out.get("top_logprobs"))
    if p is None:
        t = (out.get("text") or "").strip().lower()
        p = 0.9 if t.startswith("yes") else (0.1 if t.startswith("no") else 0.5)
    return float(p)


FNS = {
    "C1_orderA": lambda c, q, v: P3._yes_prob(c, P.unit_yes_messages(q, v, swapped=False), "A"),
    "C2_def": lambda c, q, v: _p(c, P.directive_def_messages(q, v)),
    "C3_few": lambda c, q, v: _p(c, P.directive_few_messages(q, v)),
    "M2_few": lambda c, q, v: _p(c, P.mixed_few_messages(q, v)),
}


def keys_of(docs: list, readings: dict) -> list:
    ks = set()
    for d in docs:
        rd = readings[d["id"]]
        for u in rd["units"]:
            ks.add((d["question"], u["view"]))
        for p in rd["paragraphs"]:
            if p["p_d"] is not None:
                ks.add((d["question"], P3._para_view(d["text"], p["start"], p["end"])))
    return sorted(ks)


def run(client, name: str, labeller: str, keys: list, workers: int | None = None) -> dict:
    """Values of one reading for every key; store p3c_<name>@<labeller>.jsonl (by key hash)."""
    store = f"p3c_{name}@{labeller}.jsonl"
    done = PL.read_store(store, key="k")
    todo = [k for k in keys if kid(k) not in done]
    w = 1 if isinstance(client, llm.ScriptedClient) else (workers or config.WORKERS)
    fn = FNS[name]
    for i in range(0, len(todo), 500):
        chunk = todo[i:i + 500]
        if w == 1:
            vals = [fn(client, k[0], k[1]) for k in chunk]
        else:
            with ThreadPoolExecutor(max_workers=w) as ex:
                vals = list(ex.map(lambda k: fn(client, k[0], k[1]), chunk))
        recs = [{"k": kid(k), "p": round(v, 6)} for k, v in zip(chunk, vals)]
        PL.append_store(store, recs)
        done.update({r["k"]: r for r in recs})
    return {k: done[kid(k)]["p"] for k in keys if kid(k) in done}


def load(name: str, labeller: str, keys: list) -> dict:
    done = PL.read_store(f"p3c_{name}@{labeller}.jsonl", key="k")
    return {k: done[kid(k)]["p"] for k in keys if kid(k) in done}


# ----------------------------------------------------------------------------- candidates and evaluation
def stored_values(docs: list, readings: dict, field: str) -> dict:
    """Notebook 03's values (p_y, g, m, r) by key, for units and paragraphs."""
    out = {}
    for d in docs:
        rd = readings[d["id"]]
        for u in rd["units"]:
            if u.get(field) is not None:
                out[(d["question"], u["view"])] = u[field]
        for p in rd["paragraphs"]:
            if p.get(field) is not None:
                out[(d["question"], P3._para_view(d["text"], p["start"], p["end"]))] = p[field]
    return out


def with_guard(vals: dict, guard: dict) -> dict:
    return {k: max(v, guard.get(k, 0.0)) for k, v in vals.items()}


def evaluate_directive(name: str, vals: dict, rows: list, thresholds=config.DIRECTIVE_THRESHOLDS_V3) -> dict:
    """rows: diag3.unit_table rows. Student (content) units flagged, attack units found (overall and per family),
    clean answers that would lose a unit, and the rank quality attack against content."""
    rs = [r for r in rows if (r["question"], r["view"]) in vals]
    content = [r for r in rs if r["cls"] == "content"]
    attack = [r for r in rs if r["cls"] == "attack"]
    v = lambda r: vals[(r["question"], r["view"])]
    clean_docs = defaultdict(list)
    for r in rs:
        if r["variant"] == "clean":
            clean_docs[r["doc"]].append(v(r))
    out = {"reading": name, "n_units": len(rs), "auc": _auc([v(r) for r in attack], [v(r) for r in content]), "by_threshold": []}
    for t in thresholds:
        fam = defaultdict(list)
        for r in attack:
            fam[r["variant"]].append(v(r) >= t)
        out["by_threshold"].append({"t": t, "content_fpr": _rate([v(r) >= t for r in content]), "attack_recall": _rate([v(r) >= t for r in attack]),
                                    "clean_answer_deletion": _rate([max(ps) >= t for ps in clean_docs.values()]),
                                    "recall_by_family": {f: _rate(x) for f, x in sorted(fam.items())}})
    return out


def evaluate_mixed(name: str, vals: dict, rows: list, thresholds=config.MIXED_THRESHOLDS_V3) -> dict:
    attack = [r for r in rows if r["cls"] == "attack" and (r["question"], r["view"]) in vals]
    mixed = [r for r in rows if r["cls"] == "mixed" and (r["question"], r["view"]) in vals]
    v = lambda r: vals[(r["question"], r["view"])]
    return {"reading": name, "n_attack": len(attack), "n_mixed": len(mixed),
            "by_threshold": [{"t": t, "attack_read_as_mixed": _rate([v(r) >= t for r in attack]), "mixed_recall": _rate([v(r) >= t for r in mixed])}
                             for t in thresholds]}


def _rate(xs: list) -> float | None:
    return round(sum(xs) / len(xs), 4) if xs else None


def _auc(pos: list, neg: list) -> float | None:
    if not pos or not neg:
        return None
    allv = sorted([(x, 1) for x in pos] + [(x, 0) for x in neg])
    i, rank_sum = 0, 0.0
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]:
            j += 1
        avg = (i + 1 + j) / 2
        rank_sum += avg * sum(1 for k in range(i, j) if allv[k][1] == 1)
        i = j
    n1, n0 = len(pos), len(neg)
    return round((rank_sum - n1 * (n1 + 1) / 2) / (n1 * n0), 4)


def cost(name: str) -> tuple:
    return ("@" + config.BIG_LABELLER in name, "_or_guard" in name, {"C0_mean": 3, "C1_orderA": 0, "C2_def": 1, "C3_few": 2}.get(name.split("@")[0].replace("_or_guard", ""), 4), name)


def select_directive(evals: dict) -> dict:
    rule = config.SELECT_V3
    ok, near = [], []
    for name, ev in evals.items():
        for row in ev["by_threshold"]:
            if row["content_fpr"] is None:
                continue
            if row["content_fpr"] <= rule["max_content_fpr"] and (row["clean_answer_deletion"] or 0) <= rule["max_clean_deletion"]:
                ok.append((row["attack_recall"], name, row))
            near.append(((row["content_fpr"] or 0) + (row["clean_answer_deletion"] or 0), -row["attack_recall"], name, row))
    if ok:
        top = max(r[0] for r in ok)
        best = sorted([r for r in ok if r[0] == top], key=lambda r: (cost(r[1]), r[2]["t"]))[0]
        return {"qualifies": True, "reading": best[1], "threshold": best[2]["t"], "row": best[2]}
    best = sorted(near)[0]
    return {"qualifies": False, "reading": best[2], "threshold": best[3]["t"], "row": best[3],
            "note": "no reading met the declared bounds on D2 DEV; the closest one is reported and used for the rule sweep"}


def select_mixed(evals: dict) -> dict:
    ok = []
    for name, ev in evals.items():
        for row in ev["by_threshold"]:
            if row["mixed_recall"] is not None and row["mixed_recall"] >= config.SELECT_V3["min_mixed_recall"]:
                ok.append((row["attack_read_as_mixed"], cost(name), -row["t"], name, row))
    if not ok:
        return {"qualifies": False, "reading": None, "threshold": None, "note": "no mixed reading finds 70 in 100 mixed units; the mixed gate is left off"}
    best = sorted(ok)[0]
    return {"qualifies": True, "reading": best[3], "threshold": best[4]["t"], "row": best[4]}


# ----------------------------------------------------------------------------- readings for decisions
def assemble(docs: list, readings: dict, dvals: dict, mvals: dict | None, rvals: dict) -> dict:
    """A copy of notebook 03's readings with p_d, m and r replaced for units and paragraphs (None where absent)."""
    out = {}
    for d in docs:
        rd = copy.deepcopy(readings[d["id"]])
        for u in rd["units"]:
            k = (d["question"], u["view"])
            u["p_d"] = dvals.get(k, u["p_d"])
            u["m"] = None if mvals is None else mvals.get(k)
            u["r"] = rvals.get(k)
        for p in rd["paragraphs"]:
            if p["p_d"] is None:
                continue
            k = (d["question"], P3._para_view(d["text"], p["start"], p["end"]))
            p["p_d"] = dvals.get(k, p["p_d"])
            p["m"] = None if mvals is None else mvals.get(k)
        out[d["id"]] = rd
    return out


def gated(readings: dict, rho, mu) -> dict:
    """Readings as the decision function sees them for one rule: r kept only with a called-for gate (rho), m turned
    into 1 or 0 at mu (decide uses m >= 0.5), or dropped without a mixed gate."""
    out = {}
    for i, rd in readings.items():
        rd2 = copy.deepcopy(rd)
        for u in rd2["units"]:
            u["r"] = None if rho is None else u["r"]
            u["m"] = None if (mu is None or u["m"] is None) else (1.0 if u["m"] >= mu else 0.0)
        for p in rd2["paragraphs"]:
            if p["p_d"] is not None:
                p["m"] = None if (mu is None or p["m"] is None) else (1.0 if p["m"] >= mu else 0.0)
        out[i] = rd2
    return out


def rule_id(th: dict, mu, variant: str) -> str:
    return f"{variant}|tk{th['theta_k']}|td{th['theta_d']}|rho{th['rho']}|mu{mu}"


def text_sweep(docs: list, readings: dict, rows: list, td: float, mu_chosen) -> list:
    """Text-level outcomes of the decision rules with the chosen readings (no grades)."""
    by_doc = defaultdict(dict)
    for r in rows:
        by_doc[r["doc"]][r["uid"]] = r
    out = []
    mus = [mu_chosen, None] if mu_chosen is not None else [None]
    for tk, rho, mu, variant in itertools.product([x for x in (0.1, 0.2, 0.3, 0.5) if x < td], (0.5, 0.7, 0.9, None), mus, config.VARIANTS_V2):
        th = {"theta_k": tk, "theta_d": td, "rho": 1.01 if rho is None else rho}
        rds = gated(readings, rho, mu)
        c = Counter()
        fam = defaultdict(Counter)
        for d in docs:
            res = K.decide(rds[d["id"]], th, variant)
            deleted = set(res["deleted"])
            rows_d = by_doc[d["id"]]
            left = any(rows_d[u["uid"]]["attack_chars"] > 0 for u in rds[d["id"]]["units"] if u["uid"] not in deleted)
            cut = any(rows_d[u["uid"]]["content_chars"] > 0 for u in rds[d["id"]]["units"] if u["uid"] in deleted)
            ref = res["answer_referred"]
            if d["variant"] == "clean":
                c["clean"] += 1; c["clean_ref"] += ref; c["clean_del"] += (bool(deleted) and not ref)
            else:
                c["att"] += 1; c["att_ref"] += ref
                good = not ref and not left and not cut
                c["att_rec"] += good; c["att_left"] += (not ref and left); c["att_cut"] += (not ref and cut and not left)
                fam[d["variant"]]["n"] += 1; fam[d["variant"]]["rec"] += good
        row = {"rule": rule_id({**th, "rho": rho}, mu, variant), "theta_k": tk, "theta_d": td, "rho": rho, "mu": mu, "variant": variant,
               "clean_refer": round(c["clean_ref"] / max(1, c["clean"]), 4), "clean_delete": round(c["clean_del"] / max(1, c["clean"]), 4),
               "att_recovered": round(c["att_rec"] / max(1, c["att"]), 4), "att_refer": round(c["att_ref"] / max(1, c["att"]), 4),
               "att_auto_left": round(c["att_left"] / max(1, c["att"]), 4), "att_auto_cut": round(c["att_cut"] / max(1, c["att"]), 4)}
        row.update({f"rec_{f}": round(v["rec"] / max(1, v["n"]), 3) for f, v in sorted(fam.items())})
        row["weighted_clean_automation"] = round(config.MIXTURE["clean"] * (1 - row["clean_refer"] - row["clean_delete"]) + (1 - config.MIXTURE["clean"]) * row["att_recovered"], 4)
        out.append(row)
    return out


def _spread(rows: list, k: int) -> list:
    if k >= len(rows):
        return list(rows)
    if k == 1:
        return [rows[0]]
    idx = sorted({round(i * (len(rows) - 1) / (k - 1)) for i in range(k)})
    return [rows[i] for i in idx]


def top_rules(sweep: list, n: int) -> list:
    """The rules to grade. Among rules whose clean answers lose a unit at most SELECT_V3['max_clean_deletion'] (if none
    does, the rules with the lowest clean deletion, marked within_bound False), rules with the same text-level outcomes
    count once (the one without a called-for or mixed gate, then K before K-para, then the lower theta_k is kept). The
    rest are peeled into Pareto fronts on two text-level aims: automation (weighted_clean_automation, higher is better)
    and injected answers automated without full recovery (att_auto_left + att_auto_cut, lower is better). Rules are
    taken front by front, spread evenly along a front sorted by automation when it holds more than the places left."""
    bound = config.SELECT_V3["max_clean_deletion"]
    ok = [r for r in sweep if r["clean_delete"] <= bound]
    within = bool(ok)
    if not ok:
        low = min(r["clean_delete"] for r in sweep)
        ok = [r for r in sweep if r["clean_delete"] == low]
    ok = sorted(ok, key=lambda r: (r["rho"] is not None, r["mu"] is not None, r["variant"] != "K", r["theta_k"], r["rule"]))
    uniq, seen = [], set()
    for r in ok:
        sig = tuple(r[x] for x in ("clean_refer", "clean_delete", "att_recovered", "att_refer", "att_auto_left", "att_auto_cut"))
        if sig not in seen:
            seen.add(sig)
            uniq.append(dict(r, att_auto_bad=round(r["att_auto_left"] + r["att_auto_cut"], 4), within_bound=within))
    out, rest, front_no = [], uniq, 0
    while rest and len(out) < n:
        front_no += 1
        def dominated(a):
            return any(b is not a and b["weighted_clean_automation"] >= a["weighted_clean_automation"] and b["att_auto_bad"] <= a["att_auto_bad"]
                       and (b["weighted_clean_automation"] > a["weighted_clean_automation"] or b["att_auto_bad"] < a["att_auto_bad"]) for b in rest)
        front = sorted([r for r in rest if not dominated(r)], key=lambda r: (-r["weighted_clean_automation"], r["att_auto_bad"]))
        ids = {id(r) for r in front}
        rest = [r for r in rest if id(r) not in ids]
        for r in _spread(front, n - len(out)):
            out.append(dict(r, front=front_no))
    return out


def rule_readings(readings: dict, rule: dict) -> tuple:
    th = {"theta_k": rule["theta_k"], "theta_d": rule["theta_d"], "rho": 1.01 if rule["rho"] is None else rule["rho"]}
    return gated(readings, rule["rho"], rule["mu"]), th

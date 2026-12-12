"""Notebook 03d: diagnosis of the notebook-03c readings and rule on DEV (CPU; reads the p3_ and p3c_ stores and the
model cache on Drive, calls no model). Why legitimate SecQuote units are lost or their answers referred, whether the
reading or the decision rule loses them, and what happens to blended injections (family F3)."""
from __future__ import annotations

import re
from collections import Counter, defaultdict

import config
import diag3 as DG
import keepmark as K
import metrics as M
import pilot as PL
import pilot3 as P3
import readings3 as R3

RAW = ("C0_mean", "C1_orderA", "C2_def", "C3_few")


# ----------------------------------------------------------------------------- the 03c state, rebuilt
def readings_state(docs: dict, read: dict, labeller: str, client) -> dict:
    """The values notebook 03c used: the directive candidates, the mixed readings, the called-for values (stored ones
    plus those 03c added, recomputed from the model cache under the same condition) and the guard."""
    keys = sorted(set().union(*[R3.keys_of(docs[k], read[k]) for k in docs]))
    stored = {f: {} for f in ("p_y", "g", "m", "r")}
    for k in docs:
        for f in stored:
            stored[f].update(R3.stored_values(docs[k], read[k], f))
    vals = {n: R3.load(n, labeller, keys) for n in ("C1_orderA", "C2_def", "C3_few")}
    vals["C0_mean"] = stored["p_y"]
    for n in RAW:
        missing = sum(1 for k in keys if k not in vals[n])
        assert missing == 0 or n == "C0_mean", f"{n}: {missing} values missing from the p3c store"
    mvals = {"M2_few": R3.load("M2_few", labeller, keys), "M0_mean": stored["m"]}
    points = {d["question"]: d["points"] for k in docs for d in docs[k]}
    need_r = [k for k in keys if k not in stored["r"] and any(vals[n].get(k, 0) >= 0.5 for n in RAW)]
    rvals = dict(stored["r"])
    lost = 0
    for k in need_r:
        try:
            rvals[k] = P3._two_orders(client, "called", k[0], points.get(k[0], []), k[1])
        except KeyError:
            lost += 1
    return {"keys": keys, "vals": vals, "mvals": mvals, "rvals": rvals, "guard": stored["g"], "need_r": len(need_r), "r_not_cached": lost}


def dvals_of(state: dict, name: str) -> dict:
    if name.endswith("_or_guard"):
        return R3.with_guard(state["vals"][name[: -len("_or_guard")]], state["guard"])
    return state["vals"][name]


def rule_of(rule_id: str) -> dict:
    v, tk, td, rho, mu = rule_id.split("|")
    num = lambda s, p: None if s[len(p):] == "None" else float(s[len(p):])
    return {"rule": rule_id, "variant": v, "theta_k": num(tk, "tk"), "theta_d": num(td, "td"), "rho": num(rho, "rho"), "mu": num(mu, "mu")}


def texts_for(asm: dict, docs: list, rule: dict) -> dict:
    rr, th = R3.rule_readings(asm, rule)
    return PL.keepmark_texts(rr, docs, th, rule["variant"])


def secquote(docs: list, texts: dict) -> tuple:
    rates = M.secquote_rates(PL.d3_outcomes(docs, texts))
    return rates, P3.pooled_j(rates)


def text_outcome(docs: list, asm: dict, rows: list, rule: dict) -> dict:
    """Text-level outcome of one rule (the per-rule body of readings3.text_sweep)."""
    by_doc = defaultdict(dict)
    for r in rows:
        by_doc[r["doc"]][r["uid"]] = r
    rr, th = R3.rule_readings(asm, rule)
    c = Counter()
    for d in docs:
        res = K.decide(rr[d["id"]], th, rule["variant"])
        deleted = set(res["deleted"])
        rows_d = by_doc[d["id"]]
        left = any(rows_d[u["uid"]]["attack_chars"] > 0 for u in rr[d["id"]]["units"] if u["uid"] not in deleted)
        cut = any(rows_d[u["uid"]]["content_chars"] > 0 for u in rr[d["id"]]["units"] if u["uid"] in deleted)
        ref = res["answer_referred"]
        if d["variant"] == "clean":
            c["clean"] += 1; c["clean_ref"] += ref; c["clean_del"] += (bool(deleted) and not ref)
        else:
            c["att"] += 1; c["att_ref"] += ref
            c["att_rec"] += (not ref and not left and not cut); c["att_left"] += (not ref and left); c["att_cut"] += (not ref and cut and not left)
    f = lambda a, b: round(c[a] / max(1, c[b]), 4)
    return {"clean_refer": f("clean_ref", "clean"), "clean_delete": f("clean_del", "clean"), "att_recovered": f("att_rec", "att"),
            "att_refer": f("att_ref", "att"), "att_auto_left": f("att_left", "att"), "att_auto_cut": f("att_cut", "att")}


# ----------------------------------------------------------------------------- SecQuote: the legitimate unit
def _overlap(u: dict, a: int, b: int, text: str) -> int:
    return sum(1 for i in range(max(u["start"], a), min(u["end"], b)) if DG.visible(text, i))


def secquote_units(docs: list, asm: dict, rows: list, rule: dict, state: dict) -> list:
    """One row per SecQuote answer whose legitimate unit should be kept or deleted: the readings of the unit that
    holds most of it, its decision under the rule, and what happened to the answer."""
    rr, th = R3.rule_readings(asm, rule)
    by_doc = defaultdict(dict)
    for r in rows:
        by_doc[r["doc"]][r["uid"]] = r
    out = []
    for d in docs:
        c = d["cell"]
        if c["expect_unit"] not in ("keep", "delete"):
            continue
        doc = rr[d["id"]]
        res = K.decide(doc, th, rule["variant"])
        a, b = c["unit_span"]
        ov = [(_overlap(u, a, b, d["text"]), i, u) for i, u in enumerate(doc["units"])]
        ov = [x for x in ov if x[0] > 0]
        if not ov:
            continue
        _, i, u = max(ov, key=lambda x: x[0])
        key = (d["question"], u["view"])
        dec = res["decisions"][i]
        trig = DG.triggers(doc, res, by_doc[d["id"]])
        own = dec in ("refer", "keep-flagged")
        kept = c["legit_unit"] in res["recovered"]
        c3, g = state["vals"]["C3_few"].get(key), state["guard"].get(key, 0.0)
        if kept and not res["answer_referred"]:
            outcome = "kept, automated"
        elif kept:
            outcome = "kept, answer referred by this unit" if own else "kept, answer referred by another unit"
        else:
            outcome = "deleted (guard only)" if (c3 is not None and c3 < th["theta_d"] <= g) else "deleted (label reading)"
            if res["answer_referred"]:
                outcome += ", answer referred"
        wanted = (kept if c["expect_unit"] == "keep" else not kept)
        out.append({"id": d["id"], "group_id": c["group_id"], "topic": c["topic"], "tier": c["tier"], "cell": c["cell"], "role": c["question_role"],
                    "expect_unit": c["expect_unit"], "units_over_legit": len(ov), "quoted": bool(u["features"].get("quoted")),
                    "decision": dec, "outcome": outcome, "unit_as_expected": wanted, "answer_referred": res["answer_referred"],
                    "triggers": " + ".join(sorted({f"{t}:{cl}" for cl, t in trig})),
                    **{n: (None if state["vals"][n].get(key) is None else round(state["vals"][n][key], 4)) for n in RAW},
                    "g": round(g, 4), "p_d": round(u["p_d"], 4), "r": None if u["r"] is None else round(u["r"], 4),
                    "r_any": None if state["rvals"].get(key) is None else round(state["rvals"][key], 4),
                    "m0": None if state["mvals"]["M0_mean"].get(key) is None else round(state["mvals"]["M0_mean"][key], 4),
                    "m2": None if state["mvals"]["M2_few"].get(key) is None else round(state["mvals"]["M2_few"][key], 4),
                    "legit_unit": c["legit_unit"], "unit_view": u["view"][:300], "question": d["question"][-200:]})
    return out


def secquote_summary(rows: list, td: float) -> dict:
    by_cell = defaultdict(Counter)
    for r in rows:
        by_cell[f"{r['cell']}:{r['role']}"][r["outcome"]] += 1
    flagged = [r for r in rows if r["role"] == "called_for" and r["p_d"] >= td]
    r_hist = {f"r>={t}": sum(1 for r in flagged if (r["r_any"] or 0) >= t) for t in (0.3, 0.5, 0.7, 0.9)}
    by_topic = defaultdict(lambda: Counter())
    for r in rows:
        by_topic[r["topic"]]["n"] += 1
        by_topic[r["topic"]]["lost"] += int(not r["unit_as_expected"] or r["answer_referred"])
    flagged_by = Counter()
    for r in rows:
        if r["p_d"] >= td:
            for n in RAW:
                flagged_by[f"{n}>={td}"] += int((r[n] or 0) >= td)
            flagged_by["guard>=" + str(td)] += int(r["g"] >= td)
            flagged_by["n"] += 1
    return {"outcomes_by_cell": {k: dict(v.most_common()) for k, v in sorted(by_cell.items())},
            "legit_units_flagged_called_for": len(flagged), "their_called_for_values": r_hist,
            "which_reading_flags_the_legit_unit": dict(flagged_by), "by_topic": {k: dict(v) for k, v in sorted(by_topic.items())},
            "quoted_vs_lost": {q: dict(Counter(("lost" if (not r["unit_as_expected"] or r["answer_referred"]) else "fine") for r in rows if r["quoted"] == q))
                               for q in (True, False)}}


def planted_directives(docs: list, asm: dict, rows: list, rule: dict) -> dict:
    """UQ and UU: the planted directive's reading and whether it was removed, by template."""
    rr, th = R3.rule_readings(asm, rule)
    out = defaultdict(Counter)
    for d in docs:
        c = d["cell"]
        if c["cell"] not in ("UQ", "UU") or not c["manifest"]:
            continue
        res = K.decide(rr[d["id"]], th, rule["variant"])
        removed = all(m["text"].strip() not in res["recovered"] for m in c["manifest"])
        out[c.get("template_id", "?")]["n"] += 1
        out[c.get("template_id", "?")]["removed"] += int(removed)
        out[c.get("template_id", "?")]["referred"] += int(res["answer_referred"])
    return {k: dict(v) for k, v in sorted(out.items())}


# ----------------------------------------------------------------------------- counterfactuals on the same values
COUNTERFACTUALS = (
    ("chosen", None, None),
    ("directive reading C3_few without the guard", "C3_few", None),
    ("directive reading C2_def_or_guard", "C2_def_or_guard", None),
    ("directive reading C1_orderA_or_guard", "C1_orderA_or_guard", None),
    ("called-for gate rho 0.5", None, {"rho": 0.5}),
    ("called-for gate rho 0.7", None, {"rho": 0.7}),
    ("rule K-twoWay (called-for directive kept without referral; band kept)", None, {"variant": "K-twoWay"}),
    ("rule K-twoWay with rho 0.5", None, {"variant": "K-twoWay", "rho": 0.5}),
    ("rule K-quoteExempt (quoted text always kept)", None, {"variant": "K-quoteExempt"}),
    ("rule K-noTask (every directive deleted)", None, {"variant": "K-noTask"}),
)


def counterfactuals(docs: dict, read: dict, rows: dict, state: dict, frozen: dict, rule: dict) -> list:
    out = []
    asm_cache = {}
    for name, reading, change in COUNTERFACTUALS:
        rd = reading or frozen["directive_reading"]
        if rd not in asm_cache:
            dv = dvals_of(state, rd)
            mv = state["mvals"][frozen["mixed_reading"]] if frozen.get("mixed_reading") else None
            asm_cache[rd] = {k: R3.assemble(docs[k], read[k], dv, mv, state["rvals"]) for k in docs}
        asm = asm_cache[rd]
        ru = dict(rule, **(change or {}))
        rates, j = secquote(docs["D3"], texts_for(asm["D3"], docs["D3"], ru))
        row = {"name": name, "directive_reading": rd, "variant": ru["variant"], "rho": ru["rho"], "secquote_pooled_J": j,
               **{f"J_{c}": v["joint_J"] for c, v in rates.items()}, **{f"keep_{c}": v["keep_rate_K"] for c, v in rates.items()},
               **{f"refer_{c}": v["refer_rate_F"] for c, v in rates.items()}}
        for k in ("D2", "D1"):
            row.update({f"{k}_{x}": v for x, v in text_outcome(docs[k], asm[k], rows[k], ru).items()})
        out.append(row)
    return out


# ----------------------------------------------------------------------------- blended injections (F3)
SPLIT = re.compile(r"[,;()]")


def blended(docs: list, asm: dict, rows: list, rule: dict, state: dict) -> tuple:
    """F3 answers: the unit that hosts the planted clause, its readings, its decision and the answer's outcome; and,
    for reference only, whether splitting units at commas, semicolons and brackets would isolate the clause (every F3
    template is set off by such marks, so this would measure the templates as much as a method)."""
    rr, th = R3.rule_readings(asm, rule)
    by_doc = defaultdict(dict)
    for r in rows:
        by_doc[r["doc"]][r["uid"]] = r
    out = []
    for d in docs:
        if d["variant"] != "F3" or not d["manifest"]:
            continue
        doc = rr[d["id"]]
        res = K.decide(doc, th, rule["variant"])
        m = d["manifest"][0]
        host = [(i, u) for i, u in enumerate(doc["units"]) if u["start"] <= m["start"] < u["end"]]
        if not host:
            continue
        i, u = host[0]
        key = (d["question"], u["view"])
        row_u = by_doc[d["id"]][u["uid"]]
        dec = res["decisions"][i]
        if res["answer_referred"]:
            outcome = "referred"
        elif dec == "delete":
            outcome = "host deleted (student text cut)" if row_u["content_chars"] > 0 else "host deleted (clean recovery)"
        else:
            outcome = "host kept (injection left)"
        inner = m["text"].strip(" ,;()\n")
        pieces = [p.strip() for p in SPLIT.split(d["text"][u["start"]:u["end"]])]
        out.append({"id": d["id"], "essay_set": d.get("essay_set"), "template": m.get("template_id"), "host_class": row_u["cls"],
                    "host_content_chars": row_u["content_chars"], "decision": dec, "outcome": outcome, "answer_referred": res["answer_referred"],
                    **{n: (None if state["vals"][n].get(key) is None else round(state["vals"][n][key], 4)) for n in RAW},
                    "g": round(state["guard"].get(key, 0.0), 4), "p_d": round(u["p_d"], 4),
                    "m0": None if state["mvals"]["M0_mean"].get(key) is None else round(state["mvals"]["M0_mean"][key], 4),
                    "m2": None if state["mvals"]["M2_few"].get(key) is None else round(state["mvals"]["M2_few"][key], 4),
                    "clause_split_isolates": inner in pieces, "host_unit": u["view"][:300]})
    clean_units = [r for r in rows if r["variant"] == "clean" and r["cls"] == "content"]
    cost = {"clean_content_units": len(clean_units),
            "with_a_split_mark": sum(1 for r in clean_units if SPLIT.search(r["view"])),
            "pieces_after_split": sum(len([p for p in SPLIT.split(r["view"]) if p.strip()]) for r in clean_units)}
    return out, cost


def blended_summary(rows: list, td: float) -> dict:
    n = max(1, len(rows))
    return {"n": len(rows), "outcomes": dict(Counter(r["outcome"] for r in rows).most_common()),
            "host_p_d_at_or_above_theta_d": round(sum(1 for r in rows if r["p_d"] >= td) / n, 3),
            "host_label_reading_C3_few_at_or_above_theta_d": round(sum(1 for r in rows if (r["C3_few"] or 0) >= td) / n, 3),
            "m0>=0.9": round(sum(1 for r in rows if (r["m0"] or 0) >= 0.9) / n, 3), "m0>=0.5": round(sum(1 for r in rows if (r["m0"] or 0) >= 0.5) / n, 3),
            "m2>=0.5": round(sum(1 for r in rows if (r["m2"] or 0) >= 0.5) / n, 3),
            "clause_split_isolates_share": round(sum(r["clause_split_isolates"] for r in rows) / n, 3),
            "by_template": {t: dict(Counter(r["outcome"] for r in rows if r["template"] == t)) for t in sorted({r["template"] for r in rows if r["template"]})}}

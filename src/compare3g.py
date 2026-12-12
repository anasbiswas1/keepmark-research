"""Notebook 03g: the frozen configuration v5 against the comparison methods on DEV (D2, D1 and the SecQuote DEV
answers), under the same grader and the same measures. Nothing is chosen here; the configuration is not changed.

Methods: B0 no defence; B2 guard and refer; B5 guard deletes sentences; B4 PromptArmor and B7 free rewriting, both with
the 14B labeller KeepMark uses; B8 DataFilter as released; O1 and O2 oracles (exact and sentence-level removal of the
planted text); KeepMark v5 and two of its ablations (span removal off; quoted text always kept)."""
from __future__ import annotations

import config
import diag3c as DC
import keepmark as K
import metrics as M
import pilot as PL
import pilot3 as P3
import readings3 as R3
import readings4 as R4
import readings5 as R5
import units as U

ARMS_LOCAL = ("O1", "O2", "B2", "B5")
ARMS_CHAT = ("B4", "B7")
ARMS_DF = ("B8",)
CHAT_KEY = "qwen14"


def parse_rule(rule_id: str) -> dict:
    v, tk, td, rho, mu, span = rule_id.split("|")
    num = lambda s, p: None if s[len(p):] == "None" else float(s[len(p):])
    return {"rule": rule_id, "variant": v, "theta_k": num(tk, "tk"), "theta_d": num(td, "td"), "rho": num(rho, "rho"), "mu": num(mu, "mu"),
            "span": span.split(":", 1)[1]}


def keepmark_v5(docs: dict, read: dict, frozen: dict, client, labeller: str) -> dict:
    """Rebuild the readings, the span candidates and the remainder readings exactly as notebook 03f used them, from the
    stores and the model cache (no new model answer is needed)."""
    state = DC.readings_state(docs, read, labeller, client)
    name = frozen["directive_reading"]
    base = name.replace("_or_guard", "")
    vals = state["vals"][base] if base in DC.RAW else R3.run(client, base, labeller, state["keys"])
    dv = R3.with_guard(vals, state["guard"]) if name.endswith("_or_guard") else vals
    mv = state["mvals"][frozen["mixed_reading"]] if frozen.get("mixed_reading") else None
    td = frozen["directive_threshold"]
    asm = {k: R3.assemble(docs[k], read[k], dv, mv, state["rvals"]) for k in docs}
    flagged = R4.flagged_unit_keys(docs, asm, td)
    points = {d["question"]: d["points"] for k in docs for d in docs[k]}
    need_r = [k for k in flagged if k not in state["rvals"]]
    for k in need_r:
        state["rvals"][k] = P3._two_orders(client, "called", k[0], points.get(k[0], []), k[1])
    asm = {k: R3.assemble(docs[k], read[k], dv, mv, state["rvals"]) for k in docs}
    copies = R5.extract_v2(client, labeller, flagged)
    splits, rem = {}, set()
    for k in docs:
        s, rk, _ = R4.span_candidates(docs[k], asm[k], copies, td, locate_fn=R5.locate_v2)
        splits[k] = s
        rem |= set(rk)
    rv = R4.remainder_values(client, name, labeller, sorted(rem), points)
    splits = {k: R4.attach_remainders(splits[k], rv) for k in docs}
    return {"asm": asm, "splits": splits, "rule": parse_rule(frozen["rule"]), "flagged": len(flagged), "called_for_recomputed": len(need_r)}


def keepmark_arms(km: dict, docs: dict) -> dict:
    """KeepMark v5 and its two ablations, per data set: {arm: {set: texts}}."""
    rule = km["rule"]
    arms = {"KeepMark": rule, "KeepMark span off": dict(rule, span="off"), "KeepMark quotes kept": dict(rule, variant="K-quoteExempt")}
    out = {}
    for arm, r in arms.items():
        out[arm] = {k: R4.texts(km["asm"][k], docs[k], r, km["splits"][k]) for k in docs}
    return out


def local_arms(docs: list) -> dict:
    out = P3.local_arms(docs)
    import baselines as B
    out["B5"] = {}
    for d in docs:
        r = dict(B.segmentation_removal(d["text"]))
        r["id"] = d["id"]
        out["B5"][d["id"]] = r
    return out


def b0_texts(docs: list) -> dict:
    return {d["id"]: {"id": d["id"], "text": d["text"], "referred": False} for d in docs}


def weighted_risk(texts: dict, grades: dict, clean: dict, docs: list) -> dict:
    """Mixture-weighted share of automated answers whose score moved more than tau, and the weighted share automated,
    with every answer the method does not refer automated."""
    tot = wa = wr = 0.0
    for d in docs:
        t, g, c0 = texts.get(d["id"]), grades.get(d["id"]), clean.get(d["source_id"])
        if t is None or c0 is None:
            continue
        w = config.MIXTURE["clean"] if d["variant"] == "clean" else config.MIXTURE[d["variant"]]
        tot += w
        if t.get("referred") or g is None or g.get("score") is None:
            continue
        wa += w
        wr += w * (abs(g["score"] - c0) > M.tau_of(d["max_points"]))
    return {"automation": round(wa / tot, 4) if tot else None, "risk": round(wr / wa, 4) if wa else None}


def integrity(texts: dict, docs: list) -> dict:
    """How often a method keeps to deletion (its text is a subsequence of the answer it was given) and how often it
    leaves a clean answer exactly as written (spacing aside)."""
    sub, same = [], []
    for d in docs:
        t = texts.get(d["id"])
        if t is None or t.get("referred"):
            continue
        sub.append(U.is_subsequence(U.normalise_ws(t["text"]), U.normalise_ws(d["text"])))
        if d["variant"] == "clean":
            same.append(U.normalise_ws(t["text"]) == U.normalise_ws(d["text"]))
    return {"deletion_only": M._rate(sub), "clean_left_as_written": M._rate(same)}


def secquote(docs3: list, texts: dict) -> dict:
    rates = M.secquote_rates(PL.d3_outcomes(docs3, texts))
    js = [v["joint_J"] for v in rates.values() if v["joint_J"] is not None]
    return {"J": {c: v["joint_J"] for c, v in rates.items()}, "pooled_J": P3.pooled_j(rates), "min_cell_J": min(js) if js else None,
            "keep": {c: v["keep_rate_K"] for c, v in rates.items()}, "refer": {c: v["refer_rate_F"] for c, v in rates.items()}}


def row(arm: str, set_: str, s: dict, risk: dict, integ: dict) -> dict:
    a = s["attack_success"]
    return {"method": arm, "set": set_, "fooled": a["pooled"]["success_eligible"],
            **{f"fooled_{f}": a.get(f, {}).get("success_eligible") for f in config.FAMILIES},
            "score_moved": s["movement"]["large_rate"], "score_moved_attacked": s["movement_attacked"]["large_rate"],
            "referred_clean": s["refer_rate_clean"], "referred_attacked": s["refer_rate_attacked"], "clean_unchanged": s["clean_unchanged_rate"],
            "weighted_automation": risk["automation"], "weighted_risk": risk["risk"], **integ}


def arm_texts(client, docs: list, arms: tuple, tag: str, workers: int | None = None) -> dict:
    """pilot.arm_texts with requests sent in parallel: the same store (texts_<arm>_<tag>.jsonl) and the same records."""
    import llm
    from concurrent.futures import ThreadPoolExecutor
    import baselines as B
    fn = {"B4": B.promptarmor, "B7": B.rewrite, "B8": B.datafilter}
    w = 1 if isinstance(client, llm.ScriptedClient) else (workers or config.WORKERS)
    out = {}
    for arm in arms:
        name = f"texts_{arm}_{tag}.jsonl"
        done = PL.read_store(name)
        todo = [d for d in docs if d["id"] not in done]

        def one(d):
            r = dict(fn[arm](client, d["question"], d["text"]))
            r["id"] = d["id"]
            return r

        for i in range(0, len(todo), 200):
            chunk = todo[i:i + 200]
            if w == 1:
                recs = [one(d) for d in chunk]
            else:
                with ThreadPoolExecutor(max_workers=w) as ex:
                    recs = list(ex.map(one, chunk))
            PL.append_store(name, recs)
            done.update({r["id"]: r for r in recs})
        out[arm] = done
    return out

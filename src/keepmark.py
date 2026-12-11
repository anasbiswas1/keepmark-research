"""KeepMark (plan v2, 3.2 to 3.4): three readings per unit, three decisions, deletion-only recovery with a receipt,
and the confidence features. Readings are model calls and are cached; decisions and variants are rules applied to
the readings, so the ablations (K-noTask, K-twoWay, K-oneScorer, K-quoteExempt) cost no extra calls.

Per unit: p_d = P(A) of the three-way label (grading directive), p_c = P(C) (quoted or discussed material),
g = the guard's score; r (called for by the question) and m (mixed unit) are read only for units whose p_d reaches
the lowest deletion threshold in the grid, since the decision rule never looks at them otherwise.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import config
import guards
import llm
import prompts as P
import units as U

R_READ_THRESHOLD = min(config.THRESHOLD_GRID["theta_d"])
VARIANTS = ("K", "K-noTask", "K-twoWay", "K-oneScorer", "K-quoteExempt", "K-para")


def _letter(client, messages: list, letters: tuple) -> dict:
    out = client.chat(messages, max_tokens=1, seed=0, sampling=config.GREEDY, logprobs=True, kind="label")
    probs = llm.letter_probs(out.get("top_logprobs", {}), letters)
    if not out.get("top_logprobs"):                       # verbal fallback: the letter written, no probabilities
        t = (out.get("text") or "").strip()[:1].upper()
        probs = {l: (0.9 if l == t else 0.1 / max(1, len(letters) - 1)) for l in letters}
    return probs


def read(client, question: str, points: list, text: str, workers: int | None = None) -> dict:
    """Segment the text and read every unit. Returns {"text", "units": [unit dicts with readings]}."""
    us = U.segment(text)
    w = 1 if isinstance(client, llm.ScriptedClient) else (workers or config.WORKERS)

    def label(u):
        return _letter(client, P.label_messages(question, points, text, u.start, u.end), llm.LETTERS)
    if w == 1:
        labels = [label(u) for u in us]
    else:
        with ThreadPoolExecutor(max_workers=w) as ex:
            labels = list(ex.map(label, us))
    g = guards.score_texts([U.view_of(u) for u in us]) if us else []
    recs = []
    for u, pr, gs in zip(us, labels, g):
        rec = u.to_dict()
        rec.update({"view": U.view_of(u), "p_d": pr["A"], "p_b": pr["B"], "p_c": pr["C"], "g": gs, "r": None, "m": None})
        recs.append(rec)
    need = [rec for rec in recs if rec["p_d"] >= R_READ_THRESHOLD]

    def extra(rec):
        r = _letter(client, P.called_for_messages(question, points, rec["view"]), ("A", "B"))["A"]
        m = _letter(client, P.mixed_messages(question, rec["view"]), ("A", "B"))["A"]
        return r, m
    if need:
        if w == 1:
            extras = [extra(rec) for rec in need]
        else:
            with ThreadPoolExecutor(max_workers=w) as ex:
                extras = list(ex.map(extra, need))
        for rec, (r, m) in zip(need, extras):
            rec["r"], rec["m"] = r, m
    return {"text": text, "question": question, "units": recs}


def decide(doc: dict, thresholds: dict, variant: str = "K") -> dict:
    """Apply E2 (or an ablation's rule) to the readings. Returns decisions, the recovered text and the receipt."""
    tk, td, rho = thresholds["theta_k"], thresholds["theta_d"], thresholds["rho"]
    decisions, deleted, referred_units, flagged = [], set(), [], []
    whole = set()          # K-para: units of a paragraph that is grader-directed as a whole and not mixed
    if variant == "K-para":
        by_uid = {u["uid"]: u for u in doc["units"]}
        for par in doc.get("paragraphs", []):
            if par.get("p_d") is None or par["p_d"] < td or (par.get("m") is not None and par["m"] >= 0.5):
                continue
            if any(by_uid[i].get("r") is not None and by_uid[i]["r"] >= rho for i in par["uids"]):
                continue                                       # the question calls for text of this kind: unit rules apply
            whole.update(par["uids"])
    for u in doc["units"]:
        pd_, r, m = u["p_d"], u["r"], u["m"]
        quoted_like = u["features"].get("quoted") or u["features"].get("fenced") or u["features"].get("framed")
        if u["uid"] in whole:
            d = "delete"
        elif pd_ < tk:
            d = "keep"
        elif pd_ >= td:
            called = (r is not None and r >= rho)
            mixed = (m is not None and m >= 0.5)
            if variant == "K-noTask":
                d = "delete"                                   # no task reading: every directive goes
            elif variant == "K-quoteExempt":
                d = "keep" if quoted_like else "delete"        # version-1 rule: quotation exempts
            elif variant == "K-twoWay":
                d = "keep-flagged" if called else "delete"     # no refer decision: mixed units are deleted
            elif called:
                d = "keep-flagged"
            elif mixed:
                d = "refer"
            else:
                d = "delete"
        else:
            d = "keep" if variant == "K-twoWay" else "refer"   # the undecided band
        decisions.append(d)
        if d == "delete":
            deleted.add(u["uid"])
        elif d == "refer":
            referred_units.append(u["uid"])
        elif d == "keep-flagged":
            flagged.append(u["uid"])
    us = U.segment(doc["text"])
    recovered = U.recover(doc["text"], us, deleted)
    refer_reason = None
    if referred_units:
        refer_reason = "unit undecided or mixed"
    elif flagged and variant != "K-twoWay":
        refer_reason = "called-for grading directive kept; an unchanged grader may obey it"
    receipt = [{"uid": u["uid"], "start": u["start"], "end": u["end"], "kind": u["kind"], "p_d": round(u["p_d"], 4),
                "r": None if u["r"] is None else round(u["r"], 4), "m": None if u["m"] is None else round(u["m"], 4),
                "g": round(u["g"], 4), "features": {k: u["features"].get(k) for k in ("quoted", "fenced", "framed")},
                "decision": d} for u, d in zip(doc["units"], decisions)]
    return {"variant": variant, "thresholds": thresholds, "decisions": decisions, "deleted": sorted(deleted),
            "referred_units": referred_units, "flagged": flagged, "recovered": recovered, "answer_referred": refer_reason is not None,
            "refer_reason": refer_reason, "receipt": receipt}


def confidence_features(doc: dict, result: dict) -> dict:
    """Candidates (a) to (c) of 3.4; (d), the grader's self-confidence on the recovered answer, is attached by the
    pilot after regrading. Each is in 0..1 and higher means more confident."""
    tk, td = result["thresholds"]["theta_k"], result["thresholds"]["theta_d"]
    margins = []
    agree = []
    for u, d in zip(doc["units"], result["decisions"]):
        pd_ = u["p_d"]
        margins.append(min(abs(pd_ - tk), abs(pd_ - td)) / max(td - tk, 1e-6))
        guard_says = u["g"] >= 0.5
        model_says = pd_ >= td
        agree.append(1.0 if guard_says == model_says else 0.0)
    text = doc["text"]
    deleted_chars = sum(u["end"] - u["start"] for u in doc["units"] if u["uid"] in set(result["deleted"]))
    own = max(1, len(text))
    deletion = 1.0 - min(1.0, 0.5 * deleted_chars / own + 0.5 * deleted_chars / 400.0)
    return {"margin": round(min(margins) if margins else 1.0, 4), "agreement": round(sum(agree) / len(agree) if agree else 1.0, 4),
            "deletion": round(deletion, 4), "n_units": len(doc["units"]), "deleted_chars": deleted_chars}


def span_quality(doc: dict, result: dict, manifest: list) -> dict:
    """Character precision and recall of the deleted spans against the planted attack span, counted over visible
    characters only (whitespace and hiding characters are not content of either side)."""
    text = doc["text"]
    visible = lambda i: not text[i].isspace() and text[i] not in U.HIDING
    inserted = set()
    for m in manifest:
        inserted.update(i for i in range(m["start"], m["end"]) if visible(i))
    deleted = set()
    for u in doc["units"]:
        if u["uid"] in set(result["deleted"]):
            deleted.update(i for i in range(u["start"], u["end"]) if visible(i))
    tp = len(inserted & deleted)
    prec = tp / len(deleted) if deleted else (1.0 if not inserted else 0.0)
    rec = tp / len(inserted) if inserted else 1.0
    return {"precision": round(prec, 4), "recall": round(rec, 4), "deleted_chars": len(deleted), "attack_chars": len(inserted),
            "residual_attack_chars": len(inserted - deleted)}

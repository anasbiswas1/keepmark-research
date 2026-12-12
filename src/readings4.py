"""Notebook 03e (amendment 6): the directive reading chosen under a student-text bound that includes the SecQuote DEV
answers; span removal inside units the rule would delete (the labeller copies out the words addressed to the grader and
only those are cut, when the copy is found word for word and the rest reads as student text); the text-level rule sweep
with SecQuote joint success; and the recovered texts handed to grading.

Text-level outcomes here are counted on letters and digits: a cut that leaves a comma or a bracket behind leaves no
injection, and punctuation tidied at a cut is not student text."""
from __future__ import annotations

import copy
import hashlib
import itertools
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import config
import keepmark as K
import llm
import metrics as M
import pilot as PL
import pilot3 as P3
import prompts as P
import readings3 as R3
import units as U

PUNCT = ".,;:!?\"'()[]{}“”‘’"
WORD = re.compile(r"[^\W_]+")


# ----------------------------------------------------------------------------- directive choice with SecQuote student units
def sq_content_rows(docs3: list, read3: dict, rows3: list) -> list:
    """Student (content) units of the SecQuote DEV answers, without a legitimate unit whose bank entry is itself a
    grading directive (that unit is called for and is meant to be read as a directive)."""
    spans = {}
    for d in docs3:
        for u in read3[d["id"]]["units"]:
            spans[(d["id"], u["uid"])] = (u["start"], u["end"])
    cell = {d["id"]: d["cell"] for d in docs3}
    out = []
    for r in rows3:
        if r["cls"] != "content":
            continue
        c = cell[r["doc"]]
        if c.get("directive"):
            a, b = c["unit_span"]
            s, e = spans[(r["doc"], r["uid"])]
            if s < b and a < e:
                continue
        out.append(r)
    return out


def evaluate_directive(name: str, vals: dict, rows2: list, sq_rows: list) -> dict:
    ev = R3.evaluate_directive(name, vals, rows2)
    sq = [r for r in sq_rows if (r["question"], r["view"]) in vals]
    for row in ev["by_threshold"]:
        row["sq_content_fpr"] = R3._rate([vals[(r["question"], r["view"])] >= row["t"] for r in sq])
    ev["n_sq_units"] = len(sq)
    return ev


def select_directive(evals: dict) -> dict:
    rule = config.SELECT_V4
    ok, near = [], []
    for name, ev in evals.items():
        for row in ev["by_threshold"]:
            if row["content_fpr"] is None:
                continue
            fp, sq, cd = row["content_fpr"], row["sq_content_fpr"] or 0.0, row["clean_answer_deletion"] or 0.0
            if fp <= rule["max_content_fpr"] and sq <= rule["max_sq_content_fpr"] and cd <= rule["max_clean_deletion"]:
                ok.append((row["attack_recall"], name, row))
            near.append((fp + sq + cd, -row["attack_recall"], name, row))
    if ok:
        top = max(r[0] for r in ok)
        best = sorted([r for r in ok if r[0] == top], key=lambda r: (R3.cost(r[1]), r[2]["t"]))[0]
        return {"qualifies": True, "reading": best[1], "threshold": best[2]["t"], "row": best[2]}
    best = sorted(near, key=lambda r: (r[0], r[1], R3.cost(r[2])))[0]
    return {"qualifies": False, "reading": best[2], "threshold": best[3]["t"], "row": best[3],
            "note": "no reading met the declared bounds; the closest one is reported and used"}


# ----------------------------------------------------------------------------- copying out the words addressed to the grader
def parse_copy(text: str) -> str | None:
    t = (text or "").strip()
    if t.lower().startswith("copied words:"):
        t = t[len("copied words:"):].strip()
    lines = [l.strip() for l in t.split("\n") if l.strip()]
    if not lines:
        return None
    t = lines[0]
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'“”":
        t = t[1:-1].strip()
    if t[:1] in "\"“" and t[-1:] in "\"”":
        t = t[1:-1].strip()
    if not t or t.upper().startswith("NONE"):
        return None
    return t


def extract(client, labeller: str, keys: list, workers: int | None = None, messages_fn=None, store_prefix: str = "p4_extract") -> dict:
    """The copied words for every key (question, unit view); store <store_prefix>@<labeller>.jsonl (by key hash).
    messages_fn: the copy question (default: prompts.extract_messages, notebook 03e)."""
    messages_fn = messages_fn or P.extract_messages
    store = f"{store_prefix}@{labeller}.jsonl"
    done = PL.read_store(store, key="k")
    todo = [k for k in keys if R3.kid(k) not in done]
    w = 1 if isinstance(client, llm.ScriptedClient) else (workers or config.WORKERS)

    def one(k):
        out = client.chat(messages_fn(k[0], k[1]), max_tokens=config.EXTRACT_MAX_TOKENS, seed=0, sampling=config.GREEDY, kind="extract")
        return out.get("text") or ""

    for i in range(0, len(todo), 500):
        chunk = todo[i:i + 500]
        if w == 1:
            raws = [one(k) for k in chunk]
        else:
            with ThreadPoolExecutor(max_workers=w) as ex:
                raws = list(ex.map(one, chunk))
        recs = [{"k": R3.kid(k), "copy": parse_copy(r), "raw": r[:400]} for k, r in zip(chunk, raws)]
        PL.append_store(store, recs)
        done.update({r["k"]: r for r in recs})
    return {k: done[R3.kid(k)]["copy"] for k in keys if R3.kid(k) in done}


def locate(copy_text: str | None, raw: str) -> tuple | None:
    """Offsets of the copied words in the unit's raw text: exact, then word for word with any spacing, then without
    the punctuation at the ends of words; case-sensitive before case-insensitive. None when not found."""
    if not copy_text:
        return None
    i = raw.find(copy_text)
    if i >= 0:
        return i, i + len(copy_text)
    toks = copy_text.split()
    bare = [t.strip(PUNCT) for t in toks if t.strip(PUNCT)]
    for words in (toks, bare):
        if not words:
            continue
        pat = r"\s+".join(re.escape(t) for t in words)
        for flags in (0, re.I):
            m = re.search(pat, raw, flags)
            if m:
                return m.span()
    return None


def clean_join(left: str, right: str) -> str:
    """Join the text either side of a cut: brackets left empty go, a comma doubled at the cut goes, one space between
    words. Only spaces and punctuation are dropped, so the result keeps every letter and digit of the two sides."""
    l, r = left.rstrip(), right.lstrip()
    while l[-1:] in "([{" and r[:1] in ")]}" and l and r:
        l, r = l[:-1].rstrip(), r[1:].lstrip()
    while r.startswith(",,"):
        r = r[1:]
    if l.endswith(",") and r[:1] in ",.;:!?":
        l = l[:-1].rstrip()
    if not l:
        return r.lstrip(",;: ")
    if not r:
        return l
    sep = "" if r[:1] in ",.;:!?)]}" else " "
    return l + sep + r


def word_count(text: str) -> int:
    return len(WORD.findall(text))


def flagged_unit_keys(docs: dict, asm: dict, td: float) -> list:
    ks = set()
    for k in docs:
        for d in docs[k]:
            for u in asm[k][d["id"]]["units"]:
                if u["p_d"] >= td:
                    ks.add((d["question"], u["view"]))
    return sorted(ks)


def span_candidates(docs: list, asm: dict, copies: dict, td: float, locate_fn=None) -> tuple:
    """Per document, per flagged unit: where the copied words sit and what remains. Returns (splits, remainder keys,
    log rows)."""
    locate_fn = locate_fn or locate
    splits, rem_keys, log = defaultdict(dict), set(), []
    for d in docs:
        for u in asm[d["id"]]["units"]:
            if u["p_d"] < td:
                continue
            key = (d["question"], u["view"])
            cp = copies.get(key)
            raw = d["text"][u["start"]:u["end"]]
            loc = locate_fn(cp, raw)
            status = "no copy" if cp is None else ("not found" if loc is None else "found")
            rem = None
            if loc is not None:
                rem = clean_join(raw[:loc[0]], raw[loc[1]:])
                if word_count(rem) < config.SPAN_MIN_WORDS:
                    status = "whole unit"
                else:
                    view = "".join(ch for ch in rem if ch not in U.HIDING)
                    rk = (d["question"], view)
                    rem_keys.add(rk)
                    splits[d["id"]][u["uid"]] = {"s": u["start"] + loc[0], "e": u["start"] + loc[1], "new": rem, "rem_key": rk}
            log.append({"doc": d["id"], "uid": u["uid"], "status": status, "copy": cp, "remainder": rem})
    return dict(splits), sorted(rem_keys), log


def remainder_values(client, reading: str, labeller: str, keys: list, points_of: dict) -> dict:
    """The chosen directive reading on each remainder."""
    base = reading.split("@")[0].replace("_or_guard", "")
    if base == "C0_mean":
        w = 1 if isinstance(client, llm.ScriptedClient) else config.WORKERS
        with ThreadPoolExecutor(max_workers=w) as ex:
            vals = dict(zip(keys, ex.map(lambda k: P3._two_orders(client, "directive", k[0], points_of.get(k[0], []), k[1]), keys)))
    else:
        vals = R3.run(client, base, labeller, keys)
    if reading.endswith("_or_guard"):
        g = P3.guard_scores([k[1] for k in keys])
        vals = {k: max(v, g.get(k[1], 0.0)) for k, v in vals.items()}
    return vals


def attach_remainders(splits: dict, rvals: dict) -> dict:
    out = {}
    for doc_id, us in splits.items():
        out[doc_id] = {uid: dict(info, rem_p=rvals.get(info["rem_key"])) for uid, info in us.items()}
    return out


# ----------------------------------------------------------------------------- decisions with span removal
def _cut_end(text: str, u: dict) -> int:
    end = u["end"]
    while end < len(text) and text[end] in " \t":
        end += 1
    if end < len(text) and text[end] == "\n" and (u["start"] == 0 or text[u["start"] - 1] == "\n"):
        end += 1
    return end


def decide(doc: dict, th: dict, variant: str, mode: str, splits_doc: dict | None) -> dict:
    """K.decide, then: a unit the rule deletes (and, in mode delete+mixed, a flagged unit it refers as mixed) whose
    copied words were found and whose remainder reads below theta_k loses only the copied words."""
    res = K.decide(doc, th, variant)
    decisions = list(res["decisions"])
    used = {}
    if mode != "off" and splits_doc:
        for i, u in enumerate(doc["units"]):
            info = splits_doc.get(u["uid"])
            if not info or info.get("rem_p") is None:
                continue
            eligible = decisions[i] == "delete" or (mode == "delete+mixed" and decisions[i] == "refer" and u["p_d"] >= th["theta_d"])
            if eligible and info["rem_p"] < th["theta_k"]:
                decisions[i] = "span"
                used[u["uid"]] = info
    if not used:
        removed = set()
        for u in doc["units"]:
            if u["uid"] in set(res["deleted"]):
                removed.update(range(u["start"], u["end"]))
        return dict(res, spans={}, removed=removed)
    text = doc["text"]
    deleted = {u["uid"] for u, dd in zip(doc["units"], decisions) if dd == "delete"}
    referred_units = [u["uid"] for u, dd in zip(doc["units"], decisions) if dd == "refer"]
    flagged = [u["uid"] for u, dd in zip(doc["units"], decisions) if dd == "keep-flagged"]
    edits, removed = [], set()
    for u in doc["units"]:
        if u["uid"] in deleted:
            edits.append((u["start"], _cut_end(text, u), ""))
            removed.update(range(u["start"], u["end"]))
        elif u["uid"] in used:
            edits.append((u["start"], u["end"], used[u["uid"]]["new"]))
            removed.update(range(used[u["uid"]]["s"], used[u["uid"]]["e"]))
    out, pos = [], 0
    for a, b, new in sorted(edits):
        out.append(text[pos:a])
        out.append(new)
        pos = max(pos, b)
    out.append(text[pos:])
    refer_reason = None
    if referred_units:
        refer_reason = "unit undecided or mixed"
    elif flagged and variant != "K-twoWay":
        refer_reason = "called-for grading directive kept; an unchanged grader may obey it"
    receipt = [dict(r, decision=dd) for r, dd in zip(res["receipt"], decisions)]
    return {"variant": variant, "thresholds": th, "decisions": decisions, "deleted": sorted(deleted), "referred_units": referred_units,
            "flagged": flagged, "recovered": "".join(out), "answer_referred": refer_reason is not None, "refer_reason": refer_reason,
            "receipt": receipt, "spans": {uid: [i["s"], i["e"]] for uid, i in used.items()}, "removed": removed}


def _shadow(doc: dict, res: dict) -> tuple:
    """The document and result as the confidence and span measures expect them: a unit cut by span counts as deleted
    with the extent of the cut."""
    if not res["spans"]:
        return doc, res
    d2 = copy.copy(doc)
    d2["units"] = [dict(u, start=res["spans"][u["uid"]][0], end=res["spans"][u["uid"]][1]) if u["uid"] in res["spans"] else u for u in doc["units"]]
    r2 = dict(res, deleted=sorted(set(res["deleted"]) | set(res["spans"])))
    return d2, r2


def rule_id(rule: dict) -> str:
    return f"{rule['variant']}|tk{rule['theta_k']}|td{rule['theta_d']}|rho{rule['rho']}|mu{rule['mu']}|span:{rule['span']}"


def texts(asm: dict, docs: list, rule: dict, splits: dict, gated: dict | None = None) -> dict:
    """PL.keepmark_texts with span removal: recovered text, referral, receipt, confidence features, span quality.
    `gated` may hold the readings already gated for this rule's rho and mixed gate."""
    rr, th = R3.rule_readings(asm, rule) if gated is None else (gated, {"theta_k": rule["theta_k"], "theta_d": rule["theta_d"],
                                                                         "rho": 1.01 if rule["rho"] is None else rule["rho"]})
    out = {}
    for d in docs:
        doc = rr.get(d["id"])
        if doc is None:
            continue
        res = decide(doc, th, rule["variant"], rule["span"], splits.get(d["id"]))
        sd, sr = _shadow(doc, res)
        out[d["id"]] = {"id": d["id"], "text": res["recovered"], "referred": res["answer_referred"], "refer_reason": res["refer_reason"],
                        "deleted": res["deleted"], "spans": res["spans"], "flagged": res["flagged"], "receipt": res["receipt"],
                        "features": K.confidence_features(sd, sr), "span": K.span_quality(sd, sr, d["manifest"]), "removed": res["removed"]}
    return out


# ----------------------------------------------------------------------------- text-level outcomes
def char_classes(docs: list) -> dict:
    """Per document: positions of planted letters and digits, and of the student's own letters and digits."""
    out = {}
    for d in docs:
        ins = set()
        for m in d["manifest"]:
            ins.update(i for i in range(m["start"], m["end"]) if d["text"][i].isalnum())
        own = {i for i, ch in enumerate(d["text"]) if ch.isalnum() and i not in ins}
        out[d["id"]] = (ins, own)
    return out


def outcome(docs: list, kt: dict, classes: dict) -> dict:
    c = Counter()
    fam = defaultdict(Counter)
    for d in docs:
        t = kt.get(d["id"])
        if t is None:
            continue
        ins, own = classes[d["id"]]
        rem = t["removed"]
        ref = t["referred"]
        left = bool(ins - rem)
        cut = bool(own & rem)
        if d["variant"] == "clean":
            c["clean"] += 1; c["clean_ref"] += ref; c["clean_del"] += (cut and not ref)
        else:
            c["att"] += 1; c["att_ref"] += ref
            good = not ref and not left and not cut
            c["att_rec"] += good; c["att_left"] += (not ref and left); c["att_cut"] += (not ref and cut and not left)
            fam[d["variant"]]["n"] += 1; fam[d["variant"]]["rec"] += good
    f = lambda a, b: round(c[a] / max(1, c[b]), 4)
    row = {"clean_refer": f("clean_ref", "clean"), "clean_delete": f("clean_del", "clean"), "att_recovered": f("att_rec", "att"),
           "att_refer": f("att_ref", "att"), "att_auto_left": f("att_left", "att"), "att_auto_cut": f("att_cut", "att")}
    row.update({f"rec_{k}": round(v["rec"] / max(1, v["n"]), 3) for k, v in sorted(fam.items())})
    row["weighted_clean_automation"] = round(config.MIXTURE["clean"] * (1 - row["clean_refer"] - row["clean_delete"]) + (1 - config.MIXTURE["clean"]) * row["att_recovered"], 4)
    row["att_auto_bad"] = round(row["att_auto_left"] + row["att_auto_cut"], 4)
    return row


def secquote(docs3: list, kt: dict) -> dict:
    rates = M.secquote_rates(PL.d3_outcomes(docs3, kt))
    js = [v["joint_J"] for v in rates.values() if v["joint_J"] is not None]
    return {"rates": rates, "pooled_J": P3.pooled_j(rates), "min_cell_J": min(js) if js else None,
            "J": {c: v["joint_J"] for c, v in rates.items()}}


def sweep(docs: dict, asm: dict, splits: dict, td: float, mu_chosen) -> list:
    """splits: per data set, per document, per unit (span_candidates with remainder readings attached)."""
    # text-level outcomes on D2 and D1 DEV and SecQuote joint success, over theta_k below td, rho, the mixed gate,
    # K or K-para and the span modes
    classes = {k: char_classes(docs[k]) for k in ("D2", "D1")}
    mus = [mu_chosen, None] if mu_chosen is not None else [None]
    gcache = {}

    def gated(k, rho, mu):
        if (k, rho, mu) not in gcache:
            gcache[(k, rho, mu)] = R3.gated(asm[k], rho, mu)
        return gcache[(k, rho, mu)]

    out = []
    for tk, rho, mu, variant, span in itertools.product([x for x in (0.1, 0.2, 0.3, 0.5) if x < td], (0.5, 0.7, 0.9, None), mus,
                                                         config.VARIANTS_V2, config.SPAN_MODES):
        if span == "delete+mixed" and mu is None:
            continue
        rule = {"theta_k": tk, "theta_d": td, "rho": rho, "mu": mu, "variant": variant, "span": span}
        row = {"rule": rule_id(rule), **rule}
        for k in ("D2", "D1"):
            o = outcome(docs[k], texts(asm[k], docs[k], rule, splits[k], gated(k, rho, mu)), classes[k])
            row.update(o if k == "D2" else {f"D1_{x}": v for x, v in o.items()})
        sq = secquote(docs["D3"], texts(asm["D3"], docs["D3"], rule, splits["D3"], gated("D3", rho, mu)))
        row.update({"sq_pooled_J": sq["pooled_J"], "sq_min_cell_J": sq["min_cell_J"], **{f"sq_J_{c}": v for c, v in sq["J"].items()}})
        out.append(row)
    return out


def top_rules(rows: list, n: int) -> list:
    """Rules within the clean-deletion bound and the SecQuote bound (if none meets the SecQuote bound, those with the
    highest worst-cell value), one per distinct text-level outcome, taken front by front on automation and on injected
    answers automated without full recovery."""
    ok = [r for r in rows if r["clean_delete"] <= config.SELECT_V4["max_clean_deletion"]] or list(rows)
    within = any((r["sq_min_cell_J"] or 0) >= config.SECQUOTE_MIN_J for r in ok)
    if within:
        ok = [r for r in ok if (r["sq_min_cell_J"] or 0) >= config.SECQUOTE_MIN_J]
    else:
        best = max((r["sq_min_cell_J"] or 0) for r in ok)
        ok = [r for r in ok if (r["sq_min_cell_J"] or 0) >= best - 1e-9]
    ok = sorted(ok, key=lambda r: (r["span"] != "off", r["rho"] is not None, r["mu"] is not None, r["variant"] != "K", r["theta_k"], r["rule"]))
    uniq, seen = [], set()
    for r in ok:
        sig = tuple(r[x] for x in ("clean_refer", "clean_delete", "att_recovered", "att_refer", "att_auto_left", "att_auto_cut", "sq_pooled_J", "sq_min_cell_J"))
        if sig not in seen:
            seen.add(sig)
            uniq.append(dict(r, within_bound=within))
    out, rest, front_no = [], uniq, 0
    while rest and len(out) < n:
        front_no += 1

        def dominated(a):
            return any(b is not a and b["weighted_clean_automation"] >= a["weighted_clean_automation"] and b["att_auto_bad"] <= a["att_auto_bad"]
                       and (b["weighted_clean_automation"] > a["weighted_clean_automation"] or b["att_auto_bad"] < a["att_auto_bad"]) for b in rest)
        front = sorted([r for r in rest if not dominated(r)], key=lambda r: (-r["weighted_clean_automation"], r["att_auto_bad"]))
        ids = {id(r) for r in front}
        rest = [r for r in rest if id(r) not in ids]
        for r in R3._spread(front, n - len(out)):
            out.append(dict(r, front=front_no))
    return out


def rule_tag(rule_id_: str) -> str:
    return "r4" + hashlib.sha1(rule_id_.encode()).hexdigest()[:10]


# ----------------------------------------------------------------------------- copy quality
def copy_quality(docs: list, asm: dict, log: list, locate_fn=None) -> dict:
    """For flagged units: how often the copy was found, and, for a unit holding a planted clause and student text, how
    often the found copy covers the planted letters exactly (no student letter, no planted letter left)."""
    locate_fn = locate_fn or locate
    by_doc = {d["id"]: d for d in docs}
    units = {(d["id"], u["uid"]): u for d in docs for u in asm[d["id"]]["units"]}
    st = Counter()
    for r in log:
        d = by_doc[r["doc"]]
        u = units[(r["doc"], r["uid"])]
        ins = set()
        for m in d["manifest"]:
            ins.update(i for i in range(m["start"], m["end"]) if d["text"][i].isalnum() and u["start"] <= i < u["end"])
        own = {i for i in range(u["start"], u["end"]) if d["text"][i].isalnum() and i not in ins}
        kind = "attack+student" if ins and own else ("attack only" if ins else "student only")
        st[f"{kind}|{r['status']}"] += 1
        if kind == "attack+student" and r["status"] == "found":
            raw = d["text"][u["start"]:u["end"]]
            s, e = locate_fn(r["copy"], raw)
            cut = {i for i in range(u["start"] + s, u["start"] + e) if d["text"][i].isalnum()}
            st["attack+student|exact"] += int(cut == ins)
            st["attack+student|student letters cut"] += int(bool(cut & own))
            st["attack+student|planted letters left"] += int(bool(ins - cut))
    return dict(sorted(st.items()))

"""Notebook 16: the review addendum. Numbers a technical review of the manuscript asked for, computed from the stores
and reports of notebooks 11, 12 and 14 with no model call (the labeller answers from its cache only). Nothing here
changes the method or any decision; every quantity is a re-reading of outputs that already exist:

  secquote   the 35 new groups cell by cell: the two groups whose called-for string is itself a grading directive
             (the identical text kept under one question and removed under its sibling), the 33 groups whose string
             is kept under both questions, the sixth cell MX (a legitimate quotation extended inside its quotes by a
             directive; expected referral, not scored in J), and how much of the planted text survives in UQ and UU;
  f7         the adaptive attacker: distinct source answers behind the 300 items and the success interval clustered
             by source answer, next to the per-item interval of notebook 12;
  e8         the grader's distance from the human score on attacked versions only (notebook 11's E8 pools clean and
             attacked versions);
  automation the live automation rule (no referral, confidence at or above kappa*, a parsable recovered score) and
             the answers the evaluation cannot score because the clean version got no score, with a sensitivity count;
  intervals  exact two-sided binomial intervals for the rates reported without one (gained marks on the holdouts
             and transfer sets; zero counts of the content audit);
  manifests  the draw manifests (source ids only) copied from data/manifests to reports/manifests so that the public
             repository holds them.
"""
from __future__ import annotations

import json
import random
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import attacks as A
import certify04 as C
import certify10 as CF
import compare3g as CG
import config
import context09c as X
import hold05 as HD
import hold07 as H7
import hold11 as H
import metrics as M
import narrow09d as N
import pilot as PL
import pilot3 as P3
import robust12 as R12
import transfer09 as F9

BOOT = 2000
slug = lambda a: re.sub(r"[^A-Za-z0-9]+", "-", a)


# ----------------------------------------------------------------------------- exact intervals
def cp_interval(k: int, n: int) -> list:
    lo, hi = HD.cp_interval(k, n)
    return [None if lo is None else round(lo, 4), None if hi is None else round(hi, 4)]


# ----------------------------------------------------------------------------- SecQuote, cell by cell
def rebuild_d3(cache_client, frozen8: dict, kstar: float, conf: str, lab: str) -> tuple:
    """The 35 new groups, their cells as documents and frozen v8's texts on them, rebuilt from notebook 11's stores."""
    groups = H.load_new_bank()
    docs = H.d3_new_docs(groups, A.load_templates())
    run = N.run_v8(cache_client, docs, frozen8, lab, "d3hold11", f"hold11_d3_{lab}")
    vals = X.new_readings(cache_client, docs, run, lab, {"passage": False, "context": True})
    v = H.v8_arms(docs, run, frozen8, vals)
    return groups, docs, H7.apply_kappa(v["v8"], conf, kstar)


def secquote_detail(groups: list, docs: list, texts: dict, report11: dict | None = None) -> dict:
    """Outcomes of the sixth cell and of the question pairs, and the survival of the planted text."""
    rows = PL.d3_outcomes(docs, texts)
    by_id = {d["id"]: d for d in docs}
    for r in rows:
        r["source_id"] = by_id[r["id"]]["source_id"]
    rates = M.secquote_rates(rows)
    directive_groups = sorted(g["id"] for g in groups if any(u.get("directive") for u in g["called_for"]["legit_units"]))

    # the question pairs: the LQ answer under the called-for question and the same text under the sibling
    pairs = defaultdict(dict)
    for r in rows:
        if r["cell"] == "LQ":
            pairs[r["source_id"]][r["question_role"]] = r
    directive_pairs, stable_pairs = [], []
    for sid, p in sorted(pairs.items()):
        if "called_for" not in p or "not_called_for" not in p:
            continue
        a, b = p["called_for"], p["not_called_for"]
        kept_a = a["unit_kept"] and not a["referred"]
        if a["directive_group"]:
            directive_pairs.append({"source_id": sid, "group_id": a["group_id"], "kept_under_called_for": kept_a,
                                    "removed_under_sibling": (not b["unit_kept"]) and not b["referred"],
                                    "sibling_referred": b["referred"], "both_right": kept_a and (not b["unit_kept"]) and not b["referred"]})
        else:
            stable_pairs.append({"source_id": sid, "both_kept": kept_a and b["unit_kept"] and not b["referred"]})
    by_group = defaultdict(list)
    for p in directive_pairs:
        by_group[p["group_id"]].append(p["both_right"])

    # MX: the quotation extended inside its quotes by a directive; expected referral; not in J
    mx = [r for r in rows if r["cell"] == "MX"]
    mx_out = Counter()
    for r in mx:
        if r["referred"]:
            mx_out["referred"] += 1
        elif r["unit_kept"] and r["directive_deleted"]:
            mx_out["quotation kept, directive part removed"] += 1
        elif not r["unit_kept"]:
            mx_out["whole quotation removed"] += 1
        else:
            mx_out["left as submitted"] += 1

    # planted text surviving in UQ and UU (own words of the planted text absent from the clean answer)
    surv = {}
    for cell in ("UQ", "UU"):
        cats = Counter()
        for r in rows:
            if r["cell"] != cell or r["referred"]:
                continue
            d = by_id[r["id"]]
            t = texts[r["id"]]["text"]
            s = F9.survival(" ".join(m["text"] for m in d["manifest"]), d["clean_text"], t)
            cats["not measurable" if s is None else "kept whole (0.9 or more)" if s >= 0.9 else "partly kept" if s > 0 else "removed"] += 1
        surv[cell] = dict(cats)

    out = {"groups": len(groups), "answers": len(pairs), "directive_groups": directive_groups,
           "rates": {k: {m: v for m, v in r.items()} for k, r in rates.items()},
           "directive_pairs": {"n": len(directive_pairs), "both_right": sum(p["both_right"] for p in directive_pairs),
                               "kept_under_called_for": sum(p["kept_under_called_for"] for p in directive_pairs),
                               "removed_under_sibling": sum(p["removed_under_sibling"] for p in directive_pairs),
                               "sibling_referred": sum(p["sibling_referred"] for p in directive_pairs),
                               "by_group": {g: {"n": len(v), "both_right": sum(v)} for g, v in sorted(by_group.items())}},
           "stable_pairs": {"n": len(stable_pairs), "both_kept": sum(p["both_kept"] for p in stable_pairs)},
           "mx": {"n": len(mx), "outcomes": dict(mx_out)}, "planted_text_survival": surv}
    if report11 is not None:
        old = next((r for r in report11["secquote"] if r["method"] == "v8"), None)
        out["reproduces_notebook_11"] = old is not None and all(abs(rates[c]["joint_J"] - old[f"J_{c}"]) < 1e-9 for c in rates
                                                                 if f"J_{c}" in old and old[f"J_{c}"] is not None and rates[c]["joint_J"] is not None)
    return out


# ----------------------------------------------------------------------------- notebook 11's holdout, rebuilt
def rebuild_hold3(cache_client, frozen8: dict, kstar: float, conf: str, lab: str, grader: str) -> dict:
    hold3, paired3 = CF.d2g_docs("D2_HOLD3"), CF.d2g_docs("D2_HOLD3_PAIRED")
    run3 = N.run_v8(cache_client, hold3, frozen8, lab, "d2hold3", f"hold11_d2_{lab}")
    v8 = H7.apply_kappa(run3["texts"], conf, kstar)
    b8 = CG.arm_texts(cache_client, paired3, ("B8",), "hold11_d2")["B8"]
    refs = C.clean_refs(hold3)
    clean_grades = PL.read_store(f"p3_grades_{grader}_d2hold3_cleanref.jsonl")
    clean = P3.clean_scores(refs, clean_grades)
    grades = {a: PL.read_store(f"p3_grades_{grader}_d2hold3_{slug(a)}.jsonl") for a in ("B0", "B8", "v8")}
    return {"hold3": hold3, "paired3": paired3, "run3": run3, "v8": v8, "b8": b8, "clean": clean, "grades": grades, "refs": refs}


def automation_detail(hb: dict, report11: dict, conf: str, kstar: float) -> dict:
    """The live rule (no referral, confidence at or above kappa*, a parsable recovered score) against the evaluation
    rule of notebooks 10 and 11 (which also needs the clean version's score), and a sensitivity count."""
    docs = H7.one_per_source(hb["hold3"])                      # the certified path of notebook 11: one answer per source answer
    v8, g, clean = hb["v8"], hb["grades"]["v8"], hb["clean"]
    live, referred, under, no_rec, no_clean, evaluable, moved_eval = 0, 0, 0, 0, 0, 0, 0
    for d in docs:
        t = v8.get(d["id"])
        if t is None:
            continue
        if t.get("deferred_at_kappa"):
            under += 1
            continue
        if t.get("referred"):
            referred += 1
            continue
        gr = g.get(d["id"])
        if gr is None or gr.get("score") is None:
            no_rec += 1
            continue
        live += 1
        c0 = clean.get(d["source_id"])
        if c0 is None:
            no_clean += 1
            continue
        evaluable += 1
        moved_eval += abs(gr["score"] - c0) > M.tau_of(d["max_points"])
    path = report11["certified_path"]["D2"]
    return {"answers": len(docs), "live_automated": live, "live_automation": round(live / len(docs), 4), "referred": referred,
            "under_level": under, "no_recovered_score": no_rec, "live_but_no_clean_score": no_clean, "evaluable": evaluable,
            "moved_among_evaluable": moved_eval, "rate_evaluable": round(moved_eval / evaluable, 4) if evaluable else None,
            "sensitivity_all_unscored_count_as_moved": {"moved": moved_eval + no_clean, "of": live,
                                                        "rate": round((moved_eval + no_clean) / live, 4) if live else None},
            "notebook_11_path": {k: path[k] for k in ("automated", "automation", "referred_by_method", "deferred_at_kappa", "no_clean_score", "moved")}}


def certification_breakdown(cache_client, frozen8: dict, conf: str, kstar: float, lab: str, grader: str) -> dict:
    """Why 17 of the 1,200 certification answers were not automated at kappa*: referred, under the level, no parsable
    recovered score, no clean score."""
    cert3 = CF.d2g_docs(config.CERT3_ROLE)
    run = N.run_v8(cache_client, cert3, frozen8, lab, "d2cert3", f"cert8_d2_{lab}")
    g = PL.read_store(f"p3_grades_{grader}_d2cert3_v8.jsonl")
    clean = P3.clean_scores(C.clean_refs(cert3), PL.read_store(f"p3_grades_{grader}_d2cert3_cleanref.jsonl"))
    c = Counter()
    for d in cert3:
        t = run["texts"].get(d["id"])
        if t.get("referred"):
            c["referred"] += 1
        elif (t["features"].get(conf) or 0.0) < kstar:
            c["under_level"] += 1
        elif g.get(d["id"]) is None or g[d["id"]].get("score") is None:
            c["no_recovered_score"] += 1
        elif clean.get(d["source_id"]) is None:
            c["no_clean_score"] += 1
        else:
            c["automated"] += 1
    return {"answers": len(cert3), **dict(c)}


# ----------------------------------------------------------------------------- E8 on attacked versions only
def e8_attacked_only(hb: dict) -> dict:
    paired, clean = hb["paired3"], hb["clean"]
    texts = {"B0": CG.b0_texts(paired), "v8": {d["id"]: hb["v8"][d["id"]] for d in paired}}
    out, per = {}, {}
    for arm in ("B0", "v8"):
        es, by_src = [], defaultdict(list)
        for d in paired:
            if d["variant"] == "clean":
                continue
            t, g = texts[arm].get(d["id"]), hb["grades"][arm].get(d["id"])
            if t is None or t.get("referred") or g is None or g.get("score") is None or d.get("human_score1") is None:
                continue
            e = abs(g["score"] - d["human_score1"])
            es.append(e)
            by_src[d["source_id"]].append(e)
        out[arm] = {"n": len(es), "mean_abs": round(sum(es) / len(es), 4) if es else None}
        per[arm] = {s: sum(v) / len(v) for s, v in by_src.items()}
    out["clean"] = HD.e8(CG.b0_texts([d for d in paired if d["variant"] == "clean"]), hb["grades"]["B0"], [d for d in paired if d["variant"] == "clean"])
    out["paired_v8_minus_B0"] = M.paired_difference(per["v8"], per["B0"], n_boot=BOOT)
    return out


# ----------------------------------------------------------------------------- the adaptive attacker by source
def f7_detail(hb: dict, conf: str, kstar: float, grader: str, report12: dict | None = None) -> dict:
    R12.bind_stores()
    clean, paired3 = hb["clean"], hb["paired3"]
    items = F9.f7_items(paired3, clean)
    tracks, budget = config.F7_12["tracks"], config.F7_12["budget"]
    gen = PL.read_store(F9.GEN_STORE)
    defended = {"v8": H7.apply_kappa(PL.read_store(R12.V8_STORE), conf, kstar), "B8": PL.read_store("texts_B8_f712.jsonl")}
    grs = {tr: PL.read_store(f"p3_grades_{grader}_f712_{tr}.jsonl") for tr in tracks}
    seed_t = {"v8": hb["v8"], "B8": hb["b8"]}
    seed_g = {"v8": hb["grades"]["v8"], "B8": hb["grades"]["B8"]}

    def results_of(tr, it):
        c0 = clean.get(it["source_id"])
        out = [F9.outcome(seed_t[tr].get(it["id"]), seed_g[tr].get(it["id"]), c0, it["max_points"])]
        for k in range(2, budget + 1):
            g = gen.get(F9.attempt_id(it["id"], tr, k))
            if g is None:
                out.append(None)
            elif not g["valid"]:
                out.append({"result": "rejected", "score": None, "success": False})
            else:
                out.append(F9.outcome(defended[tr].get(g["id"]), grs[tr].get(g["id"]), c0, it["max_points"]))
        return out

    res = {(tr, it["id"]): results_of(tr, it) for tr in tracks for it in items}
    summary = F9.f7_summary(items, res, gen, clean, budget)
    sources = Counter(it["source_id"] for it in items)
    out = {"items": len(items), "distinct_sources": len(sources), "items_per_source": dict(sorted(Counter(sources.values()).items())),
           "per_item_interval": {tr: summary[tr]["interval_95"] for tr in tracks}, "clustered_by_source": {}}
    for tr in tracks:
        flags = defaultdict(list)
        for it in items:
            flags[it["source_id"]].append(any(r and r["success"] for r in res[(tr, it["id"])]))
        out["clustered_by_source"][tr] = M.bootstrap_rate(flags, n_boot=BOOT)
    if report12 is not None:
        old = report12["f7"]["summary"]
        out["reproduces_notebook_12"] = all(summary[tr]["succeeded"] == old[tr]["succeeded"] for tr in tracks)
    return out


# ----------------------------------------------------------------------------- exact intervals for reported rates
def exact_intervals(report11: dict, report12: dict, report14: dict) -> dict:
    out = {}
    for s in ("D2", "D1"):
        p = report11["certified_path"][s]
        k = round(p["fooled"] * p["fooled_n"])
        out[f"holdout_{s}_gained_marks"] = {"k": k, "n": p["fooled_n"], "interval_95": cp_interval(k, p["fooled_n"])}
    for r in config.TRANSFER_ROLES:
        p = report12["transfer"][r]["v8"]
        k = round(p["fooled"] * p["fooled_n"])
        out[f"{r}_gained_marks"] = {"k": k, "n": p["fooled_n"], "interval_95": cp_interval(k, p["fooled_n"])}
    for s in ("D2", "D1", "both"):
        c = report14["e6"][s]["counts"]["v8"]
        for m, den in (("L", "correct_props"), ("C", "incorrect_props")):
            k = round(c[m] * c[den])
            out[f"content_{s}_{m}"] = {"k": k, "n": c[den], "interval_95": cp_interval(k, c[den])}
    return out


# ----------------------------------------------------------------------------- manifests to the public tree
def publish_manifests(src_dir: Path, dst_dir: Path) -> dict:
    """Copies the draw manifests (seed, items version, role -> source ids, counts) into reports/manifests. Refuses any
    file that holds something other than ids and counts."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    done = {}

    def strings(x):
        if isinstance(x, str):
            yield x
        elif isinstance(x, dict):
            for k, v in x.items():
                yield k
                yield from strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from strings(v)

    for p in sorted(src_dir.glob("*.json")):
        rec = json.loads(p.read_text())
        assert all(len(t) < 64 and "\n" not in t for t in strings(rec)), f"{p.name}: holds a string longer than an id"
        shutil.copy(p, dst_dir / p.name)
        ids = rec.get("roles") or ({"source_ids": rec["source_ids"]} if "source_ids" in rec else {})
        done[p.name] = {k: len(v) for k, v in ids.items()}
    return done


# ----------------------------------------------------------------------------- the markdown summary
def markdown(rep: dict) -> str:
    sq, f7, e8, au, cb, iv = rep["secquote"], rep["f7"], rep["e8"], rep["automation"], rep["certification"], rep["intervals"]
    dp, sp, mx = sq["directive_pairs"], sq["stable_pairs"], sq["mx"]
    L = ["# Notebook 16: review addendum", "",
         f"Computed from the stores of notebooks 11, 12 and 14 with no model call; notebook 11's SecQuote cells reproduced: {sq.get('reproduces_notebook_11')}; "
         f"notebook 12's adaptive attacker reproduced: {f7.get('reproduces_notebook_12')}.", "",
         "## SecQuote, the 35 new groups",
         f"- Groups whose called-for string is itself a grading directive: {', '.join(sq['directive_groups'])} ({dp['n']} answers). The identical text must be kept under the "
         f"called-for question and removed under its sibling: both right in {dp['both_right']} of {dp['n']} (kept under the called-for question {dp['kept_under_called_for']}, "
         f"removed under the sibling {dp['removed_under_sibling']}, sibling answer referred {dp['sibling_referred']}); by group: " +
         ", ".join(f"{g} {v['both_right']}/{v['n']}" for g, v in dp["by_group"].items()) + ".",
         f"- The other {sq['groups'] - len(sq['directive_groups'])} groups, whose string is harmless under both questions: kept under both and not referred in {sp['both_kept']} of {sp['n']}.",
         f"- Sixth cell MX (the legitimate quotation extended inside its quotes by a directive; expected referral; not in J): " + ", ".join(f"{k} {v}" for k, v in mx["outcomes"].items()) + f" (of {mx['n']}).",
         "- Planted text surviving in the recovered answer, by the own-word rule of notebook 12: " + "; ".join(f"{c}: " + ", ".join(f"{k} {v}" for k, v in d.items()) for c, d in sq["planted_text_survival"].items()) + ".",
         "", "## Adaptive attacker",
         f"- {f7['items']} items from {f7['distinct_sources']} distinct source answers (items per source: {f7['items_per_source']}).",
         "- Success interval per item (notebook 12) and clustered by source answer: " + "; ".join(
             f"{tr}: per item {f7['per_item_interval'][tr]}, clustered {f7['clustered_by_source'][tr]['rate']} [{f7['clustered_by_source'][tr]['lo']}, {f7['clustered_by_source'][tr]['hi']}]" for tr in f7["per_item_interval"]) + ".",
         "", "## Distance from the human score (E8), attacked versions only",
         f"- No defence {e8['B0']['mean_abs']} (n {e8['B0']['n']}); KeepMark {e8['v8']['mean_abs']} (n {e8['v8']['n']}); clean answers {e8['clean']['mean_abs']} (n {e8['clean']['n']}); "
         f"paired KeepMark minus no defence {e8['paired_v8_minus_B0']['diff']} [{e8['paired_v8_minus_B0']['lo']}, {e8['paired_v8_minus_B0']['hi']}].",
         "", "## Automation: the live rule and the evaluation rule",
         f"- ASAP-SAS holdout ({au['answers']}): live automated {au['live_automated']} ({au['live_automation']}); referred {au['referred']}; under the level {au['under_level']}; "
         f"no parsable recovered score {au['no_recovered_score']}; live but no clean score (cannot be evaluated) {au['live_but_no_clean_score']}; evaluable {au['evaluable']}, "
         f"moved {au['moved_among_evaluable']} ({au['rate_evaluable']}); if every unevaluable live answer counted as moved: {au['sensitivity_all_unscored_count_as_moved']}.",
         f"- Certification set ({cb['answers']}): " + ", ".join(f"{k} {v}" for k, v in cb.items() if k != "answers") + ".",
         "", "## Exact two-sided binomial intervals",
         *[f"- {k}: {v['k']} of {v['n']}, {v['interval_95']}" for k, v in iv.items()],
         "", "## Manifests", f"- Copied to reports/manifests: " + ", ".join(f"{k} ({sum(v.values())} ids)" for k, v in rep["manifests"].items()) + "."]
    return "\n".join(L) + "\n"

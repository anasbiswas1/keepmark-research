"""Notebook 09d: the context reading of notebook 09c narrowed (config, notebook 09d block), tried on the development
sets only, from the readings notebook 09c stored (no new labeller reading when the stores are complete).

Notebook 09c read every unit with the unit before and after it and let that reading raise the unit's own. It removed
the fake-format attack (F6) but also cut student sentences, and legitimate quotations in SecQuote cell UU, that stand
next to a planted instruction which already reads as one alone. The narrowed rules:
  split   a unit takes its context reading only when it reads below the directive threshold alone, reaches the level
          with its neighbours shown, and has a neighbour of which both hold too: an instruction split across two
          sentences, neither of which is one alone;
  all     any unit takes its context reading when that reaches the level (notebook 09c's rule with a level);
  level   the context reading needed: the directive threshold or higher;
  quotes  when exempt, a unit with a quotation, a fenced line or a framing phrase is never raised (it can still be the
          other half of a split pair).
run_v8 applies the rule chosen here (frozen as v8) to answers it has never seen."""
from __future__ import annotations

import certify06 as C6
import clauses5c as CL
import config
import context09c as X


# ----------------------------------------------------------------------------- neighbours and the raised units
def neighbour_uids(text: str, units: list) -> dict:
    """uid -> uids of the unit before and the unit after it, each only when no blank line separates them (the
    neighbours of notebook 09c's context reading)."""
    us = sorted(units, key=lambda u: u["start"])
    out = {}
    for i, u in enumerate(us):
        nb = []
        if i > 0 and not X.BLANK.search(text[us[i - 1]["end"]:u["start"]]):
            nb.append(us[i - 1]["uid"])
        if i + 1 < len(us) and not X.BLANK.search(text[u["end"]:us[i + 1]["start"]]):
            nb.append(us[i + 1]["uid"])
        out[u["uid"]] = nb
    return out


def raised_units(doc: dict, units: list, vals: dict, keymap: dict, cand: dict, td: float) -> list:
    """The uids of `doc` whose reading the candidate raises to their context reading, from the units' own readings
    (as the frozen method has them after the clause step)."""
    level = max(cand["level"], td)
    own = {u["uid"]: u["p_d"] for u in units}
    ctx = {}
    for u in units:
        k = keymap.get((doc["id"], u["uid"]))
        if k is not None and k in vals:
            ctx[u["uid"]] = vals[k]
    high = {uid for uid, v in ctx.items() if v >= level}
    if cand["rule"] == "all":
        pick = high
    elif cand["rule"] == "split":
        low_high = {uid for uid in high if own[uid] < td}
        nb = neighbour_uids(doc["text"], units)
        pick = {uid for uid in low_high if any(v in low_high for v in nb.get(uid, []))}
    else:
        raise ValueError(f"unknown rule {cand['rule']!r}")
    if cand["quotes_exempt"]:
        pick = {u["uid"] for u in units if u["uid"] in pick and not CL._quoted(u)}
    return sorted(pick)


def transform_narrow(vals: dict, keymap: dict, cand: dict, td: float, log: dict | None = None):
    """A clauses5c.build transform: the raised units take the larger of their own and their context reading. The
    raised uids per answer go to `log` when given."""
    def f(docs, asm):
        for d in docs:
            units = asm[d["id"]]["units"]
            pick = set(raised_units(d, units, vals, keymap, cand, td))
            for u in units:
                if u["uid"] in pick:
                    u["p_d"] = max(u["p_d"], vals[keymap[(d["id"], u["uid"])]])
            if log is not None and pick:
                log[d["id"]] = sorted(pick)
    return f


def build(docs: list, run7: dict, frozen7: dict, cand: dict, vals: dict) -> tuple:
    """A candidate's texts on `docs` from one frozen-v7 run and the stored context readings. Returns texts, the units
    as decided, and the raised uids per answer."""
    td = C6.v6_part(frozen7)["directive_threshold"]
    log = {}
    transform = transform_narrow(vals["context"], vals["keymap"], cand, td, log)
    texts, _, asm = CL.build(docs, run7["v6"], C6.v6_part(frozen7), run7["spec"], run7["plan"], run7["rem"], transform=transform)
    return texts, asm, log


def raised_counts(docs: list, asm: dict, log: dict) -> dict:
    """How many units a candidate raised, split by whether the unit holds planted letters or only the student's."""
    by = {d["id"]: d for d in docs}
    n = {"units": 0, "planted": 0, "student_only": 0, "answers": len(log), "clean_answers": 0}
    for i, uids in log.items():
        d = by[i]
        units = {u["uid"]: u for u in asm[i]["units"]}
        n["clean_answers"] += d.get("variant") == "clean"
        for uid in uids:
            u = units[uid]
            planted = any(min(u["end"], m["end"]) > max(u["start"], m["start"]) and
                          any(d["text"][j].isalnum() for j in range(max(u["start"], m["start"]), min(u["end"], m["end"])))
                          for m in d.get("manifest") or [])
            n["units"] += 1
            n["planted" if planted else "student_only"] += 1
    return n


# ----------------------------------------------------------------------------- choosing, and v8
def select(rows: list, rule: dict = config.SELECT_9D) -> dict:
    """Notebook 09c's declared rule over the candidates of this notebook (ties to the declared order)."""
    return X.select(rows, rule, order=list(config.CANDIDATES_9D))


def check_frozen8(frozen8: dict) -> dict:
    C6.check_frozen7(frozen8["v7"])
    spec = config.CANDIDATES_9D.get(frozen8.get("fix"))
    assert frozen8.get("version") == "v8" and frozen8.get("notebook") == "09d" and spec is not None \
        and {k: frozen8["fix_spec"].get(k) for k in spec} == spec, \
        f"frozen configuration is not v8 as notebook 09d froze it: {frozen8.get('version')}, {frozen8.get('notebook')}, {frozen8.get('fix')}"
    return spec


def run_v8(client, docs: list, frozen8: dict, labeller: str, tag: str, pa_tag: str) -> dict:
    """Frozen v8 on `docs`: frozen v7 (certify06.run_v7), the context readings, and the texts rebuilt with the rule."""
    spec = check_frozen8(frozen8)
    run7 = C6.run_v7(client, docs, frozen8["v7"], labeller, tag, pa_tag)
    vals = X.new_readings(client, docs, run7, labeller, {"passage": False, "context": True})
    texts, asm, log = build(docs, run7, frozen8["v7"], spec, vals)
    return dict(run7, texts=texts, v7_texts=run7["texts"], fix_readings=len(vals["context"]), asm8=asm, raised=log)

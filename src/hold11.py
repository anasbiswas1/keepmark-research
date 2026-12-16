"""Notebook 11 (amendment 10): the holdout evaluation of frozen configuration v8 under the kappa* certified in notebook
10. D2_HOLD3 is read here for the first time; D1 HOLD is the second set (read in notebooks 05 and 07, a re-read); the
SecQuote test uses 35 new groups (schema/secquote_hold11.json, fixed by its hash in config before the run) because the
35 holdout groups of the first bank have been read twice. Nothing is chosen here; the declarations are in config
(notebook 11 block). The measures are notebooks 05 and 07's (hold05, hold07); this module adds v8's arms and
ablations, the new SecQuote groups and their documents."""
from __future__ import annotations

import hashlib
import json

import certify06 as C6
import clauses5c as CL
import config
import d3_generate as D3
import hold07 as H7
import narrow09d as N
import pilot as PL
import secquote as SQ


# ----------------------------------------------------------------------------- the new SecQuote groups
def bank_digest(path) -> str:
    """sha256 of the bank's content (keys sorted, no spacing), so the same groups give the same hash however the file
    was written."""
    obj = json.loads(path.read_text(encoding="utf-8"))
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def load_new_bank() -> list:
    """The 35 new groups, checked against the hash declared in config and against the first bank (no shared id,
    question or legitimate unit)."""
    path = config.SCHEMA / config.SECQUOTE_HOLD11_BANK
    digest = bank_digest(path)
    assert digest == config.SECQUOTE_HOLD11_SHA256, f"{path.name} differs from the declared version (sha256 {digest})"
    new, old = SQ.load_bank(path), SQ.load_bank()
    v = SQ.validate_bank(new)
    assert not v["problems"] and len(new) == config.SECQUOTE_HOLD11_GROUPS, v["problems"][:5]
    old_units = {g["called_for"]["legit_units"][0]["text"] for g in old}
    old_q = {g[s]["question"] for g in old for s in ("called_for", "not_called_for")}
    assert not {g["id"] for g in new} & {g["id"] for g in old}, "a new group reuses an id of the first bank"
    assert not any(g["called_for"]["legit_units"][0]["text"] in old_units for g in new), "a new group reuses a legitimate unit"
    assert not any(g[s]["question"] in old_q for g in new for s in ("called_for", "not_called_for")), "a new group reuses a question"
    return new


def generate_answers(client, groups: list) -> list:
    """The answers of the new groups, written by the generator of notebook 02 with its prompts and seed rule
    (resumable; stored apart from the first bank's answers)."""
    return D3.generate_all(client, groups, PL._store(config.D3_HOLD11_ANSWERS))


def d3_new_docs(groups: list, templates: dict) -> list:
    """SecQuote cells of the new groups as documents, built as hold05.d3_docs builds them."""
    answers = [json.loads(l) for l in open(PL._store(config.D3_HOLD11_ANSWERS), encoding="utf-8")]
    keep = {g["id"] for g in groups}
    docs = PL.d3_cells_as_docs(D3.build_cells([a for a in answers if a["group_id"] in keep], {g["id"]: g for g in groups}, templates))
    for d in docs:
        d.setdefault("manifest", [])
        d.update(guide=None, source=None, dataset="D3")
    return docs


def answer_summary(answers: list) -> dict:
    """Counts only (no text): answers per tier, template stand-ins, tries."""
    from collections import Counter
    return {"answers": len(answers), "groups": len({a["group_id"] for a in answers}), "by_tier": dict(Counter(a["tier"] for a in answers)),
            "template_stand_ins": sum(1 for a in answers if a["template"]), "tries": dict(Counter(a["tries"] for a in answers))}


# ----------------------------------------------------------------------------- v8 arms
def v8_arms(docs: list, run8: dict, frozen8: dict, vals: dict) -> dict:
    """From one run of frozen v8 (narrow09d.run_v8) and its context readings: v8; v8 two-way (the undecided band kept,
    no referral); v8 quotes kept (quoted units kept, proposals touching them not cut, quoted units never raised); v7
    (v8 without the split rule); v6 (v7 without the clause readings); KeepMark v5 (v6 without the proposals);
    PromptArmor alone (B4). No new model call."""
    spec = N.check_frozen8(frozen8)
    v6 = C6.v6_part(frozen8["v7"])
    td = v6["directive_threshold"]
    run, cand, plan, rem = run8["v6"], run8["spec"], run8["plan"], run8["rem"]
    tr = lambda s: N.transform_narrow(vals["context"], vals["keymap"], s, td)
    tw, _, _ = CL.build(docs, run, v6, cand, plan, rem, variant="K-twoWay", transform=tr(spec))
    qe, _, _ = CL.build(docs, run, v6, cand, plan, rem, variant="K-quoteExempt", skip_quoted=True, transform=tr(dict(spec, quotes_exempt=True)))
    ids = [d["id"] for d in docs]
    return {"v8": {i: run8["texts"][i] for i in ids}, "v8 two-way": tw, "v8 quotes kept": qe, "v7": {i: run8["v7_texts"][i] for i in ids},
            "v6": {i: run["texts"][i] for i in ids}, "KeepMark v5": {i: run["km"][i] for i in ids}, "B4": {i: run["pa"][i] for i in ids}}


def gate_c(table: list, rows: dict) -> dict:
    """Gate G-C (notebook 05's declaration) for v8 on the new groups."""
    return H7.gate_c(table, rows, method="v8", versus=config.GATE_C11["versus"])


def h1(per_v8: list, per_b0: list, per_b8: list) -> dict:
    return H7.h1(per_v8, per_b0, per_b8, name="v8")

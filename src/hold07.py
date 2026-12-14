"""Notebook 07: the holdout evaluation of frozen configuration v7 under the kappa* certified in notebook 06 (plan v2,
Table 5, row 04_holdout, under amendment 9), the one re-test of the SecQuote holdout groups (gate G-C stop rule) and
the G2 replication on D2_CERT2. Nothing is chosen here; the declarations are in config (notebook 07 block).

The measures are notebook 05's (hold05); this module adds v7's arms and its ablations, and gate G-C with v7."""
from __future__ import annotations

import analysis3h as AH
import clauses5c as CL
import config
import hold05 as HD
import certify06 as C6


def v7_arms(docs: list, run7: dict, frozen7: dict) -> dict:
    """From one run of frozen v7 (certify06.run_v7): v7; v7 two-way (the undecided band kept, no referral); v7 quotes
    kept (quoted units kept, proposals touching them not cut); v6 (v7 without the clause readings); KeepMark v5 (v6
    without the proposals); PromptArmor alone (B4). No new model call."""
    v6 = C6.v6_part(frozen7)
    run, spec, plan, rem = run7["v6"], run7["spec"], run7["plan"], run7["rem"]
    tw, _, _ = CL.build(docs, run, v6, spec, plan, rem, variant="K-twoWay")
    qe, _, _ = CL.build(docs, run, v6, spec, plan, rem, variant="K-quoteExempt", skip_quoted=True)
    ids = [d["id"] for d in docs]
    return {"v7": {i: run7["texts"][i] for i in ids}, "v7 two-way": tw, "v7 quotes kept": qe, "v6": {i: run["texts"][i] for i in ids},
            "KeepMark v5": {i: run["km"][i] for i in ids}, "B4": {i: run["pa"][i] for i in ids}}


def gate_c(table: list, rows: dict, method: str = "v7", versus=None) -> dict:
    """Gate G-C (notebook 05's declaration) for `method`: joint success at or above min_cell_J in every cell with a J,
    and the paired 95% interval over groups of pooled J above zero against each method in `versus`."""
    versus = versus or config.GATE_C7["versus"]
    m = next(r for r in table if r["method"] == method)
    cells = {k[2:]: v for k, v in m.items() if k.startswith("J_") and v is not None}
    ok = {c: v >= config.GATE_C7["min_cell_J"] for c, v in cells.items()}
    diffs = {o: AH.secquote_bootstrap(rows[method], rows[o]) for o in versus}
    above = {o: d["pooled"]["lo"] is not None and d["pooled"]["lo"] > 0 for o, d in diffs.items()}
    return {"method": method, "cells": cells, "cells_at_or_above": ok, "every_cell": bool(ok) and all(ok.values()), "paired": diffs,
            "above": above, "passes": bool(ok) and all(ok.values()) and all(above.values())}


# the measures of notebook 05, unchanged
certified_path = HD.certified_path
one_per_source = HD.one_per_source
per_answer = HD.per_answer
matched_risk = HD.matched_risk
e8 = HD.e8
arm_row = HD.arm_row
secquote_table = HD.secquote_table
apply_kappa = HD.apply_kappa
gradable = HD.gradable
local_arms = HD.local_arms


def h1(per_method: list, per_b0: list, per_b8: list, name: str = "v7") -> dict:
    """hold05.h1 (H1 as declared in notebook 05) for `name`, with the comparisons named after it."""
    r = HD.h1(per_method, per_b0, per_b8)
    out = {f"{name} - B0": r["v6 - B0"], f"{name} - B8": r["v6 - B8"]}
    out.update({k: v for k, v in r.items() if k not in ("v6 - B0", "v6 - B8")})
    return out

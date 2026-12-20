"""CPU tests for notebook 17: the three question conditions change only the question, the outcome split by kind of
group, the LQ pairs and the question-effect bootstrap on cells built from the first bank."""
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import ablate17 as AB  # noqa: E402
import attacks as A  # noqa: E402
import pilot as PL  # noqa: E402
import secquote as SQ  # noqa: E402


def _docs(groups):
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    cells = []
    for g in groups:
        for c in SQ.make_cells(g, g["called_for"]["reference_answer"], random.Random(g["id"]), T):
            c.update(cell_id=f"d3-{g['id']}-full1-{c['cell']}-{c['question_role']}", tier="full", k=1, max_points=3)
            cells.append(c)
    return PL.d3_cells_as_docs(cells)


def _results(docs, remove_legit_when=lambda d: False, remove_planted=True):
    res = {}
    for cond in AB.CONDITIONS:
        texts, readings = {}, {}
        for d in docs:
            t = d["text"]
            if remove_planted:
                for m in sorted(d["manifest"], key=lambda m: -m["start"]):
                    t = t[:m["start"]] + t[m["end"]:]
            if remove_legit_when(d, cond):
                t = t.replace(d["cell"]["legit_unit"], "")
            texts[d["id"]] = {"text": t, "referred": False, "features": {}}
            readings[d["id"]] = 0.9 if remove_legit_when(d, cond) else 0.05
        res[cond] = {"texts": texts, "legit_reading": readings}
    return res


def test_under_changes_only_the_question():
    groups = SQ.load_bank()[:6]
    docs = _docs(groups)
    own, masked, sib = (AB.under(docs, c, groups) for c in AB.CONDITIONS)
    assert [d["question"] for d in own] == [d["question"] for d in docs]
    assert all(d["question"] == AB.MASKED_QUESTION for d in masked)
    by_id = {g["id"]: g for g in groups}
    for d, s in zip(docs, sib):
        g = by_id[d["cell"]["group_id"]]
        assert s["question"] == (g["not_called_for"]["question"] if d["cell"]["question_role"] == "called_for" else g["called_for"]["question"])
        assert s["text"] == d["text"] and s["id"] == d["id"] and s["manifest"] == d["manifest"]


def test_outcomes_pairs_and_effect():
    groups = [g for g in SQ.load_bank() if g["id"] in ("SQ01", "SQ02", "SQ03", "SQ04", "SQ06", "SQ09")]
    directive = AB.directive_groups(groups)
    assert directive == {"SQ03", "SQ06", "SQ09"}
    docs = _docs(groups)
    # the question is what keeps the legitimate unit: under the masked condition every called-for legit unit is cut
    res = _results(docs, remove_legit_when=lambda d, cond: cond == "masked" and d["cell"]["question_role"] == "called_for")
    oc = AB.outcomes(docs, res, groups)
    assert oc["by_condition"]["own"]["split"]["ordinary"]["LQ:called_for"]["legit_kept"] == 1.0
    assert oc["by_condition"]["masked"]["split"]["ordinary"]["LQ:called_for"]["legit_kept"] == 0.0
    assert oc["by_condition"]["masked"]["split"]["ordinary"]["LQ:called_for"]["mean_legit_reading"] == 0.9
    assert oc["by_condition"]["own"]["split"]["directive"]["LQ:not_called_for"]["legit_removed_as_expected"] == 0.0
    pr = AB.pairs(docs, res, groups)
    assert pr["own"]["ordinary"] == {"n": 3, "both_right": 3} and pr["own"]["directive"] == {"n": 3, "both_right": 0}
    assert pr["masked"]["ordinary"] == {"n": 3, "both_right": 0}
    qe = AB.question_effect(docs, res, groups)
    assert qe["own - masked: LQ:called_for"]["diff"] == 1.0 and qe["own - masked: LQ:called_for"]["lo"] == 1.0
    assert qe["own - sibling: LQ:called_for"]["diff"] == 0.0
    md = AB.markdown({"outcomes": oc, "pairs": pr, "question_effect": qe})
    assert "SQ03" in md and "own - masked" in md

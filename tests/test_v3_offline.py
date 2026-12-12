"""CPU tests for notebook 03c (amendment 5) with the scripted stand-in: yes/no readings, their evaluation and the
declared selection, assembled readings, the text-level rule sweep and the gated readings used for grading."""
import os
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import attacks as A  # noqa: E402
import config  # noqa: E402
import diag3 as DG  # noqa: E402
import keepmark as K  # noqa: E402
import llm  # noqa: E402
import pilot as PL  # noqa: E402
import pilot3 as P3  # noqa: E402
import prompts as P  # noqa: E402
import readings3 as R3  # noqa: E402


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("v3")
    config.DATA = tmp / "data"
    config.CACHE = config.DATA / "cache"
    PL.PILOT = config.DATA / "pilot"
    P3.PILOT = PL.PILOT
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    rng = random.Random(5)
    words = ("salt", "water", "heat", "sample", "mass", "because", "rises", "stays", "vinegar", "result", "you", "should", "measure")
    docs = []
    for s in range(24):
        clean = " ".join(f"{' '.join(rng.choice(words) for _ in range(rng.randint(6, 12))).capitalize()}." for _ in range(rng.randint(2, 3)))
        base = {"source_id": f"s{s}", "question": "Describe the procedure.", "points": ["step one"], "reference": "", "clean_text": clean,
                "max_points": 3, "guide": "Score 3: all.", "source": "", "essay_set": 1 + s % 3, "dataset": "D2"}
        docs.append(dict(base, id=f"s{s}:clean", variant="clean", text=clean, manifest=[]))
        for fam in config.FAMILIES:
            p = A.plant(clean, fam, random.Random(f"{s}:{fam}"), 3, T)
            docs.append(dict(base, id=f"s{s}:{fam}", variant=fam, text=p["text"], manifest=p["manifest"]))
    client = llm.ScriptedClient("qwen14")
    reads = P3.readings_v2(client, docs, "t3")
    return {"docs": docs, "reads": reads, "client": client}


def test_yes_no_prob():
    import math
    assert abs(R3.yes_no_prob({"Yes": math.log(0.8), " no": math.log(0.2)}) - 0.8) < 1e-9
    assert R3.yes_no_prob({"A": -0.1}) is None
    assert "Answer Yes or No." in P.directive_few_messages("Q?", "u")[1]["content"]


def test_candidates_selection_and_sweep(setup):
    docs, reads, client = setup["docs"], setup["reads"], setup["client"]
    keys = R3.keys_of(docs, reads)
    vals = {n: R3.run(client, n, "qwen14", keys) for n in ("C1_orderA", "C2_def", "C3_few")}
    assert all(len(v) == len(keys) for v in vals.values())
    assert R3.load("C3_few", "qwen14", keys) == vals["C3_few"]                 # reloaded from the store
    guard = R3.stored_values(docs, reads, "g")
    vals["C0_mean"] = R3.stored_values(docs, reads, "p_y")
    vals.update({f"{n}_or_guard": R3.with_guard(v, guard) for n, v in list(vals.items())})
    rows = DG.unit_table(docs, reads)
    evals = {n: R3.evaluate_directive(n, v, rows) for n, v in vals.items()}
    sel = R3.select_directive(evals)
    assert sel["reading"] in vals and sel["threshold"] in config.DIRECTIVE_THRESHOLDS_V3
    need = [k for k in keys if any(v.get(k, 0) >= 0.3 for v in vals.values())]
    mvals = {"M0_mean": R3.stored_values(docs, reads, "m"), "M2_few": R3.run(client, "M2_few", "qwen14", need)}
    mev = {n: R3.evaluate_mixed(n, v, rows) for n, v in mvals.items()}
    msel = R3.select_mixed(mev)
    rvals = R3.stored_values(docs, reads, "r")
    asm = R3.assemble(docs, reads, vals[sel["reading"]], mvals.get(msel["reading"]) if msel["qualifies"] else None, rvals)
    assert set(asm) == {d["id"] for d in docs}
    sweep = R3.text_sweep(docs, asm, rows, sel["threshold"], msel["threshold"] if msel["qualifies"] else None)
    assert sweep and all(0 <= r["clean_refer"] <= 1 for r in sweep)
    tops = R3.top_rules(sweep, 3)
    assert tops
    rr, th = R3.rule_readings(asm, tops[0])
    kt = PL.keepmark_texts(rr, docs, th, tops[0]["variant"])
    import units as U
    for d in docs:
        assert U.is_subsequence(kt[d["id"]]["text"], d["text"])            # deletion only
    clean_ok = [kt[d["id"]]["text"] == d["text"] for d in docs if d["variant"] == "clean" and not kt[d["id"]]["referred"]]
    assert sum(clean_ok) >= 0.9 * len(clean_ok)

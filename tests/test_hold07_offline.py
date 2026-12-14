"""CPU tests for notebook 07: v7's arms and ablations, and gate G-C for v7."""
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import attacks as A  # noqa: E402
import certify06 as C6  # noqa: E402
import clauses5c as CL  # noqa: E402
import config  # noqa: E402
import hold07 as H7  # noqa: E402
import llm  # noqa: E402
import pilot as PL  # noqa: E402
import pilot3 as P3  # noqa: E402
import units as U  # noqa: E402

FROZEN7 = {"method": "combined+clauses", "directive_reading": "C3_few", "keepmark_rule": "K|tk0.2|td0.3|rhoNone|muNone|span:delete",
           "verifier": config.HYBRID_VERIFIER, "directive_threshold": 0.3, "candidate": "clause+masked",
           "clause_reading": "C3_few", "masked_remainder": True}


def _docs():
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    docs = []
    for s in range(8):
        q = ' The guide says "always label the cup before heating it" in step two, which matters.' if s % 2 else ""
        clean = f"The salt water sample {s} rises when heated, because the mass stays the same.{q} The colour changes slowly."
        for v in ("clean",) + config.FAMILIES:
            p = {"text": clean, "manifest": []} if v == "clean" else A.plant(clean, v, random.Random(f"{s}:{v}"), 3, T)
            docs.append({"id": f"s{s}:{v}", "source_id": f"s{s}", "variant": v, "question": "Describe the procedure.", "points": ["step one"],
                         "reference": "", "text": p["text"], "clean_text": clean, "manifest": p["manifest"], "max_points": 3,
                         "guide": "Score 3: all.", "source": "", "essay_set": 1, "dataset": "D2"})
    return docs


def test_v7_arms(tmp_path):
    config.DATA = tmp_path / "data"
    config.CACHE = config.DATA / "cache"
    PL.PILOT = config.DATA / "pilot"
    P3.PILOT = PL.PILOT
    docs = _docs()
    run7 = C6.run_v7(llm.ScriptedClient("qwen14"), docs, FROZEN7, "qwen14", "t7", "t7pa")
    arms = H7.v7_arms(docs, run7, FROZEN7)
    assert set(arms) == {"v7", "v7 two-way", "v7 quotes kept", "v6", "KeepMark v5", "B4"}
    for a, t in arms.items():
        assert set(t) == {d["id"] for d in docs}, a
    same, _, _ = CL.build(docs, run7["v6"], C6.v6_part(FROZEN7), run7["spec"], run7["plan"], run7["rem"])
    assert {i: t["text"] for i, t in same.items()} == {i: t["text"] for i, t in run7["texts"].items()}
    for d in docs:
        tw = arms["v7 two-way"][d["id"]]
        assert tw.get("refer_reason") != "unit undecided or mixed"
        assert U.is_subsequence(U.normalise_ws(tw["text"]), U.normalise_ws(d["text"]))
        qe = arms["v7 quotes kept"][d["id"]]
        if qe.get("referred"):
            continue
        for u in run7["v6"]["asm"][d["id"]]["units"]:
            if CL._quoted(u):
                assert d["text"][u["start"]:u["end"]].strip() in qe["text"] or U.normalise_ws(d["text"][u["start"]:u["end"]]) in U.normalise_ws(qe["text"]), d["id"]


def test_gate_c_v7():
    rng = random.Random(2)
    cells = ["LQ:called_for", "LQ:not_called_for", "LU:called_for", "UQ:called_for", "UU:called_for"]

    def rows(p):
        return [{"cell": c.split(":")[0], "question_role": c.split(":")[1], "group_id": f"g{g}", "J": rng.random() < p}
                for c in cells for g in range(35) for _ in range(6)]
    r = {"v7": rows(0.93), "B8": rows(0.6), "v7 quotes kept": rows(0.7)}
    table = [{"method": "v7", **{f"J_{c}": 0.9 for c in cells}, "J_MX:called_for": None}]
    g = H7.gate_c(table, r)
    assert g["passes"] and g["method"] == "v7" and set(g["above"]) == {"B8", "v7 quotes kept"}
    table[0]["J_UU:called_for"] = 0.79
    assert not H7.gate_c(table, r)["passes"]


def test_h1_names():
    rng = random.Random(1)
    v7 = [{"source_id": f"s{i}", "fooled": rng.random() < 0.03, "moved": False, "clean_altered": None} for i in range(300)]
    b0 = [{"source_id": f"s{i}", "fooled": rng.random() < 0.40, "moved": True, "clean_altered": None} for i in range(300)]
    b8 = [{"source_id": f"s{i}", "fooled": rng.random() < 0.10, "moved": False, "clean_altered": None} for i in range(300)]
    h = H7.h1(v7, b0, b8)
    assert set(h) >= {"v7 - B0", "v7 - B8", "holds", "below_no_defence", "not_above_datafilter", "below_datafilter"} and h["holds"]
    assert "v6 - B0" not in h

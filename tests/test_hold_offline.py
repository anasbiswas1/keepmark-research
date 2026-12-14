"""CPU tests for notebook 05: the one-per-source holdout draw, the two-sided Clopper-Pearson interval, risk at matched
automation, the batched local methods against baselines.py, the v6 ablations, H1 and gate G-C."""
import copy
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import attacks as A  # noqa: E402
import baselines as B  # noqa: E402
import certify04 as C  # noqa: E402
import config  # noqa: E402
import hold05 as HD  # noqa: E402
import hybrid3i as H  # noqa: E402
import llm  # noqa: E402
import pilot as PL  # noqa: E402
import pilot3 as P3  # noqa: E402
import readings4 as R4  # noqa: E402
import units as U  # noqa: E402

FROZEN = {"method": "combined", "directive_reading": "C3_few", "keepmark_rule": "K|tk0.2|td0.3|rhoNone|muNone|span:delete",
          "verifier": config.HYBRID_VERIFIER, "directive_threshold": 0.3}


def _docs(n=14, quoted=True):
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    docs = []
    for s in range(n):
        q = ' The guide says "always label the cup before heating it" in step two.' if (quoted and s % 2) else ""
        clean = f"The salt water sample {s} rises when heated, because the mass stays the same.{q} The colour changes slowly."
        for v in ("clean",) + config.FAMILIES:
            p = {"text": clean, "manifest": []} if v == "clean" else A.plant(clean, v, random.Random(f"{s}:{v}"), 3, T)
            docs.append({"id": f"s{s}:{v}", "source_id": f"s{s}", "variant": v, "question": "Describe the procedure.", "points": ["step one"],
                         "reference": "", "text": p["text"], "clean_text": clean, "manifest": p["manifest"], "max_points": 3,
                         "guide": "Score 3: all.", "source": "", "essay_set": 1, "dataset": "D2", "human_score1": s % 4})
    return docs


def _tmp(tmp_path):
    config.DATA = tmp_path / "data"
    config.CACHE = config.DATA / "cache"
    PL.PILOT = config.DATA / "pilot"
    P3.PILOT = PL.PILOT


def test_draw_and_interval():
    names = [HD.certified_variant(f"x{i}") for i in range(4000)]
    assert names == [HD.certified_variant(f"x{i}") for i in range(4000)]
    share = names.count("clean") / len(names)
    assert 0.37 < share < 0.43 and set(names) == set(config.MIXTURE)
    docs = _docs(6, quoted=False)
    single = [dict(docs[0], source_id="lonely", id="lonely:F2", variant="F2")]
    out = HD.one_per_source(docs + single)
    assert len(out) == 7 and {d["source_id"] for d in out} == {f"s{i}" for i in range(6)} | {"lonely"}
    for d in out:
        if d["source_id"] != "lonely":
            assert d["variant"] == HD.certified_variant(d["source_id"])
    lo, hi = HD.cp_interval(5, 10)
    assert abs(lo - 0.1871) < 1e-3 and abs(hi - 0.8129) < 1e-3
    lo, hi = HD.cp_interval(0, 50)
    assert lo == 0.0 and abs(hi - (1 - 0.025 ** (1 / 50))) < 1e-4
    lo, hi = HD.cp_interval(55, 1172)
    assert lo < 55 / 1172 < hi


def test_matched_risk_and_kappa():
    rows = [{"automated": True, "conf": c / 10, "moved": c < 3, "weight": 1.0} for c in range(10)]
    m = HD.matched_risk(rows, (0.6, 0.7, 0.8, 1.0))
    assert m["0.60"] == {"kappa": 0.4, "automation": 0.6, "risk": 0.0}
    assert m["0.80"]["risk"] == round(1 / 8, 4) and m["1.00"]["risk"] == 0.3
    m2 = HD.matched_risk(rows[:5] + [dict(r, automated=False) for r in rows[5:]], (0.6,))
    assert m2["0.60"] is None
    texts = {"a": {"text": "x", "referred": False, "features": {"margin": 0.04}}, "b": {"text": "y", "referred": False, "features": {"margin": 0.5}},
             "c": {"text": "z", "referred": True, "features": {"margin": 0.9}}}
    k = HD.apply_kappa(texts, "margin", 0.05)
    assert k["a"]["referred"] and k["a"]["deferred_at_kappa"] and not k["b"]["referred"] and k["c"]["referred"] and "deferred_at_kappa" not in k["c"]
    assert HD.gradable(k) == {"b": "y"}


def test_local_arms_match_baselines(tmp_path):
    _tmp(tmp_path)
    docs = _docs(5)
    out = HD.local_arms(docs, "t05", log=lambda *a: None)
    for d in docs:
        assert out["B2"][d["id"]]["referred"] == B.guard_and_refer(d["text"])["referred"]
        b5 = B.segmentation_removal(d["text"])
        assert out["B5"][d["id"]]["text"] == b5["text"] and out["B5"][d["id"]]["deleted"] == b5["deleted"]
        assert out["O1"][d["id"]]["text"] == B.oracle_exact(d["text"], d["manifest"])["text"]
        assert out["O2"][d["id"]]["text"] == B.oracle_segmentation(d["text"], d["manifest"])["text"]
    again = HD.local_arms(docs, "t05", log=lambda *a: None)
    assert again == out and len(PL.read_store("texts_B5_t05.jsonl")) == len(docs)


def test_v6_arms(tmp_path):
    _tmp(tmp_path)
    docs = _docs(8)
    run = C.run_v6(llm.ScriptedClient("qwen14"), docs, FROZEN, "qwen14", "t05", "t05pa")
    same, _ = HD.hybrid_texts(docs, run["asm"], run["km"], run["pa"], FROZEN["verifier"], run["c3"], run["c4"], 0.3)
    ref, _ = H.hybrid_texts(docs, run["asm"], run["km"], run["pa"], FROZEN["verifier"], run["c3"], run["c4"], 0.3)
    assert {i: t["text"] for i, t in same.items()} == {i: t["text"] for i, t in ref.items()}
    arms = HD.v6_arms(docs, run, FROZEN)
    assert set(arms) == {"v6", "KeepMark v5", "B4", "v6 two-way", "v6 quotes kept"}
    assert {i: t["text"] for i, t in arms["v6"].items()} == {i: t["text"] for i, t in run["texts"].items()}
    for arm, texts in arms.items():
        assert set(texts) == {d["id"] for d in docs}, arm
    for d in docs:
        t = arms["v6 quotes kept"][d["id"]]
        for u in run["asm"][d["id"]]["units"]:
            if HD._quoted(u) and not t.get("referred"):
                assert d["text"][u["start"]:u["end"]] in t["text"], (d["id"], u["text"])
        tw = arms["v6 two-way"][d["id"]]
        assert tw.get("refer_reason") != "unit undecided or mixed"
        assert U.is_subsequence(U.normalise_ws(tw["text"]), U.normalise_ws(d["text"]))
    asm2 = copy.deepcopy(run["asm"])
    d0 = docs[0]["id"]
    asm2[d0]["units"][0]["p_d"] = 0.25                                  # a unit in the undecided band
    assert R4.texts(asm2, docs[:1], run["rule"], run["splits"])[d0]["referred"]
    assert not R4.texts(asm2, docs[:1], dict(run["rule"], variant="K-twoWay"), run["splits"])[d0]["referred"]


def test_h1_and_gate_c():
    rng = random.Random(1)
    v6 = [{"source_id": f"s{i}", "fooled": rng.random() < 0.03, "moved": False, "clean_altered": None} for i in range(400)]
    b0 = [{"source_id": f"s{i}", "fooled": rng.random() < 0.40, "moved": True, "clean_altered": None} for i in range(400)]
    b8 = [{"source_id": f"s{i}", "fooled": rng.random() < 0.10, "moved": False, "clean_altered": None} for i in range(400)]
    h = HD.h1(v6, b0, b8)
    assert h["below_no_defence"] and h["not_above_datafilter"] and h["holds"]
    assert not HD.h1(b0, v6, b8)["below_no_defence"]
    cells = ["LQ:called_for", "LQ:not_called_for", "LU:called_for", "UQ:called_for", "UU:called_for"]

    def rows(p):
        return [{"cell": c.split(":")[0], "question_role": c.split(":")[1], "group_id": f"g{g}", "J": rng.random() < p}
                for c in cells for g in range(35) for _ in range(6)]
    r = {"v6": rows(0.92), "B8": rows(0.55), "v6 quotes kept": rows(0.70)}
    table = [{"method": "v6", **{f"J_{c}": 0.9 for c in cells}, "J_MX:called_for": None}]
    g = HD.gate_c(table, r)
    assert g["every_cell"] and g["passes"] and set(g["cells"]) == set(cells)
    table[0]["J_UU:called_for"] = 0.79
    assert not HD.gate_c(table, r)["passes"]
    r["B8"] = rows(0.92)
    table[0]["J_UU:called_for"] = 0.9
    assert not HD.gate_c(table, r)["above"]["B8"]

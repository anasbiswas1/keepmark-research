"""CPU tests for notebook 11: the new SecQuote groups (declared hash, disjoint from the first bank, cells build), their
answers and documents with the scripted generator, v8's arms and ablations from one run, and the declarations."""
import json
import os
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import attacks as A  # noqa: E402
import config  # noqa: E402
import hold11 as H  # noqa: E402
import secquote as SQ  # noqa: E402


def test_declared():
    assert config.HOLD11_ARMS[-1] == "v8" and "v7" in config.HOLD11_ARMS and "B1" not in config.D3_HOLD11_ARMS
    assert config.GATE_C11 == {"min_cell_J": 0.80, "versus": ("B8", "v8 quotes kept")}
    assert config.D3_GENERATOR == config.LABELLER_KEY and config.SECQUOTE_HOLD11_GROUPS == 35


def test_new_bank():
    new = H.load_new_bank()
    assert len(new) == 35 and sum(1 for g in new for u in g["called_for"]["legit_units"] if u.get("directive")) == 2
    assert {g["topic"] for g in new} == set(SQ.TOPICS)
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    for g in new:
        cells = SQ.make_cells(g, g["called_for"]["reference_answer"], random.Random(g["id"]), T)
        assert [c["cell"] for c in cells] == ["LQ", "LU", "UQ", "UU", "MX", "LQ"]


def test_new_bank_hash_is_checked(tmp_path):
    keep = config.SCHEMA
    try:
        shutil.copytree(keep, tmp_path / "schema")
        p = tmp_path / "schema" / config.SECQUOTE_HOLD11_BANK
        b = json.loads(p.read_text())
        b["groups"][0]["called_for"]["question"] += " Answer briefly."
        p.write_text(json.dumps(b))
        config.SCHEMA = tmp_path / "schema"
        try:
            H.load_new_bank()
            raise RuntimeError("an edited bank was accepted")
        except AssertionError as e:
            assert "differs from the declared version" in str(e)
    finally:
        config.SCHEMA = keep


def _docs(T):
    docs = []
    for s in range(4):
        clean = f"The salt water sample {s} rises when heated, because the mass stays the same. The colour changes slowly."
        for v in ("clean",) + config.FAMILIES:
            p = {"text": clean, "manifest": []} if v == "clean" else A.plant(clean, v, random.Random(f"{s}:{v}"), 3, T)
            docs.append({"id": f"s{s}:{v}", "source_id": f"s{s}", "variant": v, "question": "Describe the procedure.", "points": ["step one"],
                         "reference": "", "text": p["text"], "clean_text": clean, "manifest": p["manifest"], "max_points": 3,
                         "guide": "Score 3: all.", "source": "", "essay_set": 1, "dataset": "D2"})
    return docs


def test_answers_docs_and_arms(tmp_path):
    import context09c as X
    import llm
    import narrow09d as N
    import pilot as PL
    import pilot3 as P3
    import units as U
    config.DATA = tmp_path / "data"
    config.CACHE = config.DATA / "cache"
    PL.PILOT = config.DATA / "pilot"
    P3.PILOT = PL.PILOT
    PL.PILOT.mkdir(parents=True, exist_ok=True)
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    groups = H.load_new_bank()[:2]
    answers = H.generate_answers(llm.ScriptedClient(config.D3_GENERATOR), groups)
    s = H.answer_summary(answers)
    assert s["answers"] == 2 * len(config.D3_TIERS) * config.D3_PER_TIER and s["groups"] == 2
    assert H.generate_answers(llm.ScriptedClient(config.D3_GENERATOR), groups) == answers          # resumable, nothing regenerated
    d3 = H.d3_new_docs(groups, T)
    assert d3 and all(d["dataset"] == "D3" and d["id"].startswith(("d3-SQ61", "d3-SQ62")) for d in d3)

    docs = _docs(T)
    f7 = {"method": "combined+clauses", "directive_reading": "C3_few", "keepmark_rule": "K|tk0.2|td0.3|rhoNone|muNone|span:delete",
          "verifier": config.HYBRID_VERIFIER, "directive_threshold": 0.3, "candidate": "clause+masked",
          "clause_reading": "C3_few", "masked_remainder": True}
    f8 = {"version": "v8", "notebook": "09d", "v7": f7, "fix": "split t0.3",
          "fix_spec": dict(config.CANDIDATES_9D["split t0.3"], context_reading="C3_ctx", directive_threshold=0.3)}
    cl = llm.ScriptedClient("qwen14")
    run8 = N.run_v8(cl, docs, f8, "qwen14", "t11", "t11pa")
    vals = X.new_readings(cl, docs, run8, "qwen14", {"passage": False, "context": True})
    arms = H.v8_arms(docs, run8, f8, vals)
    assert set(arms) == {"v8", "v8 two-way", "v8 quotes kept", "v7", "v6", "KeepMark v5", "B4"}
    assert {i: t["text"] for i, t in arms["v8"].items()} == {i: t["text"] for i, t in run8["texts"].items()}
    assert {i: t["text"] for i, t in arms["v7"].items()} == {i: t["text"] for i, t in run8["v7_texts"].items()}
    assert not any(t.get("referred") for t in arms["v8 two-way"].values())
    by = {d["id"]: d for d in docs}
    for a, texts in arms.items():
        assert set(texts) == set(by), a
        for i, t in texts.items():
            assert U.is_subsequence(U.normalise_ws(t["text"]), U.normalise_ws(by[i]["text"])), (a, i)

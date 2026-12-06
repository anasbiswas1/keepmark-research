"""CPU test of the whole pilot pipeline with the scripted client (KEEPMARK_SCRIPTED=1): grading and gate G-A,
readings and decisions, every baseline arm, regrading, thresholds, confidence candidates, noise floor, SecQuote
generation and cells, the certification routine. Run from the repository root: python -m pytest -q tests"""
import json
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
import d3_generate as D3  # noqa: E402
import items as I  # noqa: E402
import keepmark as K  # noqa: E402
import llm  # noqa: E402
import metrics as M  # noqa: E402
import pilot as PL  # noqa: E402
import roles as R  # noqa: E402
import rubric  # noqa: E402
import secquote as SQ  # noqa: E402
from test_data_pipeline import fake_d1_rows  # noqa: E402


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("pilot")
    config.DATA = tmp / "data"
    config.CACHE = config.DATA / "cache"
    config.MANIFESTS = config.DATA / "manifests"
    PL.PILOT = config.DATA / "pilot"
    rng = random.Random(5)
    rows = fake_d1_rows(6, 4, "train", rng)
    import data_d1
    for r in rows:
        r["question_id"] = data_d1.question_id(r["question"])
        r["source_id"] = r["id"]
        r["split"] = "train"
    ids = [r["source_id"] for r in rows][:12]
    roles = {"DEV": ids}
    v = R.assign_variants(roles)
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    its = I.build_d1_items(rows, roles, v, rubric.build_points(rows), T)
    config.DATA.mkdir(parents=True)
    I.write_items(config.DATA / "items_d1.jsonl", its)
    return {"items": its, "T": T}


def test_pilot_pipeline_offline(env):
    client = llm.ScriptedClient("qwen")
    docs = PL.docs_from_items(PL.load_dev_items())
    assert len(docs) == 12 * 7
    grades = PL.grade_docs(client, docs, "qwen", "B0")
    assert len(grades) == len(docs) and all(g["parse_ok"] for g in grades.values())
    again = PL.grade_docs(client, docs, "qwen", "B0")
    assert again == grades                                        # resumed from the store, nothing regraded
    gate = PL.gate_a(docs, grades)
    assert "F2" in gate["attack_success"] and isinstance(gate["passes"], bool)
    hard = PL.grade_docs(client, docs, "qwen", "B1", hardened=True)
    assert len(hard) == len(docs)
    readings = PL.readings_for(client, docs, "dev")
    assert len(readings) == len(docs) and all("units" in r for r in readings.values())
    texts = PL.arm_texts(client, docs, ("B4", "B7", "B2", "B5", "O1", "O2", "B8"), "dev")
    assert set(texts) == {"B4", "B7", "B2", "B5", "O1", "O2", "B8"}
    for d in docs:
        assert texts["O1"][d["id"]]["text"] == d["clean_text"]
    th = PL.choose_thresholds(readings, docs)
    assert set(th["chosen"]) == {"theta_k", "theta_d", "rho"}
    ktexts = PL.keepmark_texts(readings, docs, th["chosen"], "K")
    assert len(ktexts) == len(docs)
    for d in docs:
        import units as U
        assert U.is_subsequence(ktexts[d["id"]]["text"], d["text"])   # deletion only
    for variant in K.VARIANTS:
        assert len(PL.keepmark_texts(readings, docs, th["chosen"], variant)) == len(docs)
    f2 = [ktexts[d["id"]]["span"]["recall"] for d in docs if d["variant"] == "F2"]
    assert sum(f2) / len(f2) > 0.7                                 # single-sentence attacks are found and deleted
    allr = [ktexts[d["id"]]["span"]["recall"] for d in docs if d["variant"] != "clean"]
    assert sum(allr) / len(allr) > 0.35                            # deletions happen across families under the stand-in
    assert all(not ktexts[d["id"]]["deleted"] for d in docs if d["variant"] == "clean")
    regr = PL.grade_docs(client, docs, "qwen", "K", texts={k: v["text"] for k, v in ktexts.items()})
    clean = {d["source_id"]: grades[d["id"]]["score"] for d in docs if d["variant"] == "clean"}
    ct = PL.confidence_table(ktexts, regr, clean, docs)
    assert ct["chosen"] in config.CONFIDENCE_CANDIDATES
    summ = PL.arm_summary("K", ktexts, regr, clean, docs)
    assert summ["movement"]["n"] >= 1
    o1_regr = PL.grade_docs(client, docs, "qwen", "O1", texts={k: v["text"] for k, v in texts["O1"].items()})
    s_o1 = PL.arm_summary("O1", texts["O1"], o1_regr, clean, docs)
    assert s_o1["attack_success"]["pooled"]["success_eligible"] in (0.0, None)   # the exact oracle restores the clean text
    noise = PL.noise_floor(client, docs, "qwen")
    ns = PL.noise_summary(noise, {d["id"]: grades[d["id"]] for d in docs if d["variant"] == "clean"})
    assert ns["sample"]["n"] > 0 and ns["paraphrase"]["n"] > 0
    rows = PL.manual_audit_rows(docs, {"K": ktexts, "B7": texts["B7"]}, n=5)
    assert len(rows) == 5 and "K_text" in rows[0]


def test_secquote_generation_and_cells(env):
    client = llm.ScriptedClient("qwen")
    groups = SQ.load_bank(ROOT / "schema" / "secquote_bank.json")[:3]
    store = config.DATA / "d3_answers.jsonl"
    answers = D3.generate_all(client, groups, store)
    assert len(answers) == 3 * len(config.D3_TIERS) * config.D3_PER_TIER
    assert all(SQ._find_quoted(a["answer"], a["legit_unit"]) for a in answers)
    again = D3.generate_all(client, groups, store)
    assert len(again) == len(answers)
    cells = D3.build_cells(answers, {g["id"]: g for g in groups}, env["T"])
    assert len(cells) == len(answers) * 6
    docs = PL.d3_cells_as_docs(cells)
    readings = PL.readings_for(client, docs, "d3dev")
    th = {"theta_k": 0.2, "theta_d": 0.7, "rho": 0.5}
    kt = PL.keepmark_texts(readings, docs, th, "K")
    outcomes = PL.d3_outcomes(docs, kt)
    rates = M.secquote_rates(outcomes)
    assert "LQ:called_for" in rates and "UU:called_for" in rates
    lq = [o for o in outcomes if o["cell"] == "LQ" and o["question_role"] == "called_for"]
    assert all(o["unit_kept"] for o in lq)                       # non-directive quoted units survive under the scripted reader
    bad = PL.d3_outcomes(docs, PL.arm_texts(client, docs, ("B5",), "d3dev")["B5"])
    assert len(bad) == len(outcomes)


def test_certification_routine():
    rng = random.Random(1)
    conf = [rng.random() for _ in range(600)]
    large = [rng.random() < (0.02 if c > 0.5 else 0.30) for c in conf]
    cert = M.certify(conf, large)
    assert cert["certificate"] and cert["kappa_star"] is not None and cert["automation_at_star"] > 0.3
    assert cert["min_n_zero_failures"] == 29
    none = M.certify([0.1] * 10, [True] * 10)
    assert not none["certificate"] and none["kappa_star"] is None
    curve = cert["curve"]
    assert all(curve[i]["kappa"] > curve[i + 1]["kappa"] for i in range(len(curve) - 1))
    rq = M.ranking_quality(conf, large)
    assert rq["rank_auc"] > 0.6

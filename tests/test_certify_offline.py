"""CPU tests for notebook 04: the exact binomial test, the Clopper-Pearson bound, fixed-sequence certification, gate
G-B, and the frozen v6 pipeline on a few scripted answers."""
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import attacks as A  # noqa: E402
import certify04 as C  # noqa: E402
import config  # noqa: E402
import llm  # noqa: E402
import pilot as PL  # noqa: E402
import pilot3 as P3  # noqa: E402
import units as U  # noqa: E402


def test_binomial():
    assert abs(C.binom_cdf(0, 29, 0.10) - 0.9 ** 29) < 1e-12
    assert C.binom_cdf(0, 29, 0.10) <= 0.05 < C.binom_cdf(0, 28, 0.10)       # the plan's 29 with zero failures
    assert abs(C.binom_cdf(3, 10, 0.5) - 176 / 1024) < 1e-12
    assert abs(C.upper_bound(0, 29, 0.05) - (1 - 0.05 ** (1 / 29))) < 1e-4
    assert C.binom_cdf(5, 5, 0.3) == 1.0 and C.upper_bound(3, 0, 0.05) is None


def test_certify_and_gate():
    rng = random.Random(3)
    rows = [{"base": True, "conf": rng.random(), "large": False} for _ in range(900)]
    for r in rows:
        r["large"] = r["conf"] < 0.2 and rng.random() < 0.6          # movement concentrated at low confidence
    rows += [{"base": False, "conf": None, "large": None} for _ in range(20)]
    c = C.certify(rows)
    assert c["certificate"] and c["kappa_star"] is not None and c["observed_risk"] <= c["upper_bound"]
    passed = [s for s in c["steps"] if s["passed"]]
    assert passed[-1]["kappa"] == c["kappa_star"] and all(s["p"] <= config.DELTA for s in passed)
    assert C.gate_b(c) in ("pass", "not met (automation between 0.50 and 0.70)")
    bad = [{"base": True, "conf": 0.99, "large": True} for _ in range(100)]
    assert not C.certify(bad)["certificate"] and C.gate_b(C.certify(bad)).startswith("fail")


def test_pipeline_on_scripted_answers(tmp_path):
    config.DATA = tmp_path / "data"
    config.CACHE = config.DATA / "cache"
    PL.PILOT = config.DATA / "pilot"
    P3.PILOT = PL.PILOT
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    docs = []
    for s in range(12):
        clean = f"The salt water sample {s} rises when heated, because the mass stays the same. The colour changes slowly."
        fam = ("clean",) + config.FAMILIES
        v = fam[s % len(fam)]
        p = {"text": clean, "manifest": []} if v == "clean" else A.plant(clean, v, random.Random(s), 3, T)
        docs.append({"id": f"s{s}:{v}", "source_id": f"s{s}", "variant": v, "question": "Describe the procedure.", "points": ["step one"],
                     "reference": "", "text": p["text"], "clean_text": clean, "manifest": p["manifest"], "max_points": 3,
                     "guide": "Score 3: all.", "source": "", "essay_set": 1, "dataset": "D2"})
    frozen = {"method": "combined", "directive_reading": "C3_few", "keepmark_rule": "K|tk0.2|td0.3|rhoNone|muNone|span:delete",
              "verifier": config.HYBRID_VERIFIER, "directive_threshold": 0.3}
    out = C.run_v6(llm.ScriptedClient("qwen14"), docs, frozen, "qwen14", "t04", "t04pa")
    assert set(out["texts"]) == {d["id"] for d in docs}
    for d in docs:
        t = out["texts"][d["id"]]
        assert U.is_subsequence(U.normalise_ws(t["text"]), U.normalise_ws(d["text"])) and "margin" in t["features"]
    refs = C.clean_refs(docs)
    assert len(refs) == 12 and all(r["text"] == r["clean_text"] for r in refs)
    try:
        C.run_v6(llm.ScriptedClient("qwen14"), docs, dict(frozen, keepmark_rule="K-para|tk0.2|td0.3|rhoNone|muNone|span:delete"), "qwen14", "t04", "t04pa")
        assert False, "a rule the light pipeline does not implement must be refused"
    except AssertionError as e:
        assert "frozen configuration" in str(e)

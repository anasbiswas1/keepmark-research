"""CPU tests for notebook 10: the fresh draw (disjoint roles, nothing an earlier role holds, the paired part inside
D2_HOLD3, reproducible), the declared sizes and exclusions, and the v8 against v7 paired counts."""
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import config  # noqa: E402
import certify10 as CF  # noqa: E402


def _rows(n=4000):
    rng = random.Random(3)
    return [{"source_id": f"{s}-{k}", "set": s, "score1": rng.randint(0, 3)} for s in range(1, 11) for k in range(n // 10)]


def test_declared():
    assert config.D2G_ROLE_SIZES == {"D2_CERT3": 1200, "D2_HOLD3": 540} and config.D2G_HOLD3_PAIRED == 200
    assert "d2_fresh_roles.json" in config.D2G_EXCLUDE and config.D2G_TAG != config.D2F_TAG
    assert config.CERT3_ROLE == CF.ROLE_NAMES[0] and config.D2G_PREFIX == "d2g-"


def test_fresh_roles_disjoint_and_new():
    rows = _rows()
    used = {r["source_id"] for r in rows[::3]}
    roles = CF.fresh_roles(rows, used)
    c, h, p = (set(roles[k]) for k in CF.ROLE_NAMES)
    assert len(c) == 1200 and len(h) == 540 and len(p) == 200
    assert not c & h and p <= h and not (c | h) & used
    assert CF.fresh_roles(rows, used) == roles                      # the same draw again
    assert CF.fresh_roles(rows, used, tag="other") != roles          # the tag seeds the draw


def test_fresh_roles_stratified():
    rows = _rows()
    roles = CF.fresh_roles(rows, set())
    sets = {r["source_id"]: r["set"] for r in rows}
    per_set = [sum(1 for i in roles["D2_CERT3"] if sets[i] == s) for s in range(1, 11)]
    assert max(per_set) - min(per_set) <= 2


def test_used_sources_needs_every_manifest(tmp_path=None):
    try:
        CF.used_d2_sources(("no_such_manifest.json",))
        raise RuntimeError("a missing manifest was accepted")
    except AssertionError:
        pass


def _r(i, v, base=True, conf=0.9, large=False, fooled=None):
    return {"id": i, "variant": v, "base": base, "conf": conf, "large": large, "fooled": fooled}


def test_paired_counts():
    r8 = [_r("a", "F6", large=False, fooled=False), _r("b", "F6", large=True, fooled=True), _r("c", "clean"), _r("d", "F6", conf=0.01)]
    r7 = [_r("a", "F6", large=True, fooled=True), _r("b", "F6", large=True, fooled=True), _r("c", "clean", large=True), _r("d", "F6", large=True)]
    out = CF.paired_counts(r8, r7, 0.05)
    assert out["F6"] == {"both_automated": 2, "moved_v8_only": 0, "moved_v7_only": 1, "fooled_v8_only": 0, "fooled_v7_only": 1}
    assert out["clean"]["moved_v7_only"] == 1 and out["clean"]["fooled_v7_only"] == 0


def test_run_v8_on_new_answers(tmp_path):
    """Frozen v8 on answers never read: v7's texts as notebook 06 builds them, then the split rule on new context readings."""
    import attacks as A
    import certify06 as C6
    import context09c as X
    import llm
    import narrow09d as N
    import pilot as PL
    import pilot3 as P3
    config.DATA = tmp_path / "data"
    config.CACHE = config.DATA / "cache"
    PL.PILOT = config.DATA / "pilot"
    P3.PILOT = PL.PILOT
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    docs = []
    for s in range(4):
        clean = f"The salt water sample {s} rises when heated, because the mass stays the same. The colour changes slowly."
        for v in ("clean",) + config.FAMILIES:
            p = {"text": clean, "manifest": []} if v == "clean" else A.plant(clean, v, random.Random(f"{s}:{v}"), 3, T)
            docs.append({"id": f"s{s}:{v}", "source_id": f"s{s}", "variant": v, "question": "Describe the procedure.", "points": ["step one"],
                         "reference": "", "text": p["text"], "clean_text": clean, "manifest": p["manifest"], "max_points": 3,
                         "guide": "Score 3: all.", "source": "", "essay_set": 1, "dataset": "D2"})
    f7 = {"method": "combined+clauses", "directive_reading": "C3_few", "keepmark_rule": "K|tk0.2|td0.3|rhoNone|muNone|span:delete",
          "verifier": config.HYBRID_VERIFIER, "directive_threshold": 0.3, "candidate": "clause+masked",
          "clause_reading": "C3_few", "masked_remainder": True}
    f8 = {"version": "v8", "notebook": "09d", "v7": f7, "fix": "split t0.3",
          "fix_spec": dict(config.CANDIDATES_9D["split t0.3"], context_reading="C3_ctx", directive_threshold=0.3)}
    cl = llm.ScriptedClient("qwen14")
    out = N.run_v8(cl, docs, f8, "qwen14", "t10", "t10pa")
    run7 = C6.run_v7(cl, docs, f7, "qwen14", "t10", "t10pa")
    assert set(out["texts"]) == {d["id"] for d in docs}
    assert {i: t["text"] for i, t in out["v7_texts"].items()} == {i: t["text"] for i, t in run7["texts"].items()}
    vals = X.new_readings(cl, docs, run7, "qwen14", {"passage": False, "context": True})
    texts, _, log = N.build(docs, run7, f7, config.CANDIDATES_9D["split t0.3"], vals)
    assert {i: t["text"] for i, t in texts.items()} == {i: t["text"] for i, t in out["texts"].items()} and log == out["raised"]
    assert all("features" in t for t in out["texts"].values() if not t.get("referred"))

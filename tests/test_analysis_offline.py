"""CPU tests for notebook 03h: paired bootstrap, the risk control for any method, SecQuote failure reasons."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import analysis3h as AH  # noqa: E402


def _rows(fooled):
    return [{"source_id": f"s{i % 20}", "fooled": f, "moved": f, "clean_altered": None} for i, f in enumerate(fooled)]


def test_paired_bootstrap():
    a = _rows([False] * 90 + [True] * 10)
    same = AH.paired_bootstrap(a, a, n=200)
    assert same["fooled"]["diff"] == 0.0 and same["fooled"]["lo"] == 0.0 and same["fooled"]["hi"] == 0.0
    b = _rows([False] * 70 + [True] * 30)
    d = AH.paired_bootstrap(a, b, n=200)["fooled"]
    assert d["diff"] == -0.2 and d["lo"] <= d["diff"] <= d["hi"]
    assert AH.paired_bootstrap(a, b, n=200)["clean_altered"]["diff"] is None


def test_risk_control_and_failures():
    rows = [{"automated": True, "moved": i < 3, "weight": 0.1, "conf": 0.5 if i < 3 else 1.0} for i in range(20)]
    r = AH.risk_control(rows)
    assert r["risk_at_full_automation"] == 0.15 and r["automation_at_target"] == 0.85
    sq = [{"cell": "UU", "question_role": "called_for", "J": False, "why": "planted text left"},
          {"cell": "UU", "question_role": "called_for", "J": True, "why": "success"}, {"cell": "MX", "question_role": "called_for", "J": None}]
    assert AH.failure_table(sq) == {"UU:called_for": {"planted text left": 1, "success": 1}}

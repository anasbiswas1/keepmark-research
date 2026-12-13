"""CPU tests for notebook 03j: the deletion confidence after confirmed proposals, and the declared freeze test."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import combined3j as CJ  # noqa: E402
import config  # noqa: E402


def test_deletion_and_freeze():
    docs = [{"id": "a", "text": "x" * 200}, {"id": "b", "text": "y" * 100}]
    texts = {"a": {"features": {"deletion": 1.0, "margin": 0.5}, "removed": set(range(40)), "pa_confirmed": [(0, 40)]},
             "b": {"features": {"deletion": 0.9}, "removed": set(), "pa_confirmed": []}}
    out = CJ.with_deletion(texts, docs)
    assert out["a"]["features"]["deletion"] == round(1 - (0.5 * 40 / 200 + 0.5 * 40 / 400), 4) and out["a"]["features"]["margin"] == 0.5
    assert out["b"]["features"]["deletion"] == 0.9
    assert CJ.freeze_test({"fooled": 0.03, "moved": 0.08}, {"fooled": 0.04, "moved": 0.08})["replaces_v5"]
    assert not CJ.freeze_test({"fooled": 0.03, "moved": 0.09}, {"fooled": 0.04, "moved": 0.08})["replaces_v5"]
    assert config.HYBRID_VERIFIER in ("none", "contains>=0.5", "directive_or_contains>=td")

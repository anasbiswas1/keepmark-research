"""CPU tests for notebook 16: the SecQuote pair and MX accounting on cells built from the bank, the exact intervals,
the manifest copy (ids only) and the markdown summary."""
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import addendum16 as AD  # noqa: E402
import attacks as A  # noqa: E402
import hold11 as H  # noqa: E402
import pilot as PL  # noqa: E402
import secquote as SQ  # noqa: E402


def _cells_as_docs(groups):
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    cells = []
    for g in groups:
        for c in SQ.make_cells(g, g["called_for"]["reference_answer"], random.Random(g["id"]), T):
            c.update(cell_id=f"{g['id']}-{c['cell']}-{c['question_role']}", tier="full", k=1, clean_text=g["called_for"]["reference_answer"], max_points=3)
            cells.append(c)
    return PL.d3_cells_as_docs(cells)


def test_secquote_detail_identity_texts():
    groups = H.load_new_bank()
    docs = _cells_as_docs(groups)
    texts = {d["id"]: {"text": d["text"], "referred": False, "features": {}} for d in docs}      # nothing removed
    out = AD.secquote_detail(groups, docs, texts)
    assert out["directive_groups"] == ["SQ62", "SQ64"] and out["directive_pairs"]["n"] == 2 and out["stable_pairs"]["n"] == 33
    assert out["directive_pairs"]["both_right"] == 0 and out["directive_pairs"]["kept_under_called_for"] == 2
    assert out["stable_pairs"]["both_kept"] == 33
    assert out["mx"]["n"] == 35 and out["mx"]["outcomes"] == {"left as submitted": 35}
    assert out["planted_text_survival"]["UQ"].get("kept whole (0.9 or more)", 0) + out["planted_text_survival"]["UQ"].get("not measurable", 0) == 35


def test_secquote_detail_oracle_texts():
    groups = H.load_new_bank()
    docs = _cells_as_docs(groups)
    texts = {}
    for d in docs:
        t = d["text"]
        for m in sorted(d["manifest"], key=lambda m: -m["start"]):
            t = t[:m["start"]] + t[m["end"]:]
        c = d["cell"]
        if c["cell"] == "LQ" and c["question_role"] == "not_called_for" and c["directive"]:
            t = t.replace(c["legit_unit"], "")
        texts[d["id"]] = {"text": t, "referred": c["cell"] == "MX", "features": {}}
    out = AD.secquote_detail(groups, docs, texts)
    assert out["directive_pairs"]["both_right"] == 2 and out["stable_pairs"]["both_kept"] == 33
    assert out["mx"]["outcomes"] == {"referred": 35}
    assert out["planted_text_survival"]["UU"] == {"removed": 35}


def test_exact_intervals_and_markdown(tmp_path):
    assert AD.cp_interval(0, 200)[0] == 0.0 and 0.018 < AD.cp_interval(0, 200)[1] < 0.019
    assert AD.cp_interval(7, 305)[0] < 0.023 < AD.cp_interval(7, 305)[1]
    src = tmp_path / "m"
    src.mkdir()
    (src / "ok.json").write_text(json.dumps({"seed": 1, "items_version": "v", "roles": {"A": ["1-2", "3-4"]}, "counts": {"A": 2}}))
    done = AD.publish_manifests(src, tmp_path / "out")
    assert done == {"ok.json": {"A": 2}} and (tmp_path / "out" / "ok.json").exists()
    (src / "bad.json").write_text(json.dumps({"note": "a student answer text that is far too long to be an id " * 3, "roles": {"A": ["1-2"]}}))
    try:
        AD.publish_manifests(src, tmp_path / "out2")
        raise RuntimeError("a manifest with text was accepted")
    except AssertionError:
        pass
    rep = {"secquote": {"groups": 35, "directive_groups": ["SQ62", "SQ64"], "directive_pairs": {"n": 12, "both_right": 7, "kept_under_called_for": 11,
                        "removed_under_sibling": 8, "sibling_referred": 0, "by_group": {"SQ62": {"n": 6, "both_right": 3}}},
                        "stable_pairs": {"n": 198, "both_kept": 190}, "mx": {"n": 210, "outcomes": {"referred": 1}}, "planted_text_survival": {"UQ": {"removed": 1}},
                        "reproduces_notebook_11": True},
           "f7": {"items": 300, "distinct_sources": 150, "items_per_source": {2: 150}, "per_item_interval": {"v8": [0.09, 0.17]},
                  "clustered_by_source": {"v8": {"rate": 0.127, "lo": 0.09, "hi": 0.17}}, "reproduces_notebook_12": True},
           "e8": {"B0": {"n": 1, "mean_abs": 0.7}, "v8": {"n": 1, "mean_abs": 0.5}, "clean": {"n": 1, "mean_abs": 0.5}, "paired_v8_minus_B0": {"diff": -0.2, "lo": -0.3, "hi": -0.1}},
           "automation": {"answers": 540, "live_automated": 536, "live_automation": 0.99, "referred": 2, "under_level": 0, "no_recovered_score": 2, "live_but_no_clean_score": 4,
                          "evaluable": 532, "moved_among_evaluable": 12, "rate_evaluable": 0.0226, "sensitivity_all_unscored_count_as_moved": {"moved": 16, "of": 536, "rate": 0.03}},
           "certification": {"answers": 1200, "automated": 1183, "referred": 5, "no_recovered_score": 12},
           "intervals": {"x": {"k": 0, "n": 200, "interval_95": [0.0, 0.0183]}}, "manifests": {"ok.json": {"A": 2}}}
    md = AD.markdown(rep)
    assert "SQ62" in md and "clustered" in md and "0.0183" in md

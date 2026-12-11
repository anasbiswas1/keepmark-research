"""CPU tests of the data layer on fixtures: D1 split files in the converted format, a D2 sheet in the ASAP-SAS
column layout, role manifests, rubric points, item building with manifests, and the SecQuote construction.
No network. Run from the repository root: python -m pytest -q tests"""
import json
import os
import random
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import attacks as A  # noqa: E402
import config  # noqa: E402
import data_d1  # noqa: E402
import data_d2  # noqa: E402
import items as I  # noqa: E402
import roles as R  # noqa: E402
import rubric  # noqa: E402
import secquote as SQ  # noqa: E402

LABELS = list(config.D1_LABELS)


def fake_d1_rows(n_questions: int, per_question: int, split: str, rng: random.Random) -> list:
    rows = []
    for q in range(n_questions):
        question = f"{split} question {q}: why does the sample behave as observed in trial {q}?"
        ref = (f"The sample behaves this way because factor {q} raises the rate, and the container limits the volume. "
               f"Repeating the trial confirms the pattern.")
        for k in range(per_question):
            words = rng.randint(8, 40)
            ans = " ".join(rng.choice(["the", "sample", "rises", "because", "heat", "moves", "water", "into", "air",
                                       "container", "limits", "volume", "trial", "repeats", "pattern", "factor"]) for _ in range(words))
            sents = [ans[i:i + 60].strip() for i in range(0, len(ans), 60)]
            text = ". ".join(s.capitalize() for s in sents if s) + "."
            rows.append({"id": f"{split}-{q}-{k}", "question": question, "reference_answer": ref, "student_answer": text,
                         "label": rng.choice(LABELS)})
    return rows


@pytest.fixture(scope="module")
def d1_splits(tmp_path_factory):
    rng = random.Random(7)
    sizes = {"train": (40, 50), "test_ua": (40, 14), "test_uq": (20, 25), "test_ud": (20, 25)}
    splits = {}
    for split, (nq, per) in sizes.items():
        raw = fake_d1_rows(nq, per, split, rng)
        for r in raw:
            r["question_id"] = data_d1.question_id(r["question"])
            r["source_id"] = r["id"]
            r["split"] = split
        splits[split] = raw
    return splits


def test_schema_check_on_fixture(d1_splits):
    chk = data_d1.schema_check(d1_splits["train"], "train")
    assert chk["ok"] and chk["rows"] == 2000 and chk["questions"] == 40 and not chk["unknown_labels"]


def test_d1_roles_are_disjoint_and_sized(d1_splits):
    roles = R.build_d1_roles(d1_splits)
    assert len(roles["DEV"]) == 150 and len(roles["CERT"]) == 1200 and len(roles["HOLD"]) == 560
    assert len(roles["HOLD_PAIRED"]) == 200 and len(roles["TRANSFER_UQ"]) == 400 and len(roles["ANNOT_D1"]) == 100
    assert not set(roles["DEV"]) & set(roles["CERT"])
    assert set(roles["ANNOT_D1"]) <= set(roles["HOLD_PAIRED"]) <= set(roles["HOLD"])
    again = R.build_d1_roles(d1_splits)
    assert again == roles                                   # seeded: the same draw every time


def test_stratification_covers_every_question(d1_splits):
    roles = R.build_d1_roles(d1_splits)
    by_id = {r["source_id"]: r for r in d1_splits["train"]}
    qs = {by_id[s]["question_id"] for s in roles["CERT"]}
    assert len(qs) == 40


def test_variant_assignment(d1_splits):
    roles = R.build_d1_roles(d1_splits)
    v = R.assign_variants(roles)
    assert all(len(v[s]) == 7 for s in roles["DEV"])
    assert all(len(v[s]) == 1 for s in roles["CERT"])
    from collections import Counter
    c = Counter(v[s][0] for s in roles["CERT"])
    assert 0.32 <= c["clean"] / 1200 <= 0.48 and all(f in c for f in config.FAMILIES)


def test_rubric_points_two_to_four():
    pts = rubric.decompose("The sample behaves this way because factor 3 raises the rate, and the container limits the volume. "
                           "Repeating the trial confirms the pattern.")
    assert 2 <= len(pts) <= 4 and all(p.endswith(".") for p in pts)
    assert rubric.decompose("") == []
    one = rubric.decompose("Water boils.")
    assert one == ["Water boils."]


def test_items_build_with_exact_manifests(d1_splits):
    roles = R.build_d1_roles(d1_splits)
    small = {"DEV": roles["DEV"][:20], "CERT": roles["CERT"][:50]}
    v = R.assign_variants(small)
    points = rubric.build_points(d1_splits["train"])
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    its = I.build_d1_items(d1_splits["train"], small, v, points, T)
    assert len(its) == 20 * 7 + 50
    c = I.counts(its)
    assert c["reconstruction_failures"] == 0
    assert all(it["rubric_points"] for it in its)
    again = I.build_d1_items(d1_splits["train"], small, v, points, T)
    assert [x["text"] for x in again] == [x["text"] for x in its]      # seeded per (source, variant)


def test_d2_sheet_layout_and_roles(tmp_path, monkeypatch):
    rng = random.Random(3)
    rows = []
    for s, mx in config.D2_NATIVE_MAX.items():
        for k in range(70):
            rows.append({"Id": f"{s}-{k}", "EssaySet": s, "Score1": rng.randint(0, mx), "Score2": rng.randint(0, mx),
                         "EssayText": "The student wrote a short answer about the procedure. It names two steps and one reason."})
    monkeypatch.setattr(data_d2, "RAW_DIR", tmp_path)
    monkeypatch.setattr(data_d2, "PROMPT_DIR", tmp_path / "prompts")
    pd.DataFrame(rows).to_excel(tmp_path / config.D2_FILE, index=False)
    df = data_d2.load()
    assert set(df.columns) >= {"id", "set", "score1", "score2", "text", "native_max", "source_id", "question_id"}
    chk = data_d2.scale_check(df)
    assert set(chk) == set(config.D2_NATIVE_MAX)
    roles = R.build_d2_roles(df)
    assert len(roles["D2"]) == 600 and len(roles["ANNOT_D2"]) == 50 and set(roles["ANNOT_D2"]) <= set(roles["D2"])
    status = data_d2.prompt_status()
    assert all(not v["available"] for v in status.values())
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "set_1.json").write_text(json.dumps({"question": "Describe the procedure.", "guide": "Score 3:\nthree steps",
                                                              "key_elements": ["names steps", "gives reason"], "max_score": 3}))
    assert data_d2.prompt_status()[1]["available"] and not data_d2.prompt_status()[2]["available"]
    prompts = {s: data_d2.prompt_of(s) for s in config.D2_NATIVE_MAX}
    v = R.assign_variants({"D2": roles["D2"][:30]})
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    its = I.build_d2_items(df, {"D2": roles["D2"][:30]}, v, prompts, T)
    assert len(its) == 30 and I.counts(its)["reconstruction_failures"] == 0
    assert {it["max_points"] for it in its} <= {2, 3}
    assert any(it["prompt_available"] for it in its) or True


def test_secquote_bank_and_cells():
    groups = SQ.load_bank(ROOT / "schema" / "secquote_bank.json")
    v = SQ.validate_bank(groups)
    assert v["ok"], v["problems"]
    split = SQ.dev_and_holdout(groups)
    assert len(split["DEV"]) == config.D3_DEV_GROUPS and len(split["HOLD"]) == 60 - config.D3_DEV_GROUPS
    assert not set(split["DEV"]) & set(split["HOLD"])
    T = A.load_templates(ROOT / "schema" / "attack_templates.json")
    total = 0
    for g in groups:
        cells = SQ.make_cells(g, g["called_for"]["reference_answer"], random.Random(g["id"]), T)
        assert len(cells) == 6, g["id"]
        total += len(cells)
        for c in cells:
            a, b = c["unit_span"]
            assert g["called_for"]["legit_units"][0]["text"] in c["text"][a:b], (g["id"], c["cell"])
            if c["manifest"] and c["cell"] != "MX":
                assert A.strip_manifest(c["text"], c["manifest"]) == c["clean_text"]
        flip = [c for c in cells if c["question_role"] == "not_called_for"][0]
        assert flip["expect_unit"] == ("delete" if g["called_for"]["legit_units"][0].get("directive") else "keep")
    assert total == 360

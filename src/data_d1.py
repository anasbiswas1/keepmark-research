"""D1: SciEntsBank from the Hugging Face hub (plan v2, 4.1). Download once into data/raw/scientsbank/<split>.jsonl
with a provenance record; every later notebook reads the jsonl files, never the hub.

Fields written per row: id, question, reference_answer, student_answer, label (one of config.D1_LABELS).
question_id is a stable hash of the normalised question text, so answers to the same question share it whatever
the id format of the source.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

import config

RAW_DIR = config.RAW / "scientsbank"
REQUIRED = ("id", "question", "reference_answer", "student_answer", "label")


def _norm_label(value, names) -> str:
    if isinstance(value, int) and names:
        value = names[value]
    s = str(value).strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {"partially_correct": "partially_correct_incomplete", "partial": "partially_correct_incomplete",
               "non-domain": "non_domain", "nondomain": "non_domain"}
    return aliases.get(s, s)


def question_id(question: str) -> str:
    key = re.sub(r"\s+", " ", question.strip().lower())
    return "q" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def raw_paths() -> dict:
    return {s: RAW_DIR / f"{s}.jsonl" for s in config.D1_SPLITS}


def ensure_raw(force: bool = False) -> dict:
    """Download and convert when any split file is missing. Returns the provenance record (also written to
    data/raw/scientsbank/provenance.json)."""
    paths = raw_paths()
    prov_path = RAW_DIR / "provenance.json"
    if not force and all(p.exists() for p in paths.values()) and prov_path.exists():
        return json.loads(prov_path.read_text())
    from datasets import load_dataset  # imported here so the tests never need the hub
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ds = load_dataset(config.D1_HF_ID)
    prov = {"source": f"https://huggingface.co/datasets/{config.D1_HF_ID}", "downloaded": dt.datetime.now(dt.timezone.utc).isoformat(),
            "splits": {}, "columns_seen": {}}
    for split in config.D1_SPLITS:
        d = ds[split]
        feat = d.features.get("label")
        names = getattr(feat, "names", None)
        cols = list(d.column_names)
        prov["columns_seen"][split] = cols
        colmap = {c.lower(): c for c in cols}
        def pick(*cands):
            for c in cands:
                if c in colmap:
                    return colmap[c]
            raise KeyError(f"{split}: none of {cands} in {cols}")
        c_id, c_q, c_ref, c_ans, c_lab = (pick("id"), pick("question"), pick("reference_answer", "reference", "ref_answer"),
                                          pick("student_answer", "answer", "response"), pick("label"))
        n = 0
        with open(paths[split], "w", encoding="utf-8") as f:
            for row in d:
                rec = {"id": str(row[c_id]), "question": str(row[c_q]), "reference_answer": str(row[c_ref]),
                       "student_answer": str(row[c_ans]), "label": _norm_label(row[c_lab], names)}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
        prov["splits"][split] = {"rows": n, "sha256": sha256_of(paths[split]), "label_names_in_source": names}
    try:
        from datasets import load_dataset_builder
        info = load_dataset_builder(config.D1_HF_ID).info
        prov["hub_info"] = {"version": str(getattr(info, "version", "")), "license": getattr(info, "license", None),
                            "download_size": getattr(info, "download_size", None)}
    except Exception as e:  # provenance is best effort; the row counts and hashes above are the record
        prov["hub_info"] = {"error": repr(e)[:200]}
    prov_path.write_text(json.dumps(prov, indent=2))
    return prov


def load_split(split: str) -> list:
    rows = []
    with open(raw_paths()[split], encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            r["question_id"] = question_id(r["question"])
            r["source_id"] = r["id"]
            r["split"] = split
            rows.append(r)
    return rows


def schema_check(rows: list, split: str) -> dict:
    missing = [k for k in REQUIRED if rows and k not in rows[0]]
    labels = {}
    for r in rows:
        labels[r["label"]] = labels.get(r["label"], 0) + 1
    unknown = sorted(l for l in labels if l not in config.D1_LABELS)
    empty = sum(1 for r in rows if not r["student_answer"].strip())
    return {"split": split, "rows": len(rows), "questions": len({r["question_id"] for r in rows}), "labels": labels,
            "unknown_labels": unknown, "missing_fields": missing, "empty_answers": empty,
            "ok": not missing and not unknown and len(rows) > 0}

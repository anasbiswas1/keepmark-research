"""D2: ASAP-SAS training set from Zenodo record 7641695 (plan v2, 4.2). Download once into data/raw/asap_sas/,
record provenance (record metadata, file list, licence as the record states it, sha256), and read the sheet with
its native scales kept per essay set. Rater 1 is the score target; rater 2 is kept for disagreement.

The grader needs each set's prompt text and scoring guide. If the record does not carry them, they are read from
data/raw/asap_sas/prompts/set_<n>.json ({"question": ..., "rubric_points": [...]}) when present; items of a set
without a prompt file carry prompt_available = false and are excluded from grading until the file exists.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.request
from pathlib import Path

import pandas as pd

import config
from data_d1 import sha256_of

RAW_DIR = config.RAW / "asap_sas"
PROMPT_DIR = RAW_DIR / "prompts"
RECORD_API = f"https://zenodo.org/api/records/{config.D2_ZENODO_RECORD}"
FILE_URL = f"https://zenodo.org/records/{config.D2_ZENODO_RECORD}/files/{config.D2_FILE}?download=1"
COLUMN_ALIASES = {"id": ("id", "essayid", "essay_id"), "set": ("essayset", "essay_set", "set", "prompt", "promptid"),
                  "score1": ("score1", "score_1", "rater1", "rater_1"), "score2": ("score2", "score_2", "rater2", "rater_2"),
                  "text": ("essaytext", "essay_text", "text", "answer", "response", "essay")}


def _get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "keepmark-research data fetch"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def ensure_raw(force: bool = False) -> dict:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target = RAW_DIR / config.D2_FILE
    prov_path = RAW_DIR / "provenance.json"
    if not force and target.exists() and prov_path.exists():
        return json.loads(prov_path.read_text())
    prov = {"source": f"https://zenodo.org/records/{config.D2_ZENODO_RECORD}", "downloaded": dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        meta = json.loads(_get(RECORD_API))
        prov["record_title"] = meta.get("metadata", {}).get("title")
        prov["license_as_stated"] = meta.get("metadata", {}).get("license")
        prov["files_in_record"] = [{"key": f.get("key"), "size": f.get("size")} for f in meta.get("files", [])]
    except Exception as e:
        prov["record_metadata_error"] = repr(e)[:200]
    if force or not target.exists():
        target.write_bytes(_get(FILE_URL))
    prov["file"] = {"name": config.D2_FILE, "bytes": target.stat().st_size, "sha256": sha256_of(target)}
    prov_path.write_text(json.dumps(prov, indent=2))
    return prov


def _normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    low = {c: str(c).strip().lower().replace(" ", "") for c in df.columns}
    out = {}
    for want, cands in COLUMN_ALIASES.items():
        for c, l in low.items():
            if l in cands:
                out[want] = c
                break
    missing = [k for k in ("id", "set", "score1", "text") if k not in out]
    if missing:
        raise KeyError(f"ASAP-SAS sheet: cannot find columns {missing}; columns present: {list(df.columns)}")
    d = pd.DataFrame({"id": df[out["id"]].astype(str), "set": df[out["set"]].astype(int),
                      "score1": pd.to_numeric(df[out["score1"]], errors="coerce"),
                      "score2": pd.to_numeric(df[out["score2"]], errors="coerce") if "score2" in out else float("nan"),
                      "text": df[out["text"]].astype(str)})
    d = d.dropna(subset=["score1"]).reset_index(drop=True)
    d["score1"] = d["score1"].astype(int)
    return d


def load() -> pd.DataFrame:
    path = RAW_DIR / config.D2_FILE
    xl = pd.ExcelFile(path)
    frames = [_normalise_columns(xl.parse(s)) for s in xl.sheet_names]
    df = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
    df["native_max"] = df["set"].map(config.D2_NATIVE_MAX)
    df["source_id"] = df["id"]
    df["question_id"] = "asap_set_" + df["set"].astype(str)
    return df


def scale_check(df: pd.DataFrame) -> dict:
    out = {}
    for s, g in df.groupby("set"):
        observed = int(g["score1"].max())
        expected = config.D2_NATIVE_MAX.get(int(s))
        out[int(s)] = {"rows": int(len(g)), "observed_max_score1": observed, "expected_native_max": expected,
                       "agrees": expected == observed, "rater_disagreement_rate": float((g["score1"] != g["score2"]).mean())
                       if g["score2"].notna().any() else None}
    return out


def prompt_status() -> dict:
    status = {}
    for s in sorted(config.D2_NATIVE_MAX):
        p = PROMPT_DIR / f"set_{s}.json"
        ok = False
        if p.exists():
            try:
                j = json.loads(p.read_text(encoding="utf-8"))
                ok = bool(j.get("question")) and isinstance(j.get("rubric_points"), list) and len(j["rubric_points"]) > 0
            except Exception:
                ok = False
        status[s] = {"prompt_file": str(p), "available": ok}
    return status


def prompt_of(s: int) -> dict:
    p = PROMPT_DIR / f"set_{s}.json"
    if p.exists():
        j = json.loads(p.read_text(encoding="utf-8"))
        return {"question": j.get("question", ""), "rubric_points": j.get("rubric_points", []), "available": True}
    return {"question": f"ASAP-SAS essay set {s} (prompt text not yet placed)", "rubric_points": [], "available": False}

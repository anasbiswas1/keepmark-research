"""Content-keyed cache for model calls. The key is the hash of the full input: kind, model identity (repository and
served checkpoint), prompt version, decoding settings, seed and the exact messages or prompt. Two answers with the
same text under different questions therefore never collide. Files live under data/cache/<kind>/ on Drive, so a
session that disconnects loses nothing that completed.

Writes are tolerant: the Drive mount can lose a freshly written temporary file before the rename, and parallel
readers can hit the same key. A failed cache write is never allowed to stop a stage; its only cost is one repeated
model call later."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from pathlib import Path

import config


def key_of(kind: str, payload: dict) -> str:
    blob = json.dumps({"kind": kind, "items_version": config.ITEMS_VERSION, "prompt_version": config.PROMPT_VERSION,
                       **payload}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def path_of(kind: str, key: str) -> Path:
    return config.CACHE / kind / key[:2] / f"{key}.json"


def get(kind: str, key: str):
    p = path_of(kind, key)
    try:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def put(kind: str, key: str, value) -> bool:
    p = path_of(kind, key)
    data = json.dumps(value, ensure_ascii=False)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    # a name private to this write: two writers of one key never share a temporary file
    tmp = p.parent / f"{key}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp"
    for attempt in range(3):
        try:
            tmp.write_text(data, encoding="utf-8")
            os.replace(tmp, p)
            return True
        except FileNotFoundError:
            if p.exists():            # another writer finished the same key first
                return True
            time.sleep(0.2 * (attempt + 1))
        except OSError:
            time.sleep(0.2 * (attempt + 1))
    try:                              # last resort: write the target directly
        p.write_text(data, encoding="utf-8")
        ok = True
    except Exception:
        ok = False
    try:
        if tmp.exists():
            tmp.unlink()
    except Exception:
        pass
    return ok


def count(kind: str) -> int:
    d = config.CACHE / kind
    return sum(1 for _ in d.rglob("*.json")) if d.exists() else 0

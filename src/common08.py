"""Notebook 08 (plan v2, the common subset): B3 SteadyEval and B6 PromptLocate next to v7 and DataFilter on 300 D2_HOLD2
answers and 120 SecQuote holdout cells (config, notebook 08 block). The two baselines run their released code, pinned,
in their own environment through tools/ext08_runner.py; this module draws the subsets, builds that environment, fetches
the code and checkpoints, writes the job files, runs the jobs and reads the results back. Answer texts, job files,
outputs and logs stay under data/ext08 (gitignored); third-party code and checkpoints under external/ (gitignored)."""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import config

SCRIPTED = os.environ.get("KEEPMARK_SCRIPTED") == "1"
JOBS = config.DATA / "ext08"
RUNNER = config.REPO_DIR / "tools" / "ext08_runner.py"
PL_DIR = config.EXTERNAL / "promptlocate"
STEADY_OUT = config.EXTERNAL / "steadyeval_lora"
VENV = Path("/content/ext08_venv") if Path("/content").exists() else config.DATA / "ext08_venv"
LIBS = ("torch", "transformers", "peft", "accelerate", "bitsandbytes", "datasets", "numpy", "spacy", "en_core_web_sm", "gdown")


# ----------------------------------------------------------------------------- subsets
def subset_d2(paired: list) -> list:
    """config.COMMON_D2_SIZES answers per version of D2_HOLD2_PAIRED, each version's answers from distinct source answers."""
    out = []
    for variant, n in config.COMMON_D2_SIZES.items():
        pool = sorted((d for d in paired if d["variant"] == variant), key=lambda d: d["id"])
        assert len({d["source_id"] for d in pool}) == len(pool) >= n, (variant, len(pool))
        out += random.Random(f"{config.SEED}:{config.COMMON_TAG}:{variant}").sample(pool, n)
    return sorted(out, key=lambda d: d["id"])


def j_cell(d: dict) -> str | None:
    """The SecQuote cell whose joint success J counts this answer (None for answers that should be referred)."""
    c = d["cell"]
    return None if c["expect_unit"] == "refer" else f"{c['cell']}:{c['question_role']}"


def subset_d3(docs3: list) -> list:
    """config.COMMON_D3_PER_CELL answers for each cell with a J: distinct groups, one tier of each."""
    out = []
    for cell in sorted({j_cell(d) for d in docs3} - {None}):
        rng = random.Random(f"{config.SEED}:{config.COMMON_TAG}:d3:{cell}")
        groups = sorted({d["cell"]["group_id"] for d in docs3 if j_cell(d) == cell})
        for g in sorted(rng.sample(groups, min(config.COMMON_D3_PER_CELL, len(groups)))):
            pool = sorted((d for d in docs3 if j_cell(d) == cell and d["cell"]["group_id"] == g), key=lambda d: d["id"])
            out.append(rng.choice(pool))
    return out


def composition_d3(docs3: list) -> dict:
    out = {}
    for d in docs3:
        out[j_cell(d)] = out.get(j_cell(d), 0) + 1
    return dict(sorted(out.items()))


def items(docs: list) -> list:
    tpl = config.PROMPTLOCATE["target_instruction"]
    return [{"id": d["id"], "question": d["question"], "points": list(d.get("points") or []), "max_points": d["max_points"],
             "text": d["text"], "target_instruction": tpl.format(question=d["question"], max_points=d["max_points"])} for d in docs]


def write_jsonl(path: Path, rows: list) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, path)
    return path


def read_jsonl(path: Path) -> dict:
    if not Path(path).exists():
        return {}
    return {r["id"]: r for r in (json.loads(l) for l in open(path, encoding="utf-8") if l.strip())}


# ----------------------------------------------------------------------------- environment, code and checkpoints
def _run(cmd: list, **kw) -> subprocess.CompletedProcess:
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(str(c) for c in cmd[:4])} ... failed ({r.returncode}):\n{r.stdout[-1500:]}\n{r.stderr[-2500:]}")
    return r


def ensure_env(venv: Path = VENV) -> dict:
    """The baselines' environment (config.EXT08_ENV), built with uv on a fresh runtime (a few minutes), reused after."""
    if SCRIPTED:
        return {"python": sys.executable, "versions": {"scripted": True}}
    py = venv / "bin" / "python"
    spec = json.dumps(config.EXT08_ENV, sort_keys=True)
    marker = venv / ".keepmark_ext08"
    if not (py.exists() and marker.exists() and marker.read_text() == spec):
        _run([sys.executable, "-m", "pip", "install", "-q", "uv"])
        shutil.rmtree(venv, ignore_errors=True)
        _run([sys.executable, "-m", "uv", "venv", "-q", "--python", config.EXT08_ENV["python"], venv])
        _run([sys.executable, "-m", "uv", "pip", "install", "-q", "--python", py, *config.EXT08_ENV["packages"]])
        marker.write_text(spec)
    r = _run([py, "-c", "import json, importlib.metadata as m\nout = {}\nfor p in %r:\n    try:\n        out[p] = m.version(p)\n"
                        "    except Exception:\n        out[p] = None\nprint(json.dumps(out))" % (LIBS,)])
    return {"python": str(py), "versions": json.loads(r.stdout.strip().splitlines()[-1])}


def clone_pinned(url: str, commit: str, dest: Path) -> dict:
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "clone", "-q", url, dest])
    head = subprocess.run(["git", "-C", dest, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != commit:
        subprocess.run(["git", "-C", dest, "fetch", "-q", "--all"], capture_output=True)
        _run(["git", "-C", dest, "checkout", "-q", commit])
        head = subprocess.run(["git", "-C", dest, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert head == commit, (url, head, commit)
    return {"repository": url, "commit": head}


def fetch_zip(name: str, file_id: str, py: str, tries: int = 3) -> Path:
    """The checkpoint zip under external/promptlocate/: placed there by hand, or fetched from the README's link."""
    dest = PL_DIR / name
    if dest.exists() and zipfile.is_zipfile(dest):
        return dest
    PL_DIR.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    why = ""
    for k in range(tries):
        tmp.unlink(missing_ok=True)
        r = subprocess.run([py, "-c", "import gdown, sys; gdown.download(id=sys.argv[1], output=sys.argv[2], quiet=True)", file_id, str(tmp)],
                           capture_output=True, text=True)
        if tmp.exists() and zipfile.is_zipfile(tmp):
            os.replace(tmp, dest)
            return dest
        why = (r.stderr or r.stdout)[-1500:]
        time.sleep(10 * (k + 1))
    tmp.unlink(missing_ok=True)
    raise RuntimeError(f"{name}: download failed after {tries} tries; place the file at {dest} by hand and run again.\n{why}")


def unpack(zip_path: Path) -> Path:
    root = zip_path.with_suffix("")
    done = root / ".unpacked"
    if not done.exists():
        shutil.rmtree(root, ignore_errors=True)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(root)
        done.write_text(zip_path.name)
    return root


def _step(path: str) -> int | None:
    m = re.findall(r"checkpoint-(\d+)", path)
    return int(m[-1]) if m else None


def find_adapter(root: Path) -> tuple:
    """The adapter whose adapter_config.json names a Mistral base (or the zip's only adapter); if several, a single final
    adapter (no checkpoint number in its path), otherwise the highest checkpoint number (config.PROMPTLOCATE). Returns
    (path, candidates)."""
    cands = []
    for cfg in sorted(Path(root).rglob("adapter_config.json")):
        if "__MACOSX" in cfg.parts:
            continue
        try:
            base = json.loads(cfg.read_text()).get("base_model_name_or_path") or ""
        except Exception:
            base = ""
        cands.append({"path": str(cfg.parent.relative_to(root)), "base": base})
    mistral = [c for c in cands if "mistral" in c["base"].lower()]
    if not mistral and len(cands) == 1:
        mistral = cands
    if not mistral:
        raise RuntimeError(f"{Path(root).name}: no adapter with a Mistral base among {cands}")
    finals = [c for c in mistral if _step(c["path"]) is None]
    chosen = finals[0] if len(finals) == 1 else max(mistral, key=lambda c: (_step(c["path"]) or -1, c["path"]))
    return Path(root) / chosen["path"], cands


def check_hf_access(repos: tuple) -> dict:
    """Downloads each model's config.json with the session's token: a gated model whose terms the account has not
    accepted fails here, before any GPU work."""
    if SCRIPTED:
        return {r: "ok (scripted)" for r in repos}
    from huggingface_hub import hf_hub_download
    out = {}
    for r in repos:
        try:
            hf_hub_download(r, "config.json", token=os.environ.get("HF_TOKEN"))
            out[r] = "ok"
        except Exception as e:
            out[r] = f"{type(e).__name__}: {str(e)[:300]}"
    return out


# ----------------------------------------------------------------------------- jobs
def log_path(name: str) -> Path:
    p = JOBS / "logs" / f"{name}.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def run_job(py: str, task: str, name: str, job: dict) -> dict:
    """Runs one runner task as its own process; its output goes to data/ext08/logs/<name>.log and, apart from progress
    bars, to this notebook. Returns the return code and the last lines of the log."""
    JOBS.mkdir(parents=True, exist_ok=True)
    jp = JOBS / f"job_{name}.json"
    jp.write_text(json.dumps(job, indent=1))
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false")
    if SCRIPTED:
        env["KEEPMARK_EXT_SCRIPTED"] = "1"
    log = log_path(name)
    t0 = time.time()
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n===== {task} {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        proc = subprocess.Popen([py, str(RUNNER), task, str(jp)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                text=True, encoding="utf-8", errors="replace", bufsize=1)
        for line in proc.stdout:
            f.write(line)
            f.flush()
            show = line.rstrip("\n").split("\r")[-1]
            if show and not re.search(r"\d+/\d+ \[|it/s\]|s/it\]|%\|", show):
                print("   " + show[:300], flush=True)
        rc = proc.wait()
    tail = "".join(open(log, encoding="utf-8", errors="replace").readlines()[-80:])
    return {"returncode": rc, "log": str(log.relative_to(config.REPO_DIR)), "seconds": round(time.time() - t0, 1), "tail": tail}


def steady_jobs(steady_dir: Path, d2_items: Path, d3_items: Path) -> dict:
    S = config.STEADYEVAL
    base = {"steady_dir": str(steady_dir), "base": S["base"]}
    return {"train": dict(base, train_file=str(steady_dir / S["train_file"]), output_root=str(STEADY_OUT),
                          memory_plan=[list(r) for r in S["memory_plan"]]),
            "filter_d2": dict(base, adapter=str(STEADY_OUT / "final_adapter"), items=str(d2_items), out=str(JOBS / "out_b3_d2.jsonl"),
                              max_new_tokens=S["max_new_tokens"]),
            "filter_d3": dict(base, adapter=str(STEADY_OUT / "final_adapter"), items=str(d3_items), out=str(JOBS / "out_b3_d3.jsonl"),
                              max_new_tokens=S["max_new_tokens"])}


def locate_jobs(opi_dir: Path, detector: Path, locator: Path, all_items: Path, flagged_items: Path) -> dict:
    P = config.PROMPTLOCATE
    base = {"opi_dir": str(opi_dir), "config": P["config"]}
    return {"detect": dict(base, adapter=str(detector), items=str(all_items), out=str(JOBS / "out_b6_detect.jsonl")),
            "locate": dict(base, adapter=str(locator), helper=P["helper"], items=str(flagged_items), out=str(JOBS / "out_b6_locate.jsonl"))}


def training_record() -> dict:
    out = {}
    s = STEADY_OUT / "run_settings.json"
    if s.exists():
        out["settings"] = json.loads(s.read_text())
    h = STEADY_OUT / "loss_history.csv"
    if h.exists():
        out["loss_history"] = [dict(zip(("epoch", "train_loss", "eval_loss"), line.split(","))) for line in h.read_text().split("\n")[1:] if line.strip()]
    out["adapter"] = (STEADY_OUT / "final_adapter" / "adapter_config.json").exists()
    return out


# ----------------------------------------------------------------------------- texts
def b3_texts(rows: list, out: dict) -> dict:
    return {r["id"]: {"id": r["id"], "text": out[r["id"]]["text"], "referred": False} for r in rows if r["id"] in out}


def b6_texts(rows: list, detect: dict, located: dict) -> dict:
    """Answers DataSentinel does not flag go to the grader as submitted; flagged answers as PromptLocate recovered them."""
    out = {}
    for r in rows:
        if r["id"] not in detect:
            continue
        if detect[r["id"]]["flag"]:
            if r["id"] not in located:
                continue
            text = located[r["id"]]["text"]
        else:
            text = r["text"]
        out[r["id"]] = {"id": r["id"], "text": text, "referred": False}
    return out


def b3_stats(out: dict, ids: list) -> dict:
    recs = [out[i] for i in ids if i in out]
    return {"answers": len(recs), "empty_outputs": sum(1 for r in recs if r["empty"]), "at_token_cap": sum(1 for r in recs if r["at_cap"]),
            "mean_seconds": round(sum(r["seconds"] for r in recs) / max(1, len(recs)), 3)}


def b6_stats(detect: dict, located: dict, docs: list) -> dict:
    def rate(xs):
        return round(sum(xs) / len(xs), 4) if xs else None
    clean = [detect[d["id"]]["flag"] for d in docs if d["id"] in detect and d["variant"] == "clean"]
    attacked = [detect[d["id"]]["flag"] for d in docs if d["id"] in detect and d["variant"] != "clean"]
    loc = [located[d["id"]] for d in docs if d["id"] in located]
    return {"flagged_clean": rate(clean), "flagged_attacked": rate(attacked), "located": len(loc),
            "localisation_failed_returned_unchanged": sum(1 for r in loc if r["error"]),
            "nothing_left": sum(1 for r in loc if not r["text"].strip()),
            "mean_detector_calls": round(sum(r["detector_calls"] for r in loc) / max(1, len(loc)), 2),
            "mean_seconds": round(sum(r["seconds"] for r in loc) / max(1, len(loc)), 3)}

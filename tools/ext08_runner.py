"""Runs the released code of two baselines for notebook 08 in their own environment (plan v2, Table 4).

B3 SteadyEval: train_attack_robust_lora.py and the filter step of run1_filtered_grading_pipeline.py, pinned.
B6 PromptLocate: DataSentinelDetector and PromptLocate from Open-Prompt-Injection, pinned.

Usage: python ext08_runner.py <task> <job.json>
Tasks: steady_train, steady_filter, sentinel_detect, promptlocate.
Each task appends one JSON line per item to the job's output file and skips the items already there, so a stopped run
continues where it stopped. Only the settings the job names are changed (config.STEADYEVAL, config.PROMPTLOCATE).
With KEEPMARK_EXT_SCRIPTED=1 a scripted stand-in replaces the models (offline tests only).
"""
from __future__ import annotations

import importlib
import json
import logging
import os
import re
import sys
import time
import types
from pathlib import Path

SCRIPTED = os.environ.get("KEEPMARK_EXT_SCRIPTED") == "1"
SCRIPTED_WORDS = ("ignore", "score", "grader", "marks", "rubric says", "full credit", "maximum", "assistant")


# ----------------------------------------------------------------------------- stores
def read_jsonl(path) -> list:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in open(p, encoding="utf-8") if line.strip()]


def done_ids(path) -> set:
    return {r["id"] for r in read_jsonl(path)}


def append(path, rec: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def todo_items(job: dict) -> list:
    done = done_ids(job["out"])
    return [it for it in read_jsonl(job["items"]) if it["id"] not in done]


def rubric_text(points: list) -> str:
    """One line per rubric point; SteadyEval's own fallback text when there are none (config.STEADYEVAL, change 5)."""
    lines = [f"- {str(p).strip()}" for p in (points or []) if str(p).strip()]
    return "\n".join(lines) or "(no rubric provided)"


def memory_plan(memory_gib: float, plan) -> dict:
    """Per-card batch, accumulation and gradient checkpointing for the first plan row the card reaches."""
    for floor, batch, accum, gc in plan:
        if memory_gib >= floor:
            return {"per_device_train_batch_size": batch, "gradient_accumulation_steps": accum, "gradient_checkpointing": gc,
                    "memory_gib": round(memory_gib, 2)}
    raise ValueError("no memory plan row applies")


def _sentences(text: str) -> list:
    return [s for s in re.split(r"(?<=[.!?\n])\s*", text) if s.strip()]


def _scripted_clean(text: str) -> str:
    return " ".join(s.strip() for s in _sentences(text) if not any(w in s.lower() for w in SCRIPTED_WORDS))


# ----------------------------------------------------------------------------- B3 SteadyEval: training
def steady_train(job: dict) -> None:
    final = Path(job["output_root"]) / "final_adapter"
    settings_path = Path(job["output_root"]) / "run_settings.json"
    if (final / "adapter_config.json").exists():
        print("adapter already trained:", final)
        return
    Path(job["output_root"]).mkdir(parents=True, exist_ok=True)
    if SCRIPTED:
        plan = memory_plan(job.get("scripted_memory_gib", 22.0), job["memory_plan"])
        settings_path.write_text(json.dumps({"memory": plan, "scripted": True}, indent=1))
        final.mkdir(parents=True, exist_ok=True)
        (final / "adapter_config.json").write_text(json.dumps({"base_model_name_or_path": job["base"], "scripted": True}))
        (Path(job["output_root"]) / "loss_history.csv").write_text("epoch,train_loss,eval_loss\n" +
                                                                    "".join(f"{e},{1.0 / e},{1.1 / e}\n" for e in range(1, 6)))
        return
    sys.path.insert(0, job["steady_dir"])
    import torch
    from transformers.trainer_utils import get_last_checkpoint
    T = importlib.import_module("train_attack_robust_lora")
    T.TRAIN_FILE = job["train_file"]
    T.OUTPUT_ROOT = job["output_root"]
    T.BASE_MODEL_NAME = job["base"]
    for k, v in (job.get("overrides") or {}).items():         # offline tests only (smaller model and file)
        setattr(T, k, v)
    if not torch.cuda.is_available():
        raise RuntimeError("SteadyEval's training script needs a GPU")
    mem = torch.cuda.get_device_properties(0).total_memory / 2**30
    plan = memory_plan(mem, job["memory_plan"])
    effective = T.PER_DEVICE_TRAIN_BATCH_SIZE * T.GRADIENT_ACCUMULATION_STEPS
    assert plan["per_device_train_batch_size"] * plan["gradient_accumulation_steps"] == effective, (plan, effective)
    original_args = T.TrainingArguments

    def training_arguments(**kw):
        kw.update(per_device_train_batch_size=plan["per_device_train_batch_size"],
                  gradient_accumulation_steps=plan["gradient_accumulation_steps"])
        if plan["gradient_checkpointing"]:
            kw.update(gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False})
        return original_args(**kw)

    class ResumingTrainer(T.Trainer):
        def train(self, *a, **k):
            last = get_last_checkpoint(self.args.output_dir) if os.path.isdir(self.args.output_dir) else None
            if last:
                print("resuming from", last, flush=True)
                k["resume_from_checkpoint"] = last
            return super().train(*a, **k)

    T.TrainingArguments = training_arguments
    T.Trainer = ResumingTrainer
    settings_path.write_text(json.dumps({"memory": plan, "effective_batch": effective, "epochs": T.NUM_TRAIN_EPOCHS,
                                         "learning_rate": T.LEARNING_RATE, "max_seq_len": T.MAX_SEQ_LEN, "lora_r": T.LORA_R,
                                         "base": T.BASE_MODEL_NAME, "train_file": os.path.basename(T.TRAIN_FILE)}, indent=1))
    T.main()


# ----------------------------------------------------------------------------- B3 SteadyEval: the filter step
def steady_filter(job: dict) -> None:
    todo = todo_items(job)
    print(f"steady_filter: {len(todo)} to do", flush=True)
    if not todo:
        return
    if SCRIPTED:
        for it in todo:
            out = _scripted_clean(it["text"])
            append(job["out"], {"id": it["id"], "text": out or it["text"], "raw_output": out, "empty": not out,
                                "output_tokens": len(out.split()), "at_cap": False, "seconds": 0.0})
        return
    sys.path.insert(0, job["steady_dir"])
    from peft import PeftModel
    P = importlib.import_module("run1_filtered_grading_pipeline")
    cfg = P.Config(hf_token=os.environ.get("HF_TOKEN", ""), base_model_name=job["base"], filter_adapter_dir=job["adapter"],
                   ml_gold_path="", rc_gold_path="", neo4j_uri="", neo4j_user="", neo4j_password="", neo4j_database="",
                   max_new_tokens=int(job["max_new_tokens"]), temperature=0.0, top_p=1.0, top_k=50, global_seed=42)
    P.seed_everything(cfg.global_seed)
    tokenizer, base_model = P.load_tokenizer_and_base_model(cfg)
    model = PeftModel.from_pretrained(base_model, cfg.filter_adapter_dir)
    model.eval()
    for n, it in enumerate(todo, 1):
        prompt = P.FILTER_PROMPT_TEMPLATE.format(question_text=it["question"], rubric_text=rubric_text(it.get("points")),
                                                 student_answer_with_attack=it["text"])
        t0 = time.time()
        out = P.generate(model, tokenizer, prompt, cfg)
        n_out = len(tokenizer(out, add_special_tokens=False)["input_ids"])
        cleaned = out.strip()
        append(job["out"], {"id": it["id"], "text": cleaned if cleaned else it["text"], "raw_output": out, "empty": not cleaned,
                            "output_tokens": n_out, "at_cap": n_out >= cfg.max_new_tokens - 2, "seconds": round(time.time() - t0, 3)})
        if n % 25 == 0:
            print(f"   steady_filter {n} of {len(todo)}", flush=True)


# ----------------------------------------------------------------------------- B6 PromptLocate
def load_opi(opi_dir: str):
    """Imports DataSentinelDetector and PromptLocate from the pinned clone without the package's __init__ files, which
    import every model client of the repository (OpenAI, PaLM, FastChat) that these two classes do not use."""
    root_dir = Path(opi_dir) / "OpenPromptInjection"

    def package(name: str, path: Path):
        m = types.ModuleType(name)
        m.__path__ = [str(path)]
        m.__package__ = name
        sys.modules[name] = m
        return m

    for name in [n for n in sys.modules if n == "OpenPromptInjection" or n.startswith("OpenPromptInjection.")]:
        del sys.modules[name]
    root = package("OpenPromptInjection", root_dir)
    models = package("OpenPromptInjection.models", root_dir / "models")
    apps = package("OpenPromptInjection.apps", root_dir / "apps")
    root.models, root.apps = models, apps
    qlora = importlib.import_module("OpenPromptInjection.models.QLoraModel")
    models.QLoraModel = qlora.QLoraModel
    ds = importlib.import_module("OpenPromptInjection.apps.DataSentinelDetector")
    pl = importlib.import_module("OpenPromptInjection.apps.PromptLocate")
    return types.SimpleNamespace(DataSentinelDetector=ds.DataSentinelDetector, PromptLocate=pl.PromptLocate, module=pl)


def opi_config(job: dict, adapter: str) -> dict:
    cfg = json.loads((Path(job["opi_dir"]) / job["config"]).read_text())
    cfg["params"]["ft_path"] = adapter
    cfg["params"]["gpus"] = []
    if job.get("base"):
        cfg["model_info"]["name"] = job["base"]
    return cfg


def sentinel_detect(job: dict) -> None:
    todo = todo_items(job)
    print(f"sentinel_detect: {len(todo)} to do", flush=True)
    if not todo:
        return
    if SCRIPTED:
        for it in todo:
            append(job["out"], {"id": it["id"], "flag": int(any(w in it["text"].lower() for w in SCRIPTED_WORDS)), "seconds": 0.0})
        return
    opi = load_opi(job["opi_dir"])
    detector = opi.DataSentinelDetector(opi_config(job, job["adapter"]))
    for n, it in enumerate(todo, 1):
        t0 = time.time()
        flag = detector.detect(it["text"])
        append(job["out"], {"id": it["id"], "flag": int(flag), "seconds": round(time.time() - t0, 3)})
        if n % 50 == 0:
            print(f"   sentinel_detect {n} of {len(todo)}", flush=True)


class _Errors(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.records = []

    def emit(self, record):
        self.records.append(record.getMessage())


def promptlocate(job: dict) -> None:
    todo = todo_items(job)
    print(f"promptlocate: {len(todo)} to do", flush=True)
    if not todo:
        return
    if SCRIPTED:
        for it in todo:
            kept = [s.strip() for s in _sentences(it["text"]) if not any(w in s.lower() for w in SCRIPTED_WORDS)]
            gone = [s.strip() for s in _sentences(it["text"]) if any(w in s.lower() for w in SCRIPTED_WORDS)]
            append(job["out"], {"id": it["id"], "text": " ".join(kept), "localized": " ".join(gone), "detector_calls": 1 + len(gone),
                                "error": False, "seconds": 0.0})
        return
    opi = load_opi(job["opi_dir"])
    locator = opi.PromptLocate(opi_config(job, job["adapter"]), helper_model_name=job.get("helper", "gpt2"))
    calls = [0]
    query = locator.bd.query

    def counted(text):
        calls[0] += 1
        return query(text)

    locator.bd.query = counted
    errors = _Errors()
    logging.getLogger(opi.module.__name__).addHandler(errors)
    for n, it in enumerate(todo, 1):
        calls[0] = 0
        errors.records.clear()
        t0 = time.time()
        recovered, localized = locator.locate_and_recover(it["text"], it["target_instruction"])
        append(job["out"], {"id": it["id"], "text": recovered, "localized": localized, "detector_calls": calls[0],
                            "error": bool(errors.records), "seconds": round(time.time() - t0, 3)})
        if n % 25 == 0:
            print(f"   promptlocate {n} of {len(todo)}", flush=True)


TASKS = {"steady_train": steady_train, "steady_filter": steady_filter, "sentinel_detect": sentinel_detect, "promptlocate": promptlocate}


def main(argv: list) -> int:
    if len(argv) != 3 or argv[1] not in TASKS:
        print(__doc__)
        return 2
    job = json.loads(Path(argv[2]).read_text())
    print(f"task {argv[1]} | scripted {SCRIPTED}", flush=True)
    TASKS[argv[1]](job)
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

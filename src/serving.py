"""vLLM serving for one model at a time (OpenAI-compatible endpoint on a fixed port).

Nothing here names a GPU: 4-bit checkpoints are served in float16, vLLM reads the quantization from the checkpoint
and picks a kernel the card supports, memory is a fraction of the card present, and weights that do not fit are
kept in CPU memory. A model without a 4-bit checkpoint (DataFilter) is quantised in flight on cards below its
small_card_gib. gpu_info() and kernel_lines() record which card, kernel and offload produced each output.
"""
from __future__ import annotations

import math
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import config

FALLBACK_QUANTIZATION = "gptq"   # vLLM's plain GPTQ kernel: tried only if the automatic choice fails to start


def port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex(("127.0.0.1", port)) == 0


def gpu_info() -> dict:
    try:
        import torch
        if not torch.cuda.is_available():
            return {"gpu": None}
        p = torch.cuda.get_device_properties(0)
        return {"gpu": torch.cuda.get_device_name(0), "capability": f"{p.major}.{p.minor}",
                "memory_gib": round(p.total_memory / 2**30, 2)}
    except Exception as e:
        return {"gpu": None, "why": type(e).__name__}


def offload_gib(key: str, memory_gib: float | None = None) -> int:
    """GiB of weights kept in CPU memory: what the weights, one full-length sequence and the overhead need beyond
    the card's fraction, rounded up; 0 on any card that holds them."""
    c = config.MODELS[key]
    mem = memory_gib if memory_gib is not None else gpu_info().get("memory_gib")
    if not mem:
        return 0
    weights = c["weights_gib"]
    if c.get("small_card_quantization") and mem < c.get("small_card_gib", 0):
        weights = weights / 3.2                     # 4-bit in flight
    need = weights + config.SERVE["max_len"] * c["kv_bytes_per_token"] / 2**30 + config.SERVE["overhead_gib"]
    return max(0, math.ceil(need - config.SERVE["frac"] * mem))


def command(key: str, quantization: str | None = None, memory_gib: float | None = None) -> list:
    c = config.MODELS[key]
    mem = memory_gib if memory_gib is not None else gpu_info().get("memory_gib")
    cmd = [sys.executable, "-m", "vllm.entrypoints.openai.api_server", "--model", c["model"],
           "--served-model-name", "served", "--port", str(config.SERVE["port"]),
           "--gpu-memory-utilization", str(config.SERVE["frac"]), "--max-model-len", str(config.SERVE["max_len"]),
           "--seed", "0", "--dtype", config.DTYPE]
    q = quantization or config.QUANTIZATION
    if c.get("small_card_quantization") and mem and mem < c.get("small_card_gib", 0) and not q:
        q = c["small_card_quantization"]
        if q == "bitsandbytes":
            cmd += ["--load-format", "bitsandbytes"]
    if q:
        cmd += ["--quantization", q]
    off = offload_gib(key, memory_gib)
    if off:
        cmd += ["--cpu-offload-gb", str(off), "--enforce-eager"]
    return cmd


def _tail(log: Path, n: int = 60) -> str:
    return "".join(open(log, errors="replace").readlines()[-n:]) if log.exists() else "(no log)"


def _launch(key: str, log: Path, quantization: str | None, timeout: int) -> subprocess.Popen:
    cmd = command(key, quantization)
    print("launching:", " ".join(cmd), flush=True)
    env = dict(os.environ)
    env.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    proc = subprocess.Popen(cmd, stdout=open(log, "w"), stderr=subprocess.STDOUT, env=env)
    proc.quantization_forced = quantization
    proc.offload_gib = offload_gib(key)
    proc.model_key = key
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            raise RuntimeError(f"{key}: vLLM exited early (code {proc.returncode})\n{_tail(log)}")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{config.SERVE['port']}/v1/models", timeout=3) as r:
                if r.status == 200:
                    print(f"{key}: up after {time.time() - t0:.0f} s")
                    return proc
        except Exception:
            time.sleep(5)
    proc.kill()
    raise RuntimeError(f"{key}: vLLM did not come up in {timeout} s\n{_tail(log)}")


def start(key: str, log_dir: str = "/content", timeout: int = 1800) -> subprocess.Popen | None:
    """Starts the server for one model with the kernel vLLM chooses for this card; if that fails to start, tries
    once more with the plain GPTQ kernel for GPTQ checkpoints. Returns None when a server is already up."""
    log = Path(log_dir) / f"vllm_{key}.log"
    if port_open(config.SERVE["port"]):
        print(f"server already on port {config.SERVE['port']}")
        return None
    attempts = [None]
    if not config.QUANTIZATION and "gptq" in config.MODELS[key]["model"].lower():
        attempts.append(FALLBACK_QUANTIZATION)
    for k, q in enumerate(attempts):
        try:
            return _launch(key, log, q, timeout)
        except RuntimeError as e:
            if k + 1 == len(attempts) or "exited early" not in str(e):
                raise
            shutil.copy(log, log.with_name(f"vllm_{key}_automatic.log"))
            print(f"the automatic kernel choice did not start; last lines:\n{_tail(log, 15)}\n"
                  f"retrying with --quantization {FALLBACK_QUANTIZATION}", flush=True)


def stop(proc: subprocess.Popen | None):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
    subprocess.run(["pkill", "-f", f"api_server.*--port {config.SERVE['port']}"], capture_output=True)
    t0 = time.time()
    while port_open(config.SERVE["port"]) and time.time() - t0 < 60:
        time.sleep(2)


def kernel_lines(log_path: str, limit: int = 6) -> list:
    text = Path(log_path).read_text(errors="replace") if Path(log_path).exists() else ""
    keep = []
    for line in text.splitlines():
        low = line.lower()
        if "initializing a v1 llm engine" in low:
            continue
        if ("using" in low and "kernel" in low) or "offload" in low or "quantization" in low:
            msg = line.split("] ", 1)[-1].strip()[:240]
            if msg not in keep:
                keep.append(msg)
    return keep[:limit]


def nvidia_smi() -> str:
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader"],
                           capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else "nvidia-smi unavailable"
    except FileNotFoundError:
        return "nvidia-smi unavailable"

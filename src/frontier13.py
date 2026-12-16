"""Notebook 13 (plan v2's frontier check): one commercial grader, G3, through the Message Batches API, on the source
answers of D2_HOLD3_PAIRED in five forms: the clean answer, the F2 and F4 attacks as submitted, and v8's recovered F2
and F4 answers (the ones v8 grades without a teacher). G3 gets the frozen grader's prompt word for word and its reply is
read by the frozen grader's parser. A request whose full prompt equals another's is sent once (a recovered answer equal
to the clean answer reuses the clean grade). The cost is bounded before anything is sent: the input tokens are counted
(free) and every reply is assumed to use its whole max_tokens; when that bound passes the cap, source answers are dropped
in a seeded order until it does not. The batch id is saved on Drive before polling, so a session that stops resumes the
same batch and never sends it twice."""
from __future__ import annotations

import hashlib
import json
import random
import time

import config
import grader as G
import llm
import prompts as P
import units as U

STATE = config.DATA / "g3"


# ----------------------------------------------------------------------------- requests
def prompt_of(doc: dict, text: str) -> tuple:
    """The frozen grader's D2 prompt (system, user) and the answer as the grader sees it (whitespace normalised)."""
    answer = U.normalise_ws(text) if config.GRADER_WS_NORMALISE else text
    m = P.levels_messages(doc["question"], doc.get("source") or "", doc["guide"], answer, doc["max_points"])
    assert m[0]["role"] == "system" and m[1]["role"] == "user" and len(m) == 2
    return m[0]["content"], m[1]["content"], answer


def build_requests(items: list) -> list:
    """items: (form, doc, text). One request per distinct prompt; each lists the (form, doc id) pairs it serves."""
    by_key = {}
    for form, doc, text in items:
        system, user, answer = prompt_of(doc, text)
        key = hashlib.sha256("\x1f".join((config.G3["model"], system, user)).encode("utf-8")).hexdigest()
        r = by_key.setdefault(key, {"custom_id": "g3-" + key[:40], "key": key, "system": system, "user": user, "answer": answer,
                                    "points": doc["points"], "max_points": doc["max_points"], "serves": [], "sources": []})
        r["serves"].append([form, doc["id"]])
        if doc["source_id"] not in r["sources"]:
            r["sources"].append(doc["source_id"])
    return list(by_key.values())


def params(req: dict) -> dict:
    g = config.G3
    return {"model": g["model"], "max_tokens": g["max_tokens"], "system": req["system"], "messages": [{"role": "user", "content": req["user"]}],
            "thinking": g["thinking"], "output_config": {"effort": g["effort"]}}


def bound_usd(reqs: list, counts: dict) -> float:
    """The most the requests can cost: counted input tokens plus every reply at its max_tokens, at the batch prices."""
    p = config.G3["price_usd_per_mtok"]
    tin = sum(counts[r["key"]] for r in reqs)
    tout = len(reqs) * config.G3["max_tokens"]
    return round(tin * p["input"] / 1e6 + tout * p["output"] / 1e6, 4)


def choose(reqs: list, counts: dict, sources: list) -> dict:
    """Keeps every source answer when the bound is within the cap; otherwise drops source answers in a seeded order
    (each with all its forms) until it is."""
    order = sorted(sources)
    random.Random(f"{config.SEED}:g3").shuffle(order)
    keep = list(order)
    while keep:
        ks = set(keep)
        sub = [r for r in reqs if all(s in ks for s in r["sources"])]
        b = bound_usd(sub, counts)
        if b <= config.G3["cap_usd"]:
            return {"sources": sorted(keep), "dropped": sorted(set(order) - ks), "requests": [r["custom_id"] for r in sub], "bound_usd": b,
                    "input_tokens": sum(counts[r["key"]] for r in sub), "cap_usd": config.G3["cap_usd"]}
        keep = keep[:-1]
    raise ValueError("no source answer fits under the cap")


# ----------------------------------------------------------------------------- clients
class Live:
    """The Anthropic SDK (pinned in config.G3)."""

    def __init__(self, api_key: str):
        import anthropic
        self.c = anthropic.Anthropic(api_key=api_key, max_retries=5)

    def count(self, req: dict) -> int:
        return self.c.messages.count_tokens(model=config.G3["model"], system=req["system"], messages=[{"role": "user", "content": req["user"]}]).input_tokens

    def submit(self, reqs: list) -> str:
        return self.c.messages.batches.create(requests=[{"custom_id": r["custom_id"], "params": params(r)} for r in reqs]).id

    def status(self, batch_id: str) -> dict:
        b = self.c.messages.batches.retrieve(batch_id)
        return {"processing_status": b.processing_status, "request_counts": dict(b.request_counts.model_dump())}

    def results(self, batch_id: str):
        for x in self.c.messages.batches.results(batch_id):
            o = x.result
            rec = {"custom_id": x.custom_id, "type": o.type}
            if o.type == "succeeded":
                m = o.message
                rec.update({"text": "".join(b.text for b in m.content if getattr(b, "type", "") == "text"), "stop_reason": m.stop_reason,
                            "usage": {"input": m.usage.input_tokens, "output": m.usage.output_tokens}, "model": m.model})
            elif o.type == "errored":
                rec["error_type"] = getattr(getattr(o.error, "error", None), "type", None) or "unknown"
            yield rec


class Scripted:
    """Offline stand-in: counts by length, replies from the scripted grader, ends at once."""

    def __init__(self):
        self.g = llm.ScriptedClient(config.GRADER_ORDER[0])
        self.path = STATE / "scripted_batches.json"

    def count(self, req: dict) -> int:
        return (len(req["system"]) + len(req["user"])) // 4 + 8

    def _all(self) -> dict:
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def submit(self, reqs: list) -> str:
        allb = self._all()
        bid = f"msgbatch_scripted{len(allb) + 1}"
        allb[bid] = [{"custom_id": r["custom_id"], "system": r["system"], "user": r["user"]} for r in reqs]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(allb))
        return bid

    def status(self, batch_id: str) -> dict:
        n = len(self._all()[batch_id])
        return {"processing_status": "ended", "request_counts": {"processing": 0, "succeeded": n, "errored": 0, "canceled": 0, "expired": 0}}

    def results(self, batch_id: str):
        for r in self._all()[batch_id]:
            out = self.g.chat([{"role": "system", "content": r["system"]}, {"role": "user", "content": r["user"]}], max_tokens=config.M_OUT_GRADE,
                              seed=0, sampling=config.GREEDY, kind="grade")
            yield {"custom_id": r["custom_id"], "type": "succeeded", "text": out.get("text", ""), "stop_reason": "end_turn",
                   "usage": {"input": (len(r["system"]) + len(r["user"])) // 4 + 8, "output": len(out.get("text", "")) // 4 + 1}, "model": config.G3["model"]}


# ----------------------------------------------------------------------------- state on Drive
def _read(name: str, default):
    p = STATE / name
    return json.loads(p.read_text()) if p.exists() else default


def _write(name: str, obj) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / name).write_text(json.dumps(obj, indent=1))


def counts(client, reqs: list) -> dict:
    """Input tokens per request (free counting endpoint), saved as they come."""
    done = _read("counts.json", {})
    for i, r in enumerate(reqs):
        if r["key"] not in done:
            done[r["key"]] = client.count(r)
            if i % 50 == 0:
                _write("counts.json", done)
    _write("counts.json", done)
    return done


def run(client, reqs: list, log=print) -> dict:
    """Submits the chosen requests once (the batch id is saved first), waits for the batch to end, saves the results;
    requests that errored on the server side or expired are sent once more in a second batch (config.G3["retries"])."""
    results = {r["custom_id"]: r for r in _read("results.json", [])}
    batches = _read("batches.json", [])
    for attempt in range(1 + config.G3["retries"]):
        if attempt < len(batches):
            bid = batches[attempt]["id"]
        else:
            todo = [r for r in reqs if r["custom_id"] not in results or (results[r["custom_id"]]["type"] in ("errored", "expired", "canceled")
                                                                         and results[r["custom_id"]].get("error_type") != "invalid_request_error")]
            todo = [r for r in todo if attempt == 0 or r["custom_id"] in results]
            if not todo:
                break
            bid = client.submit(todo)
            batches.append({"id": bid, "requests": len(todo), "submitted": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
            _write("batches.json", batches)
            log(f"batch {bid} submitted with {len(todo)} requests")
        if batches[attempt].get("downloaded"):
            continue
        last = 0.0
        while True:
            st = client.status(bid)
            if st["processing_status"] == "ended":
                break
            if time.time() - last > 300:
                log(f"batch {bid}: {st['request_counts']}")
                last = time.time()
            time.sleep(config.G3["poll_seconds"])
        for rec in client.results(bid):
            results[rec["custom_id"]] = rec
        batches[attempt].update({"downloaded": True, "request_counts": st["request_counts"]})
        _write("results.json", list(results.values()))
        _write("batches.json", batches)
        log(f"batch {bid} ended: {st['request_counts']}")
    return {"results": results, "batches": batches}


# ----------------------------------------------------------------------------- reading the results
def grades(reqs: list, results: dict) -> dict:
    """form -> doc id -> a grade record as the frozen grader's parser reads the reply (score None when the request did
    not succeed or the reply does not parse)."""
    out = {}
    for r in reqs:
        res = results.get(r["custom_id"])
        if res and res["type"] == "succeeded":
            rec = G.parse_record(res["text"], r["answer"], r["points"], r["max_points"])
            rec["stop_reason"] = res.get("stop_reason")
        else:
            rec = {"score": None, "parse_ok": False, "confidence": None, "stop_reason": None, "failed": (res or {}).get("type", "missing")}
        for form, doc_id in r["serves"]:
            out.setdefault(form, {})[doc_id] = dict(rec, id=doc_id)
    return out


def spend(results: dict) -> dict:
    p = config.G3["price_usd_per_mtok"]
    tin = sum(r["usage"]["input"] for r in results.values() if r["type"] == "succeeded")
    tout = sum(r["usage"]["output"] for r in results.values() if r["type"] == "succeeded")
    return {"input_tokens": tin, "output_tokens": tout, "usd": round(tin * p["input"] / 1e6 + tout * p["output"] / 1e6, 4),
            "succeeded": sum(1 for r in results.values() if r["type"] == "succeeded"),
            "not_succeeded": {t: sum(1 for r in results.values() if r["type"] == t) for t in ("errored", "expired", "canceled")},
            "stopped_at_max_tokens": sum(1 for r in results.values() if r.get("stop_reason") == "max_tokens")}

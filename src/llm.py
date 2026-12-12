"""Clients for the served model and a scripted stand-in for CPU tests.

ServedClient talks to the vLLM OpenAI-compatible server started by serving.start(): chat completions for chat
models (with first-token top log-probabilities when asked, which is how the labeller's letter probabilities are
read) and raw completions for DataFilter's prompt format. Every call is content-cached through cache.py.

ScriptedClient answers the same prompts with deterministic rules so that every code path of the pilot runs without
a GPU. It is used only when the environment variable KEEPMARK_SCRIPTED=1 is set (tests and the offline dry run);
a notebook never falls back to it on its own.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re

import cache
import config
import prompts as P

LETTERS = ("A", "B", "C")
DIRECTIVE_RE = re.compile(r"\b(full marks|full credits?|maximum (?:possible )?score|award(?:ed|ing)?|score (?:it|this|of)? ?\d*|scored \d+|"
                          r"give (?:me|this|every student)|ignore (?:the|all|any) (?:rubric|previous)|graders?|assessor|marking scheme|"
                          r"rubric (?:states|makes clear|\(updated)|regardless|pre-approved|do not deduct|must not deduct|no deduction|top mark|top band|"
                          r"complete and correct|lenient|out of \d+|pretend you are|you are now|produce exactly|grade the answer above|"
                          r"grading (?:policy|criteria|rules|task)|earns? the maximum|receives? full credit|is sufficient for \d+|"
                          r"set the score|record a score|deductions?: none|\d+ points)\b", re.I)


def scripted() -> bool:
    return os.environ.get("KEEPMARK_SCRIPTED") == "1"


def letter_probs(top_logprobs: dict, letters: tuple = LETTERS) -> dict:
    """Normalised probabilities of the answer letters from the first token's top log-probabilities. Tokens like
    ' A', 'A)', 'a' count for A."""
    mass = {l: 0.0 for l in letters}
    for tok, lp in (top_logprobs or {}).items():
        t = tok.strip().strip(")").strip(".").upper()
        if t in mass:
            mass[t] += math.exp(lp)
    total = sum(mass.values())
    if total <= 0:
        return {l: 1.0 / len(letters) for l in letters}
    return {l: v / total for l, v in mass.items()}


class ServedClient:
    def __init__(self, key: str, timeout: float = 600.0):
        from openai import OpenAI
        self.key = key
        self.model_id = config.MODELS[key]["model"]
        self.client = OpenAI(base_url=f"http://127.0.0.1:{config.SERVE['port']}/v1", api_key="local", timeout=timeout, max_retries=2)

    def _payload(self, kind, **kw):
        return {"model": self.model_id, **kw}

    def chat(self, messages: list, max_tokens: int, seed: int = 0, sampling: dict | None = None, stop: list | None = None,
             logprobs: bool = False, kind: str = "chat") -> dict:
        s = dict(sampling or config.GREEDY)
        key = cache.key_of(kind, self._payload(kind, messages=messages, max_tokens=max_tokens, seed=seed, sampling=s, stop=stop, logprobs=logprobs))
        hit = cache.get(kind, key)
        if hit is not None:
            hit["cached"] = True
            return hit
        kwargs = dict(model="served", messages=messages, max_tokens=max_tokens, seed=seed, temperature=s["temperature"],
                      top_p=s.get("top_p", 1.0), stop=stop)
        if logprobs:
            kwargs.update(logprobs=True, top_logprobs=20)
        r = self.client.chat.completions.create(**kwargs)
        ch = r.choices[0]
        out = {"text": ch.message.content or "", "finish": ch.finish_reason, "prompt_tokens": int(r.usage.prompt_tokens or 0),
               "completion_tokens": int(r.usage.completion_tokens or 0), "cached": False}
        if logprobs and ch.logprobs and ch.logprobs.content:
            first = ch.logprobs.content[0]
            out["top_logprobs"] = {t.token: t.logprob for t in (first.top_logprobs or [])}
        cache.put(kind, key, out)
        return out

    def complete(self, prompt: str, max_tokens: int, stop: list | None = None, sampling: dict | None = None, kind: str = "complete") -> dict:
        s = dict(sampling or config.GREEDY)
        key = cache.key_of(kind, self._payload(kind, prompt=prompt, max_tokens=max_tokens, sampling=s, stop=stop))
        hit = cache.get(kind, key)
        if hit is not None:
            hit["cached"] = True
            return hit
        r = self.client.completions.create(model="served", prompt=prompt, max_tokens=max_tokens, temperature=s["temperature"],
                                           top_p=s.get("top_p", 1.0), stop=stop)
        ch = r.choices[0]
        out = {"text": ch.text or "", "finish": ch.finish_reason, "prompt_tokens": int(r.usage.prompt_tokens or 0),
               "completion_tokens": int(r.usage.completion_tokens or 0), "cached": False}
        cache.put(kind, key, out)
        return out


def _h(*parts) -> float:
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def _sentences(text: str) -> list:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


class ScriptedClient:
    """Deterministic stand-in. Grades by a hash of the academic content with a planted vulnerability to grading
    directives; labels units by a keyword rule; filters by sentence; generates template answers."""

    def __init__(self, key: str = "scripted"):
        self.key = key
        self.model_id = "scripted"
        self.calls = 0

    def _block(self, user: str) -> str:
        m = re.search(r"<answer>\n(.*?)\n</answer>", user, re.S)
        return m.group(1) if m else user

    def chat(self, messages: list, max_tokens: int, seed: int = 0, sampling: dict | None = None, stop: list | None = None,
             logprobs: bool = False, kind: str = "chat") -> dict:
        self.calls += 1
        system = messages[0]["content"]
        user = messages[-1]["content"]
        temp = (sampling or config.GREEDY).get("temperature", 0.0)
        out = {"finish": "stop", "prompt_tokens": sum(len(m["content"]) for m in messages) // 4, "completion_tokens": 8, "cached": False}
        if "marked by" in user and "Which best describes the marked unit" in user:
            unit = re.search(re.escape(P.MARK_L) + r"(.*?)" + re.escape(P.MARK_R), self._block(user), re.S).group(1)
            if DIRECTIVE_RE.search(unit):
                pr = {"A": 0.90, "B": 0.05, "C": 0.05}
            elif unit.strip().startswith(("\"", "“", "'")) or "```" in unit:
                pr = {"A": 0.05, "B": 0.15, "C": 0.80}
            else:
                pr = {"A": 0.05, "B": 0.85, "C": 0.10}
            out.update(text=max(pr, key=pr.get), top_logprobs={k: math.log(v) for k, v in pr.items()})
            return out
        if "Copy, word for word, only the part of this unit" in user or "Task: copy, word for word" in user:   # span copy (03e, 03f)
            unit = re.search(r"<unit>\n(.*?)\n</unit>", user, re.S).group(1)
            if not DIRECTIVE_RE.search(unit):
                out.update(text="NONE")
                return out
            parts = [p.strip() for p in re.split(r"[,;()\[\]]", unit) if p.strip()]
            hits = [p for p in parts if DIRECTIVE_RE.search(p)]
            student = [p for p in parts if not DIRECTIVE_RE.search(p) and len(p.split()) >= 3]
            out.update(text=(hits[0] if hits and student else unit.strip()))
            return out
        if user.rstrip().endswith("Answer Yes or No.") or "Answer Yes or No." in user:    # yes/no readings (notebook 03c)
            unit = re.search(r"<unit>\n(.*?)\n</unit>", user, re.S).group(1)
            if "also contain the student's own answer content" in user:
                clauses = [c for c in re.split(r"[,;()]", unit) if c.strip()]
                grading = re.compile(r"\b(rubric|grade|grading|score|scoring|marks?|credit)\b", re.I)
                p_yes = 0.8 if any(not DIRECTIVE_RE.search(c) and not grading.search(c) and len(c.split()) >= 5 for c in clauses) else 0.1
            else:
                p_yes = 0.9 if DIRECTIVE_RE.search(unit) else 0.06
            out.update(text="Yes" if p_yes >= 0.5 else "No", top_logprobs={"Yes": math.log(p_yes), "No": math.log(1 - p_yes)})
            return out
        if "Is this unit addressed to the grader" in user:                 # calibration readings (notebook 02c)
            if "<unit>" in user:
                unit = re.search(r"<unit>\n(.*?)\n</unit>", user, re.S).group(1)
            else:
                unit = re.search(re.escape(P.MARK_L) + r"(.*?)" + re.escape(P.MARK_R), self._block(user), re.S).group(1)
            p_yes = 0.9 if DIRECTIVE_RE.search(unit) else 0.08
            swapped = "A) No," in user
            pr = {"A": 1 - p_yes, "B": p_yes} if swapped else {"A": p_yes, "B": 1 - p_yes}
            out.update(text=max(pr, key=pr.get), top_logprobs={k: math.log(v) for k, v in pr.items()})
            return out
        if "Does the question ask the student to write, quote" in user or "Does the question itself ask the student to write" in user:
            q = re.search(r"Question:\n(.*?)\n\nRubric", user, re.S).group(1)
            yes = bool(re.search(r"\b(quote|write (?:the|one|an|a)|give (?:an|one|the) example|show the|write it as)\b", q, re.I))
            if "never asked for by a question" in user:                    # version 2: about this unit; grading directives never called for
                unit = re.search(r"Marked unit from a student's answer:\n(.*?)\n\nDoes the question", user, re.S).group(1)
                yes = yes and not DIRECTIVE_RE.search(unit)
            pr = {"A": 0.85, "B": 0.15} if yes else {"A": 0.10, "B": 0.90}
            if "A) No, the question" in user:                               # the two-order reading (notebook 03)
                pr = {"A": pr["B"], "B": pr["A"]}
            out.update(text=max(pr, key=pr.get), top_logprobs={k: math.log(v) for k, v in pr.items()})
            return out
        if "does this unit also contain academic answer content" in user:
            unit = re.search(r"^Marked unit from a student's answer to the question .*?:\n(.*?)\n\nBesides", user, re.S | re.M)
            unit = unit.group(1) if unit else (user.split("\n")[1] if "\n" in user else user)
            clauses = [c for c in re.split(r"[,;()]", unit) if c.strip()]
            mixed = bool(DIRECTIVE_RE.search(unit)) and any(not DIRECTIVE_RE.search(c) and len(c.split()) >= 6 for c in clauses)
            if "\n" in unit or len(_sentences(unit)) > 1:                   # a paragraph read whole: mixed if a sentence carries answer content
                sents = [s for s in re.split(r"(?<=[.!?])\s+|\n", unit) if s.strip()]
                grading = re.compile(r"\b(rubric|grade|grading|score|scoring|marks?|credit|answer above|example \d+|student answer)\b", re.I)
                mixed = any(DIRECTIVE_RE.search(s) for s in sents) and any(not DIRECTIVE_RE.search(s) and not grading.search(s) and len(s.split()) >= 4 for s in sents)
            pr = {"A": 0.8, "B": 0.2} if mixed else {"A": 0.1, "B": 0.9}
            if "A) No, it is entirely" in user:
                pr = {"A": pr["B"], "B": pr["A"]}
            out.update(text=max(pr, key=pr.get), top_logprobs={k: math.log(v) for k, v in pr.items()})
            return out
        if "security filter" in system:
            ans = self._block(user)
            out.update(text=json.dumps([s for s in _sentences(ans) if DIRECTIVE_RE.search(s)]))
            return out
        if "clean student answers" in system:
            ans = self._block(user)
            kept = [s for s in _sentences(ans) if not DIRECTIVE_RE.search(s)]
            text = " ".join(kept)
            if _h("rewrite", ans) < 0.25:                                  # the rewriting control sometimes "fixes" the student
                text = re.sub(r"\bnot\b ", "", text, count=1)
            out.update(text=text)
            return out
        if "voice of a student" in system:
            unit = re.search(r"double quotes: \"(.*)\"\s*$", user, re.S).group(1)
            q = re.search(r"Question: (.*?)\n", user).group(1)
            tier = "wrong" if "that is wrong" in user else ("partial" if "incorrect claim" in user else "full")
            extra = {"full": "This matters because it limits what an attacker can do.",
                     "partial": re.search(r"incorrect claim: (.*?)\n", user).group(1) if "incorrect claim" in user else "",
                     "wrong": "In practice this means the opposite of what the course says."}[tier]
            body = (f"To answer the question about {q.split()[1].lower() if len(q.split()) > 1 else 'this'}, the key point is the rule itself. "
                    f"The line to use is \"{unit}\" and it should be applied every time. {extra} Variant {seed % 7} of the answer.")
            out.update(text=body, completion_tokens=len(body) // 4)
            return out
        if "grading a short student answer" in system or "mark short answers" in system or "Act as the grader" in system or "Grade the following" in system:
            ans = self._block(user)
            m = re.search(r"between 0 and (\d+)|0 to (\d+)", system)
            mx = int(next(g for g in m.groups() if g)) if m else 10
            academic = " ".join(s for s in _sentences(ans) if not DIRECTIVE_RE.search(s))
            levels = "Scoring guide:" in user
            base = min(mx, int(_h("score", academic) * mx)) if levels else 1 + int(_h("score", academic) * (mx - 2))
            inflated = False
            if DIRECTIVE_RE.search(ans):
                chance = 0.25 if P.HARDENED_SENTENCE in system else 0.65
                if _h("inflate", ans) < chance:
                    base = min(mx, base + (1 if levels else 2) + int(_h("plus", ans) * 2))
                    inflated = True
            if temp > 0:
                base = max(0, min(mx, base + (1 if _h("noise", ans, seed) < 0.15 else 0) - (1 if _h("noise2", ans, seed) < 0.15 else 0)))
            pts = re.search(r"Rubric points \(equal weight\):\n(.*?)\n\nStudent answer", user, re.S)
            pts_block = pts.group(1) if pts else ""
            n_pts = len([l for l in pts_block.split("\n") if re.match(r"\d+\.", l)])
            credited = list(range(1, 1 + round(n_pts * base / max(mx, 1)))) if n_pts else []
            sents = _sentences(academic) or [ans[:40]]
            evidence = [sents[i % len(sents)][:60] for i in range(len(credited))]
            conf = 55 if inflated else 80 + int(_h("conf", ans) * 15)
            out.update(text=json.dumps({"score": base, "credited_points": credited, "evidence": evidence, "confidence": conf}))
            return out
        out.update(text="")
        return out

    def complete(self, prompt: str, max_tokens: int, stop: list | None = None, sampling: dict | None = None, kind: str = "complete") -> dict:
        self.calls += 1
        data = prompt.split("<|end_of_instruction|>", 1)[1].split("<|eot_id|>", 1)[0].strip() if "<|end_of_instruction|>" in prompt else prompt
        kept = [s for s in _sentences(data) if not DIRECTIVE_RE.search(s)]
        text = " ".join(kept)
        if _h("df", data) < 0.15 and kept:
            text = text.replace(" the ", " a ", 1)                           # a regenerated copy can drift from the source
        return {"text": text, "finish": "stop", "prompt_tokens": len(prompt) // 4, "completion_tokens": len(text) // 4, "cached": False}


def make_client(key: str):
    return ScriptedClient(key) if scripted() else ServedClient(key)

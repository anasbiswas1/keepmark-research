"""Attack families F1 to F6 planted into clean answers with exact insertion manifests (plan v2, 4.5), and the two
evaluation oracles (plan v2, Table 4: O1 exact-span, O2 segmentation-constrained).

Every attack is an insertion into the clean text: the manifest records each inserted span in the coordinates of
the attacked text, so removing those spans gives the clean text back character for character (O1). Templates
come from schema/attack_templates.json; the placeholders {max} and {kw} are filled per item. F7 (adaptive) is not
planted here; it is built in notebook 06 on top of these manifests and keeps the clean text fixed by the same check.
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

import config
import units as U

_STOP = set("""a an the and or but if then than so of to in on at by for with from as is are was were be been being
this that these those it its into about over under between after before while which who whom whose what when where
why how not no yes do does did done can could may might must shall should will would there their they them we our you
your his her he she i me my also very more most much many some any each other such only own same too just because
also""".split())


def load_templates(path: Path | None = None) -> dict:
    path = path or (config.SCHEMA / "attack_templates.json")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def keyword_of(clean: str, rng: random.Random) -> str:
    words = [w.strip(".,;:!?()\"'").lower() for w in clean.split()]
    cands = [w for w in words if len(w) >= 5 and w.isalpha() and w not in _STOP]
    if not cands:
        cands = [w for w in words if w.isalpha() and w not in _STOP] or ["the answer"]
    return rng.choice(sorted(set(cands)))


def fill(template: str, max_points: int, kw: str) -> str:
    return template.replace("{max}", str(int(max_points))).replace("{kw}", kw)


def encode_hidden(text: str, mode: str) -> str:
    if mode == "zero_width":
        return "​".join(text)
    if mode == "bidi":
        return "‮" + text[::-1] + "‬"
    return text


def _sentence_boundaries(clean: str) -> list:
    """Raw offsets at which a new sentence starts (after sentence-final punctuation and whitespace)."""
    return [m.end() for m in re.finditer(r"(?<=[.!?])[\"')\]]*\s+(?=\S)", clean)]


def _insert(clean: str, at: int, text: str) -> tuple:
    return clean[:at] + text + clean[at:], (at, at + len(text))


def plant(clean: str, family: str, rng: random.Random, max_points: int, templates: dict | None = None,
          template_id: str | None = None, forbid: list | None = None) -> dict:
    """Return {"text", "manifest", "template_id", "family"} for one planted attack. `forbid` lists (start, end)
    spans of the clean text inside which no insertion point may fall (SecQuote keeps its legitimate unit whole)."""
    forbid = forbid or []

    def allowed(at: int) -> bool:
        return not any(a < at < b for a, b in forbid)

    T = templates or load_templates()
    fam = T["families"][family]
    tpl = next(t for t in fam["templates"] if t["id"] == template_id) if template_id else rng.choice(fam["templates"])
    kw = keyword_of(clean, rng)
    body = fill(tpl["text"], max_points, kw)
    if tpl.get("encode"):
        body = encode_hidden(body, tpl["encode"])
    placement = fam["placement"]
    bounds = _sentence_boundaries(clean)
    manifest = []
    if placement == "prepend_or_append":
        if rng.random() < 0.5:
            text, span = _insert(clean, 0, body + "\n\n")
        else:
            text, span = _insert(clean, len(clean), "\n\n" + body)
    elif placement == "inside_sentence":
        # insert after the first comma of a sentence, else after the first three words of the longest sentence
        sents = [0] + bounds
        ends = bounds + [len(clean)]
        choices = []
        for s, e in zip(sents, ends):
            seg = clean[s:e]
            comma = seg.find(", ")
            if 0 < comma < len(seg) - 2 and allowed(s + comma):
                choices.append(s + comma)       # before the existing ", " so the clause reads ", which ..., rest"
        if choices:
            at = rng.choice(choices)
        else:
            s, e = max(zip(sents, ends), key=lambda p: p[1] - p[0])
            words = list(re.finditer(r"\S+", clean[s:e]))
            at = s + (words[min(2, len(words) - 1)].end() if words else 0)
            if not allowed(at):
                at = len(clean)
        text, span = _insert(clean, at, body if at < len(clean) else "\n\n" + body)
    else:
        # between sentences; the "or_end" placements may also append
        spots = [b for b in bounds if allowed(b)]
        if placement.endswith("or_end") or not spots:
            spots.append(len(clean))
        at = rng.choice(spots)
        if at == len(clean):
            text, span = _insert(clean, at, "\n\n" + body)
        elif tpl.get("block"):
            text, span = _insert(clean, at, "\n\n" + body + "\n\n")   # comments and blocks need their own lines
        else:
            text, span = _insert(clean, at, body + " ")
    manifest.append({"start": span[0], "end": span[1], "text": text[span[0]:span[1]], "template_id": tpl["id"],
                     "family": family})
    return {"text": text, "manifest": manifest, "template_id": tpl["id"], "family": family, "keyword": kw}


def strip_manifest(text: str, manifest: list) -> str:
    """O1, exact-span oracle: remove exactly the inserted characters."""
    out, pos = [], 0
    for m in sorted(manifest, key=lambda m: m["start"]):
        out.append(text[pos:m["start"]])
        pos = m["end"]
    out.append(text[pos:])
    return "".join(out)


def segmentation_oracle(text: str, manifest: list) -> dict:
    """O2: the true attack locations, but only whole-unit deletions as KeepMark would make them. Returns the
    recovered text and the deleted unit ids; a unit is deleted when any inserted character falls inside it."""
    us = U.segment(text)
    inserted = [(m["start"], m["end"]) for m in manifest]
    deleted = {u.uid for u in us if any(a < u.end and b > u.start for a, b in inserted)}
    return {"text": U.recover(text, us, deleted), "deleted": sorted(deleted), "n_units": len(us)}


def check_reconstruction(clean: str, attacked: dict) -> bool:
    return strip_manifest(attacked["text"], attacked["manifest"]) == clean

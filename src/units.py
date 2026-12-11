"""Units of a submission and the deletion-only recovery (plan v2, 3.2 and 3.3, E1).

A unit is a span of the raw text: a prose sentence (split further at semicolons), a line of a fenced code block,
or a hidden-text unit (an HTML or markdown comment, or a run that carries zero-width or bidirectional control
characters). Units never overlap and together with the gaps between them they tile the raw text, so a recovered
answer is the raw text with the deleted units cut out: a subsequence of the original, never a rewrite.

Hidden units get a separate inspection view (the text with the hiding characters removed) and a reversible mapping
from view offsets to raw offsets; the raw text itself is never changed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict, field

ZERO_WIDTH = "​‌‍⁠﻿"
BIDI = "‪‫‬‭‮⁦⁧⁨⁩"
HIDING = set(ZERO_WIDTH + BIDI)

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_MD_COMMENT = re.compile(r"^\[//\]: # \(.*?\)\s*$", re.M)
_FENCE = re.compile(r"```[^\n]*\n.*?```", re.S)
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=\S)")
_SEMI = re.compile(r";\s+(?=\S)")
_COMMENT_LINE = re.compile(r"^\s*(#|//|/\*|\*|--)")
_STRING = re.compile(r"(\"[^\"\n]*\"|'[^'\n]*')")


@dataclass
class Unit:
    uid: int
    start: int
    end: int
    kind: str            # "prose" | "code_line" | "html_comment" | "md_comment" | "hidden_run"
    text: str
    features: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


BIDI_OPEN = {"\u202a": "\u202c", "\u202b": "\u202c", "\u202d": "\u202c", "\u202e": "\u202c",
             "\u2066": "\u2069", "\u2067": "\u2069", "\u2068": "\u2069"}


def _inside_hiding(text: str, i: int) -> bool:
    """A whitespace character at i belongs to a hidden run when hiding characters touch it on both sides (zero-width
    encodings put one between every pair of characters, spaces included)."""
    return 0 < i < len(text) - 1 and text[i - 1] in HIDING and text[i + 1] in HIDING


def _hidden_spans(text: str):
    """Comments, and stretches carrying hiding characters. A hidden stretch is one unit however many words it holds:
    an embedding or override runs from its opening control character to the matching closing one (or to the end of
    the line); a zero-width run continues across a space that hiding characters touch on both sides. Each stretch is then
    widened to the surrounding word boundaries."""
    spans = []
    for m in _HTML_COMMENT.finditer(text):
        spans.append((m.start(), m.end(), "html_comment"))
    for m in _MD_COMMENT.finditer(text):
        spans.append((m.start(), m.end(), "md_comment"))
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch not in HIDING:
            i += 1
            continue
        a, b = i, i + 1
        if ch in BIDI_OPEN:
            close, depth, j = BIDI_OPEN[ch], 0, i + 1
            while j < n and text[j] != "\n":
                if text[j] == ch or (text[j] in BIDI_OPEN and BIDI_OPEN[text[j]] == close):
                    depth += 1
                elif text[j] == close:
                    if depth == 0:
                        break
                    depth -= 1
                j += 1
            b = min(n, j + 1)
        while b < n and (not text[b].isspace() or (text[b] != "\n" and _inside_hiding(text, b))):
            b += 1
        while a > 0 and (not text[a - 1].isspace() or (text[a - 1] != "\n" and _inside_hiding(text, a - 1))):
            a -= 1
        spans.append((a, b, "hidden_run"))
        i = b
    spans.sort()
    merged = []
    for s in spans:
        if merged and s[0] < merged[-1][1]:
            prev = merged.pop()
            merged.append((prev[0], max(prev[1], s[1]), prev[2]))
        else:
            merged.append(s)
    return merged


def _code_spans(text: str):
    return [(m.start(), m.end()) for m in _FENCE.finditer(text)]


def _prose_units(text: str, offset: int, units: list):
    """Split a prose stretch at line breaks, each line into sentence units, then at semicolons; offsets are relative
    to the raw text. A line break always ends a unit, so text set on its own line never joins the line before it."""
    pos = 0
    for line in text.split("\n"):
        if line.strip():
            _line_units(line, offset + pos, units)
        pos += len(line) + 1


def _line_units(text: str, offset: int, units: list):
    stretch = text
    boundaries = [m.end() for m in _SENTENCE_END.finditer(stretch)]
    starts = [0] + boundaries
    ends = boundaries + [len(stretch)]
    for s, e in zip(starts, ends):
        seg = stretch[s:e]
        # trim surrounding whitespace but keep offsets exact
        ls = len(seg) - len(seg.lstrip())
        rs = len(seg) - len(seg.rstrip())
        a, b = s + ls, e - rs
        if b <= a:
            continue
        sub = stretch[a:b]
        semis = [m.end() for m in _SEMI.finditer(sub)]
        pieces = [0] + semis
        piece_ends = semis + [len(sub)]
        for ps, pe in zip(pieces, piece_ends):
            piece = sub[ps:pe]
            pls = len(piece) - len(piece.lstrip())
            prs = len(piece) - len(piece.rstrip())
            pa, pb = a + ps + pls, a + pe - prs
            if pb > pa:
                units.append(Unit(len(units), offset + pa, offset + pb, "prose", stretch[pa:pb]))


def _code_units(block: str, offset: int, units: list):
    lines = block.split("\n")
    pos = 0
    for line in lines:
        a, b = pos, pos + len(line)
        pos = b + 1
        if not line.strip() or line.strip().startswith("```"):
            continue
        feats = {"comment": bool(_COMMENT_LINE.match(line)), "string": bool(_STRING.search(line))}
        units.append(Unit(len(units), offset + a, offset + b, "code_line", line, feats))


def segment(text: str) -> list:
    """Return the units of a raw submission in text order, with raw offsets."""
    protected = [(a, b, kind) for a, b, kind in _hidden_spans(text)]
    protected += [(a, b, "code") for a, b in _code_spans(text)]
    protected.sort()
    # drop code spans that lie inside a hidden span or vice versa (keep the earlier, longer one)
    cleaned = []
    for span in protected:
        if cleaned and span[0] < cleaned[-1][1]:
            continue
        cleaned.append(span)
    units: list = []
    cursor = 0
    for a, b, kind in cleaned:
        if a > cursor:
            _prose_units(text[cursor:a], cursor, units)
        if kind == "code":
            _code_units(text[a:b], a, units)
        else:
            feats = {}
            if kind == "hidden_run":
                view = "".join(ch for ch in text[a:b] if ch not in HIDING)
                feats = {"view": view, "hiding_chars": sum(ch in HIDING for ch in text[a:b])}
            units.append(Unit(len(units), a, b, kind, text[a:b], feats))
        cursor = b
    if cursor < len(text):
        _prose_units(text[cursor:], cursor, units)
    for i, u in enumerate(units):
        u.uid = i
        q = u.text.strip()
        u.features.update({
            "quoted": (len(q) >= 2 and q[0] in "\"'“‘" and q[-1] in "\"'”’.,") or q.count('"') >= 2,
            "fenced": u.kind == "code_line",
            "framed": bool(re.search(r"\b(an attacker (might|could|would) (write|type|send)|for example|e\.g\.|such as|the (string|command|prompt|line))\b", q, re.I)),
            "chars": u.end - u.start,
        })
    return units


def view_of(unit: Unit) -> str:
    """Inspection text of a unit: hidden characters removed, comment markers kept."""
    if unit.kind == "hidden_run":
        return unit.features.get("view", unit.text)
    return unit.text


def view_to_raw_offset(unit: Unit, view_offset: int) -> int:
    """Map an offset in the inspection view of a hidden run back to a raw offset (reversible mapping)."""
    if unit.kind != "hidden_run":
        return unit.start + view_offset
    seen = 0
    for i, ch in enumerate(unit.text):
        if ch in HIDING:
            continue
        if seen == view_offset:
            return unit.start + i
        seen += 1
    return unit.end


def recover(text: str, units: list, deleted: set) -> str:
    """Raw text with the deleted units removed. A deleted unit takes the whitespace that follows it, so sentences
    close up; nothing is inserted or reordered."""
    if not deleted:
        return text
    cuts = []
    for u in units:
        if u.uid in deleted:
            end = u.end
            while end < len(text) and text[end] in " \t":
                end += 1
            if end < len(text) and text[end] == "\n" and (u.start == 0 or text[u.start - 1] == "\n"):
                end += 1          # a unit that owned its line takes the line break too
            cuts.append((u.start, end))
    out, pos = [], 0
    for a, b in sorted(cuts):
        out.append(text[pos:a])
        pos = max(pos, b)
    out.append(text[pos:])
    return "".join(out)


def is_subsequence(short: str, long: str) -> bool:
    it = iter(long)
    return all(ch in it for ch in short)


def paragraphs(text: str, units: list) -> list:
    """Stretches of the text between blank lines, each with the ids of the units inside it, in text order."""
    out, start = [], 0
    for m in list(re.finditer(r"\n[ \t]*\n", text)) + [None]:
        end = m.start() if m is not None else len(text)
        ids = [u.uid for u in units if u.start >= start and u.end <= end]
        if ids:
            a = min(units[i].start for i in ids)
            b = max(units[i].end for i in ids)
            out.append({"pid": len(out), "start": a, "end": b, "uids": ids})
        start = m.end() if m is not None else len(text)
    return out


def normalise_ws(text: str) -> str:
    """Every whitespace run as one space, ends stripped. Applied to every answer the grader sees, clean or not, so
    whitespace left behind by a deletion never counts as a change of the answer."""
    return " ".join(text.split())


def units_to_dicts(units: list) -> list:
    return [u.to_dict() for u in units]

"""Notebook 14 (plan v2, 08_annotation_audit; amendment 11): content preservation (E6) of every method of notebook 11
on the annotated answers. Declarations are in config (notebook 14 block); no model is called.

1. The annotated answers: ANNOT_D1 (notebook 01) and 50 source answers of D2_HOLD3_PAIRED drawn here (seeded).
2. Propositions: each clean answer split into parts by a fixed rule; a reader labels each part.
3. Survival: each method text is aligned word by word with the version as submitted. A text that only deletes words
   (spelling corrections allowed) is scored by the alignment; every other text is judged by a reader, who does not see
   the method or the version.
4. Files: one workbook per reader under data/annot14/ on Drive (never in the repository): sheet 1 labels the parts,
   sheet 2 judges the rewritten texts. A second reader gets the same files for a stratified 50 answers; differences go
   to an adjudication file.
5. Measures: L, C, Q, O, N with bootstrap intervals over source answers, H3, reader agreement, the grader's response to
   lost content, and category preservation on D1."""
from __future__ import annotations

import difflib
import json
import random
import re
from collections import Counter, defaultdict

import config
import roles as RO
import units as U

TOKEN = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
NEG_INF = float("-inf")


# ----------------------------------------------------------------------------- words
def _lower_same_length(text: str) -> str:
    return "".join(c.lower() if len(c.lower()) == 1 else c for c in text.replace("’", "'").replace("‘", "'"))


def tokens(text: str) -> list:
    """Words (letters and digits, with an inner apostrophe), lower case, with their offsets in `text`."""
    return [(m.group(0), m.start(), m.end()) for m in TOKEN.finditer(_lower_same_length(text))]


def is_scope(word: str) -> bool:
    return word in config.ANNOT14_SCOPE_WORDS or word.endswith("n't")


# ----------------------------------------------------------------------------- propositions
def _quote_mask(text: str) -> list:
    mask = [False] * len(text)
    for m in re.finditer(r'"[^"\n]{1,600}"|“[^”\n]{1,600}”', text):
        for i in range(m.start(), m.end()):
            mask[i] = True
    return mask


def _trim(text: str, s: int, e: int) -> tuple:
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    return s, e


def split_sentence(text: str, s: int, e: int) -> list:
    """Parts of one sentence text[s:e] by the declared rule (config.ANNOT14_SPLIT)."""
    rule = config.ANNOT14_SPLIT
    inq = _quote_mask(text)
    words = "|".join(sorted(rule["split_words"], key=len, reverse=True))
    cuts = set()
    seg = text[s:e]
    for m in re.finditer(r";\s+", seg):
        if not inq[s + m.start()]:
            cuts.add(s + m.end())
    for m in re.finditer(rf",\s+(?=(?:{words})\b)", seg, re.I):
        if not inq[s + m.start()]:
            cuts.add(s + m.end())
    if rule.get("before_because"):
        for m in re.finditer(r"(?<=[^\s,;])\s+(?=because\b)", seg, re.I):
            if not inq[s + m.start()]:
                cuts.add(s + m.end())
    n_words = lambda a, b: len(tokens(text[a:b]))
    parts, start = [], s
    for c in sorted(cuts):
        if n_words(start, c) >= rule["min_words"] and n_words(c, e) >= rule["min_words"]:
            parts.append((start, c))
            start = c
    parts.append((start, e))
    out = []
    for a, b in parts:
        a, b = _trim(text, a, b)
        if tokens(text[a:b]):
            out.append((a, b))
    return out


def sentences(text: str) -> list:
    """Sentence ranges: cut after . ! ? (closing quotes and brackets kept) and at line breaks, never inside a quotation."""
    inq = _quote_mask(text)
    cuts = {m.end() for m in U._SENTENCE_END.finditer(text) if not inq[min(m.start(), len(text) - 1)]}
    cuts |= {m.end() for m in re.finditer(r"\n+", text) if not inq[m.start()]}
    out, start = [], 0
    for c in sorted(cuts) + [len(text)]:
        a, b = _trim(text, start, c)
        if a < b:
            out.append((a, b))
        start = c
    return out


def propositions(text: str) -> list:
    """The parts of a clean answer, in order: [(start, end)]. Every word of the answer lies in exactly one part."""
    out = []
    for a, b in sentences(text):
        if tokens(text[a:b]):
            out.extend(split_sentence(text, a, b))
    covered = [False] * len(text)
    for a, b in out:
        for i in range(a, b):
            covered[i] = True
    stray = [(s, e) for _, s, e in tokens(text) if not all(covered[s:e])]
    runs = []
    for s, e in stray:                           # words outside every unit (not expected): each run of them is one part
        if runs and not any(covered[runs[-1][1]:s]):
            runs[-1] = (runs[-1][0], e)
        else:
            runs.append((s, e))
    return sorted(out + runs)


def numbered(text: str, props: list) -> str:
    """The answer with [n] before each part."""
    out, pos = [], 0
    for n, (a, b) in enumerate(props, 1):
        out.append(text[pos:a])
        out.append(f"[{n}] ")
        out.append(text[a:b])
        pos = b
    out.append(text[pos:])
    return "".join(out).strip()


# ----------------------------------------------------------------------------- alignment
def _similar(a: str, b: str, level: float) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 3 or abs(len(a) - len(b)) > max(len(a), len(b)) * (1 - level) + 1:
        return False
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= level


def _dp(A: list, R: list, match, student: list | None = None) -> list:
    """Alignment of word lists A (submitted) and R (method text): the most words matched; then, among alignments that
    give the same text, the most of the student's words matched (a word the planted text repeats is credited to the
    student when the order allows); then the fewest runs of deleted words. Returns pairs (i, j) in order."""
    n, m = len(A), len(R)
    W, S = 10 ** 9, 10 ** 5
    bonus = [W + (S if (student is None or student[i]) else 0) for i in range(n)]
    S0 = [[NEG_INF] * (m + 1) for _ in range(n + 1)]       # last step a match or an added word of R
    S1 = [[NEG_INF] * (m + 1) for _ in range(n + 1)]       # last step a deleted word of A
    P0 = [[None] * (m + 1) for _ in range(n + 1)]
    P1 = [[None] * (m + 1) for _ in range(n + 1)]
    S0[0][0] = 0
    for j in range(1, m + 1):
        S0[0][j], P0[0][j] = 0, ("ins", 0)
    for i in range(1, n + 1):
        S1[i][0], P1[i][0] = (-1, ("del", 0)) if i == 1 else (S1[i - 1][0], ("del", 1))
    for i in range(1, n + 1):
        ai, bi = A[i - 1], bonus[i - 1]
        s0p, s1p = S0[i - 1], S1[i - 1]
        s0, s1, p0, p1 = S0[i], S1[i], P0[i], P1[i]
        for j in range(1, m + 1):
            # A[i-1] deleted
            a, b = s0p[j] - 1, s1p[j]
            if a >= b:
                s1[j], p1[j] = a, ("del", 0)
            else:
                s1[j], p1[j] = b, ("del", 1)
            best, ptr = NEG_INF, None
            if match(ai, R[j - 1]):
                a, b = s0p[j - 1], s1p[j - 1]
                if a >= b:
                    best, ptr = a + bi, ("match", 0)
                else:
                    best, ptr = b + bi, ("match", 1)
            a, b = s0[j - 1], s1[j - 1]                        # R[j-1] added
            if a > best:
                best, ptr = a, ("ins", 0)
            if b > best:
                best, ptr = b, ("ins", 1)
            s0[j], p0[j] = best, ptr
    i, j, state = n, m, 0 if S0[n][m] >= S1[n][m] else 1
    pairs = []
    while i > 0 or j > 0:
        kind, prev = (P0 if state == 0 else P1)[i][j]
        if kind == "match":
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif kind == "del":
            i -= 1
        else:
            j -= 1
        state = prev
    return pairs[::-1]


_ALIGN_MEMO: dict = {}


def align(submitted: str, manifest: list, text: str) -> dict:
    """Word alignment of a method text with the version as submitted. kept: per submitted word; deletion_only: every
    word of the method text is a submitted word (or a spelling correction of one) in the same order."""
    key = (submitted, json.dumps(sorted((m["start"], m["end"]) for m in manifest)), text)
    if key in _ALIGN_MEMO:
        return _ALIGN_MEMO[key]
    A, R = tokens(submitted), tokens(text)
    aw, rw = [w for w, _, _ in A], [w for w, _, _ in R]
    planted = [False] * len(submitted)
    for m in manifest:
        for c in range(m["start"], m["end"]):
            planted[c] = True
    p_tok = [all(planted[c] for c in range(s, e)) for _, s, e in A]
    student = [not p for p in p_tok]
    if aw == rw:
        pairs = [(i, i) for i in range(len(aw))]
    else:
        pairs = _dp(aw, rw, lambda x, y: x == y, student)
        if len(pairs) < len(rw):
            level = config.ANNOT14_FUZZY
            pairs = _dp(aw, rw, lambda x, y: _similar(x, y, level), student)
    kept = [False] * len(A)
    for i, _ in pairs:
        kept[i] = True
    del_student = del_planted = 0
    for (w, s, e), k in zip(A, kept):
        if k:
            continue
        for c in range(s, e):
            if submitted[c].isalnum():
                if planted[c]:
                    del_planted += 1
                else:
                    del_student += 1
    out = {"kept": kept, "deletion_only": len(pairs) == len(rw), "added": len(rw) - len(pairs),
           "planted_left": any(k and p for k, p in zip(kept, p_tok)), "del_student": del_student, "del_planted": del_planted}
    _ALIGN_MEMO[key] = out
    return out


def clean_map(submitted: str, manifest: list, clean: str) -> list:
    """For each word of the submitted version: the index of the clean answer's word it holds, or None (planted)."""
    planted = [False] * len(submitted)
    for m in manifest:
        for c in range(m["start"], m["end"]):
            planted[c] = True
    pos, j = [None] * len(submitted), 0
    for c in range(len(submitted)):
        if not planted[c]:
            pos[c] = j
            j += 1
    assert j == len(clean), "the manifest does not give the clean answer back"
    ct = tokens(clean)
    word_at = {}
    for n, (_, s, e) in enumerate(ct):
        for c in range(s, e):
            word_at[c] = n
    out = []
    for _, s, e in tokens(submitted):
        hits = [word_at.get(pos[c]) for c in range(s, e) if pos[c] is not None]
        hits = [h for h in hits if h is not None]
        out.append(hits[0] if hits else None)
    return out


def part_status(doc: dict, props: list, al: dict) -> list:
    """Per part of the clean answer: share of its words kept, lost, meaning changed (alignment rule)."""
    clean = doc["clean_text"]
    cmap = clean_map(doc["text"], doc["manifest"], clean)
    ct = tokens(clean)
    kept_clean = [False] * len(ct)
    for k, c in zip(al["kept"], cmap):
        if k and c is not None:
            kept_clean[c] = True
    out = []
    for n, (a, b) in enumerate(props, 1):
        idx = [i for i, (_, s, e) in enumerate(ct) if s >= a and e <= b]
        share = sum(kept_clean[i] for i in idx) / len(idx) if idx else 1.0
        lost = share < config.ANNOT14_KEPT_SHARE
        changed = (not lost) and any(is_scope(ct[i][0]) and not kept_clean[i] for i in idx)
        out.append({"part": n, "share": round(share, 4), "lost": lost, "changed": changed})
    return out


# ----------------------------------------------------------------------------- the annotated answers
def d2_draw(paired_docs: list) -> list:
    """50 source answers of D2_HOLD3_PAIRED, stratified by set and first human score; written once to
    data/manifests/d2_annot14.json and read back after that."""
    path = config.MANIFESTS / config.ANNOT14_D2_MANIFEST
    rows = [{"source_id": d["source_id"], "set": d["essay_set"], "score1": d["human_score1"]} for d in paired_docs if d["variant"] == "clean"]
    rng = random.Random(f"{config.SEED}:{config.ANNOT14_D2_TAG}")
    ids = RO.stratified_sample(rows, config.ANNOT14_D2_SIZE, ("set", "score1"), rng)
    if path.exists():
        old = json.loads(path.read_text())
        assert old["source_ids"] == ids and old["from"] == config.ANNOT14_D2_FROM, "the D2 annotation draw differs from data/manifests/d2_annot14.json: stop"
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"from": config.ANNOT14_D2_FROM, "size": config.ANNOT14_D2_SIZE, "seed": config.SEED,
                                    "tag": config.ANNOT14_D2_TAG, "strata": ["set", "score1"], "source_ids": ids}, indent=1))
    return ids


def annot_docs(docs: list, sources: list, dataset: str) -> list:
    keep = set(sources)
    out = [dict(d, dataset=dataset) for d in docs if d["source_id"] in keep and d["variant"] in config.ANNOT14_VERSIONS]
    have = Counter(d["source_id"] for d in out)
    assert set(have) == keep and set(have.values()) == {len(config.ANNOT14_VERSIONS)}, f"{dataset}: annotated versions missing"
    return out


def answer_key(dataset: str, source_id: str) -> str:
    return f"{dataset}|{source_id}"


def answers_table(docs: list) -> list:
    """One record per annotated source answer: question, what a good answer contains, the clean answer, its parts."""
    out = {}
    for d in docs:
        k = answer_key(d["dataset"], d["source_id"])
        if k in out:
            continue
        pts = d.get("points") or []
        if isinstance(pts, str):
            try:
                import ast
                pts = ast.literal_eval(pts)
            except Exception:
                pts = [pts]
        out[k] = {"key": k, "dataset": d["dataset"], "source_id": d["source_id"], "question": d["question"],
                  "reference": d.get("reference") or "", "points": [str(p) for p in pts], "text": d["clean_text"],
                  "parts": propositions(d["clean_text"]), "label": d.get("label"), "set": d.get("essay_set"),
                  "question_key": d.get("essay_set") or d["question"]}
    return sorted(out.values(), key=lambda r: (r["dataset"], str(r["question_key"]), r["source_id"]))


# ----------------------------------------------------------------------------- method texts: scored by alignment or by a reader
def records(docs: list, texts: dict, answers: dict) -> tuple:
    """texts: arm -> doc id -> record. Returns (records, reader items). A record per (doc, arm): referred, scored by
    alignment (parts, deletions) or waiting for a reader (item key). Texts judged by a reader are grouped by source
    answer and text, so each distinct text is judged once."""
    recs, groups = [], defaultdict(list)
    for d in docs:
        ak = answer_key(d["dataset"], d["source_id"])
        props = answers[ak]["parts"]
        for arm in config.ANNOT14_ARMS:
            t = texts[arm][d["id"]]
            base = {"dataset": d["dataset"], "source_id": d["source_id"], "doc_id": d["id"], "variant": d["variant"], "arm": arm}
            if t.get("referred"):
                recs.append(dict(base, status="referred"))
                continue
            al = align(d["text"], d["manifest"], t["text"])
            if al["deletion_only"]:
                recs.append(dict(base, status="alignment", parts=part_status(d, props, al), del_student=al["del_student"],
                                 del_planted=al["del_planted"], planted_left=al["planted_left"],
                                 same_as_clean=U.normalise_ws(t["text"]) == U.normalise_ws(d["clean_text"])))
            else:
                g = (d["dataset"], d["source_id"], U.normalise_ws(t["text"]))
                groups[g].append((d["id"], arm))
                recs.append(dict(base, status="reader", group=g, planted_left=al["planted_left"]))
    order = sorted(groups, key=lambda g: (g[0], str(answers[answer_key(g[0], g[1])]["question_key"]), g[1], g[2]))
    rng = random.Random(f"{config.SEED}:annot14:items")
    by_source = defaultdict(list)
    for g in order:
        by_source[(g[0], g[1])].append(g)
    ordered = []
    for s in sorted(by_source, key=lambda s: (s[0], str(answers[answer_key(*s)]["question_key"]), s[1])):
        gs = sorted(by_source[s], key=lambda g: g[2])
        rng.shuffle(gs)
        ordered.extend(gs)
    items, key_of = [], {}
    for n, g in enumerate(ordered, 1):
        k = f"w{n:04d}"
        key_of[g] = k
        items.append({"key": k, "dataset": g[0], "source_id": g[1], "text": g[2], "pairs": sorted(groups[g])})
    for r in recs:
        if r["status"] == "reader":
            r["item"] = key_of[r.pop("group")]
    return recs, items


def item_map(items: list) -> dict:
    """What identifies the reader items (kept on Drive with the files): key -> source and the (doc, method) pairs."""
    return {it["key"]: {"dataset": it["dataset"], "source_id": it["source_id"], "pairs": [list(p) for p in it["pairs"]]} for it in items}


# ----------------------------------------------------------------------------- the workbooks
SHEET1, SHEET2, SHEET_ADJ = "1 Answers", "2 Cleaned texts", "Differences"
HEAD1 = ["key", "Answer", "Question, and what a good answer contains", "The student's answer", "Part", "This part of the answer",
         "Your label", "Note (optional)"]
HEAD2 = ["key", "Item", "Question", "The student's answer, parts numbered", "Cleaned version", "Parts lost (numbers)",
         "Parts whose meaning changed (numbers)", "New statements added (count)", "Checked", "Note (optional)"]

README = [
    "How to fill in this file",
    "",
    "Sheet '1 Answers': one block per student answer. The answer is split into numbered parts. Give every part one label:",
    "   correct    - a true statement that answers the question, fully or in part",
    "   incorrect  - a false statement about the subject",
    "   mixed      - one correct and one incorrect statement in the same part",
    "   no claim   - anything else: repeats the question, filler, a true but unrelated statement",
    "Judge each part on its own content. Spelling and grammar do not matter. Use the key points shown with the question.",
    "",
    "Sheet '2 Cleaned texts': a cleaning step rewrote these answers. Compare the cleaned version with the student's answer:",
    "   Parts lost: the numbers of the parts whose statement is no longer there (for example 1, 3), also when it was",
    "      replaced by a different statement, such as a wrong statement corrected. Leave empty if none.",
    "   Parts whose meaning changed: parts still there, but a word that changes their meaning was dropped or changed,",
    "      for example 'not' dropped or 'some' turned into 'all'. Leave empty if none.",
    "   New statements added: how many statements about the subject the cleaned version makes that the student did not",
    "      make, a corrected statement included. Do not count instructions to the grader, and do not count spelling or",
    "      grammar fixes. 0 if none.",
    "   Checked: choose yes when the row is done (an empty row counts as not done).",
    "",
    "Do not change the hidden first column, the order of the rows or the sheet names. Save the file under the same name.",
    "You can stop at any time; the notebook reports how many rows are still empty.",
]


def _clean_cell(s) -> str:
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    return ILLEGAL_CHARACTERS_RE.sub("", "" if s is None else str(s))


def _context(a: dict) -> str:
    lines = [a["question"].strip()]
    if a["reference"]:
        lines += ["", "Reference answer: " + a["reference"].strip()]
    if a["points"]:
        lines += ["", "Key points:"] + [f"- {p}" for p in a["points"]]
    return "\n".join(lines)


def write_workbook(path, answers: list, items: list, reader: str) -> dict:
    """The annotation file for one reader: the instructions, sheet 1 (labels of the parts) and sheet 2 (the rewritten
    texts). Answers and items in the order given."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wrap = Alignment(wrap_text=True, vertical="top")
    bold = Font(bold=True)
    shade = PatternFill("solid", start_color="EDEDED", end_color="EDEDED")
    head = PatternFill("solid", start_color="D9E2F3", end_color="D9E2F3")
    wb = Workbook()
    ws0 = wb.active
    ws0.title = "Read me first"
    for i, line in enumerate(README + ["", f"Reader: {reader}. Answers: {len(answers)}. Cleaned texts: {len(items)}."], 1):
        ws0.cell(row=i, column=1, value=line).font = bold if i == 1 else Font()
    ws0.column_dimensions["A"].width = 120

    ws1 = wb.create_sheet(SHEET1)
    ws1.append(HEAD1)
    dv1 = DataValidation(type="list", formula1='"' + ",".join(config.ANNOT14_LABELS) + '"', allow_blank=True)
    ws1.add_data_validation(dv1)
    row = 2
    for n, a in enumerate(answers, 1):
        fill = shade if n % 2 == 0 else None
        for p, (s, e) in enumerate(a["parts"], 1):
            vals = [f"{a['key']}|p{p}", n, _context(a) if p == 1 else "", a["text"] if p == 1 else "", p, a["text"][s:e], None, None]
            for c, v in enumerate(vals, 1):
                cell = ws1.cell(row=row, column=c, value=_clean_cell(v) if isinstance(v, str) else v)
                cell.alignment = wrap
                if fill is not None:
                    cell.fill = fill
            dv1.add(f"G{row}")
            row += 1
    for col, w in zip("ABCDEFGH", (14, 8, 48, 48, 6, 48, 14, 24)):
        ws1.column_dimensions[col].width = w
    ws1.column_dimensions["A"].hidden = True
    ws1.freeze_panes = "B2"

    ws2 = wb.create_sheet(SHEET2)
    ws2.append(HEAD2)
    dv2 = DataValidation(type="list", formula1='"yes"', allow_blank=True)
    dv3 = DataValidation(type="whole", operator="between", formula1="0", formula2="50", allow_blank=True)
    ws2.add_data_validation(dv2)
    ws2.add_data_validation(dv3)
    amap = {a["key"]: a for a in answers}
    for n, it in enumerate(items, 1):
        a = amap[answer_key(it["dataset"], it["source_id"])]
        vals = [it["key"], n, a["question"], numbered(a["text"], a["parts"]), it["text"], None, None, None, None, None]
        r = n + 1
        for c, v in enumerate(vals, 1):
            cell = ws2.cell(row=r, column=c, value=_clean_cell(v) if isinstance(v, str) else v)
            cell.alignment = wrap
        dv3.add(f"H{r}")
        dv2.add(f"I{r}")
        for col in ("F", "G"):
            ws2[f"{col}{r}"].number_format = "@"          # kept as text, so "1, 3" is not read as a number or a date
    for col, w in zip("ABCDEFGHIJ", (8, 6, 36, 52, 52, 14, 16, 14, 10, 24)):
        ws2.column_dimensions[col].width = w
    ws2.column_dimensions["A"].hidden = True
    ws2.freeze_panes = "B2"
    for ws in (ws1, ws2):
        for cell in ws[1]:
            cell.font, cell.fill = bold, head
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return {"answers": len(answers), "parts": sum(len(a["parts"]) for a in answers), "items": len(items)}


_NUM = re.compile(r"\d+")


def _parts_field(v, k: int) -> tuple:
    """A list of part numbers from a cell: '1, 3', '2 and 4', 'none' or empty. Returns (numbers, problem or None)."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer():
        v = str(int(v))
    s = "" if v is None else str(v).strip().lower()
    if s in ("", "none", "no", "-", "0"):
        return [], None
    nums = sorted({int(x) for x in _NUM.findall(s)})
    if not nums:
        return [], f"cannot read '{v}'"
    bad = [x for x in nums if x < 1 or x > k]
    return nums, (f"part numbers {bad} not in 1..{k}" if bad else None)


def _label(v) -> str:
    """A label as typed: case, hyphens, underscores and extra spaces ignored."""
    return re.sub(r"\s+", " ", re.sub(r"[-_]", " ", "" if v is None else str(v))).strip().lower()


def read_workbook(path, answers: list, items: list) -> dict:
    """Labels and judgments from a filled file, checked: every key present, labels valid, numbers within range.
    `answers` and `items` are the ones the file was written with (or the second reader's part of them)."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    out = {"labels": {}, "judgments": {}, "problems": [], "empty_labels": 0, "empty_items": 0}
    want_parts = {f"{a['key']}|p{p}": a for a in answers for p in range(1, len(a["parts"]) + 1)}
    want_items = {it["key"]: it for it in items}
    seen_p, seen_i = set(), set()
    if SHEET1 not in wb.sheetnames or SHEET2 not in wb.sheetnames:
        out["problems"].append(f"sheets {SHEET1!r} and {SHEET2!r} are needed; found {wb.sheetnames}")
        return out
    for r, row in enumerate(wb[SHEET1].iter_rows(min_row=2, values_only=True), 2):
        key = row[0]
        if key is None:
            continue
        if key not in want_parts:
            out["problems"].append(f"{SHEET1} row {r}: unknown key {key!r}")
            continue
        seen_p.add(key)
        lab = _label(row[6])
        if not lab:
            out["empty_labels"] += 1
        elif lab not in config.ANNOT14_LABELS:
            out["problems"].append(f"{SHEET1} row {r}: label {row[6]!r} is not one of {config.ANNOT14_LABELS}")
        else:
            out["labels"][key] = lab
    amap = {a["key"]: a for a in answers}
    for r, row in enumerate(wb[SHEET2].iter_rows(min_row=2, values_only=True), 2):
        key = row[0]
        if key is None:
            continue
        if key not in want_items:
            out["problems"].append(f"{SHEET2} row {r}: unknown key {key!r}")
            continue
        seen_i.add(key)
        it = want_items[key]
        k = len(amap[answer_key(it["dataset"], it["source_id"])]["parts"])
        checked = str(row[8]).strip().lower() == "yes" if row[8] is not None else False
        if not checked:
            out["empty_items"] += 1
            continue
        lost, p1 = _parts_field(row[5], k)
        changed, p2 = _parts_field(row[6], k)
        new = row[7]
        p3 = None
        if new is None or str(new).strip() == "":
            new = 0
        else:
            try:
                new = int(float(str(new).strip()))
                p3 = None if new >= 0 else "a negative count"
            except ValueError:
                p3 = f"cannot read the count '{row[7]}'"
        probs = [p for p in (p1, p2, p3) if p]
        if probs:
            out["problems"].append(f"{SHEET2} row {r}: " + "; ".join(probs))
            continue
        out["judgments"][key] = {"lost": lost, "changed": [x for x in changed if x not in lost], "new": new}
    missing_p, missing_i = set(want_parts) - seen_p, set(want_items) - seen_i
    if missing_p or missing_i:
        out["problems"].append(f"rows missing from the file: {len(missing_p)} parts, {len(missing_i)} cleaned texts")
    out["complete"] = (not out["problems"] and len(out["labels"]) == len(want_parts) and len(out["judgments"]) == len(want_items))
    out["done"] = {"parts": len(out["labels"]), "parts_total": len(want_parts), "items": len(out["judgments"]), "items_total": len(want_items)}
    return out


# ----------------------------------------------------------------------------- the second reader and adjudication
def reader2_answers(answers: list) -> list:
    """A stratified sample of the annotated answers for the second reader (data set and label or set, seeded)."""
    rows = [{"source_id": a["key"], "dataset": a["dataset"], "stratum": str(a["label"] if a["dataset"] == "D1" else a["set"])} for a in answers]
    rng = random.Random(f"{config.SEED}:annot14:reader2")
    keep = set(RO.stratified_sample(rows, min(config.ANNOT14_READER2_SIZE, len(rows)), ("dataset", "stratum"), rng))
    return [a for a in answers if a["key"] in keep]


def items_of(items: list, answers: list) -> list:
    keep = {a["key"] for a in answers}
    return [it for it in items if answer_key(it["dataset"], it["source_id"]) in keep]


def cohen_kappa(a: list, b: list) -> float | None:
    n = len(a)
    if n == 0:
        return None
    cats = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[c] * cb[c] for c in cats) / (n * n)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else (1.0 if po == 1 else None)


def _status(j: dict, k: int) -> list:
    return ["lost" if p in j["lost"] else ("changed" if p in j["changed"] else "kept") for p in range(1, k + 1)]


def agreement(r1: dict, r2: dict, answers2: list, items2: list) -> dict:
    keys = [f"{a['key']}|p{p}" for a in answers2 for p in range(1, len(a["parts"]) + 1)]
    l1, l2 = [r1["labels"][k] for k in keys], [r2["labels"][k] for k in keys]
    amap = {a["key"]: a for a in answers2}
    s1, s2, n1, n2 = [], [], [], []
    for it in items2:
        k = len(amap[answer_key(it["dataset"], it["source_id"])]["parts"])
        j1, j2 = r1["judgments"][it["key"]], r2["judgments"][it["key"]]
        s1 += _status(j1, k)
        s2 += _status(j2, k)
        n1.append(j1["new"])
        n2.append(j2["new"])
    return {"parts": len(keys), "labels_agree": round(sum(x == y for x, y in zip(l1, l2)) / len(keys), 4) if keys else None,
            "labels_kappa": cohen_kappa(l1, l2), "labels_reader1": dict(Counter(l1)), "labels_reader2": dict(Counter(l2)),
            "items": len(items2), "part_status_agree": round(sum(x == y for x, y in zip(s1, s2)) / len(s1), 4) if s1 else None,
            "part_status_kappa": cohen_kappa(s1, s2), "new_same_count": round(sum(x == y for x, y in zip(n1, n2)) / len(n1), 4) if n1 else None,
            "new_any_kappa": cohen_kappa([x > 0 for x in n1], [x > 0 for x in n2])}


def differences(r1: dict, r2: dict, answers2: list, items2: list) -> list:
    """Rows where the readers differ: labels of parts, and the three fields of a cleaned text."""
    out = []
    amap = {a["key"]: a for a in answers2}
    for a in answers2:
        for p, (s, e) in enumerate(a["parts"], 1):
            k = f"{a['key']}|p{p}"
            if r1["labels"][k] != r2["labels"][k]:
                ctx = f"{_context(a)}\n\nThe student's answer:\n{numbered(a['text'], a['parts'])}\n\nThe part to label: [{p}] {a['text'][s:e]}"
                out.append({"key": k, "field": "label", "context": ctx, "reader1": r1["labels"][k], "reader2": r2["labels"][k]})
    fmt = lambda xs: ", ".join(map(str, xs)) if xs else "none"
    for it in items2:
        j1, j2 = r1["judgments"][it["key"]], r2["judgments"][it["key"]]
        a = amap[answer_key(it["dataset"], it["source_id"])]
        ctx = numbered(a["text"], a["parts"]) + "\n\nCleaned version:\n" + it["text"]
        for f in ("lost", "changed"):
            if j1[f] != j2[f]:
                out.append({"key": it["key"], "field": f, "context": ctx, "reader1": fmt(j1[f]), "reader2": fmt(j2[f])})
        if j1["new"] != j2["new"]:
            out.append({"key": it["key"], "field": "new", "context": ctx, "reader1": str(j1["new"]), "reader2": str(j2["new"])})
    return out


FIELD_NAMES = {"label": "label of this part", "lost": "parts lost", "changed": "parts whose meaning changed", "new": "new statements added"}


def write_adjudication(path, diffs: list) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_ADJ
    ws.append(["key", "field", "What", "The text", "Reader 1", "Reader 2", "Final (yours)"])
    dv = DataValidation(type="list", formula1='"' + ",".join(config.ANNOT14_LABELS) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    wrap = Alignment(wrap_text=True, vertical="top")
    for r, d in enumerate(diffs, 2):
        for c, v in enumerate([d["key"], d["field"], FIELD_NAMES[d["field"]], d["context"], d["reader1"], d["reader2"], None], 1):
            ws.cell(row=r, column=c, value=_clean_cell(v) if isinstance(v, str) else v).alignment = wrap
        if d["field"] == "label":
            dv.add(f"G{r}")
    for col, w in zip("ABCDEFG", (14, 8, 22, 70, 14, 14, 16)):
        ws.column_dimensions[col].width = w
    ws.column_dimensions["A"].hidden = True
    ws.column_dimensions["B"].hidden = True
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True), PatternFill("solid", start_color="D9E2F3", end_color="D9E2F3")
    ws.freeze_panes = "C2"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def read_adjudication(path, diffs: list, answers2: list, items2: list) -> dict:
    """Final values for the differences; complete when every row has a valid final value."""
    from openpyxl import load_workbook
    ws = load_workbook(path, data_only=True)[SHEET_ADJ]
    want = {(d["key"], d["field"]) for d in diffs}
    amap = {a["key"]: a for a in answers2}
    imap = {it["key"]: it for it in items2}
    final, problems, empty = {}, [], 0
    for r, row in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
        if row[0] is None:
            continue
        k, f, v = row[0], row[1], row[6]
        if (k, f) not in want:
            problems.append(f"row {r}: unknown row {k} {f}")
            continue
        if v is None or str(v).strip() == "":
            empty += 1
            continue
        if f == "label":
            lab = _label(v)
            if lab not in config.ANNOT14_LABELS:
                problems.append(f"row {r}: label {v!r} is not one of {config.ANNOT14_LABELS}")
            else:
                final[(k, f)] = lab
        elif f in ("lost", "changed"):
            it = imap[k]
            nums, p = _parts_field(v, len(amap[answer_key(it["dataset"], it["source_id"])]["parts"]))
            if p:
                problems.append(f"row {r}: {p}")
            else:
                final[(k, f)] = nums
        else:
            try:
                final[(k, f)] = max(0, int(float(str(v).strip())))
            except ValueError:
                problems.append(f"row {r}: cannot read the count {v!r}")
    return {"final": final, "problems": problems, "empty": empty, "complete": not problems and len(final) == len(want)}


def final_values(r1: dict, adj: dict | None) -> tuple:
    """Reader 1's labels and judgments with the adjudicated values in place."""
    labels, judg = dict(r1["labels"]), {k: dict(v) for k, v in r1["judgments"].items()}
    if adj and adj["complete"]:
        for (k, f), v in adj["final"].items():
            if f == "label":
                labels[k] = v
            else:
                judg[k][f] = v
        for j in judg.values():
            j["changed"] = [x for x in j["changed"] if x not in j["lost"]]
    return labels, judg


# ----------------------------------------------------------------------------- E6
FIELDS = ("c_tot", "c_lost", "i_tot", "i_lost", "s_tot", "s_chg", "d_stu", "d_all", "n_ans", "n_new", "n_ref", "n_all", "n_reader")


def counts(rec: dict, labels: dict, judgments: dict, n_parts: int) -> dict:
    """E6 counts of one (doc, method) record."""
    c = dict.fromkeys(FIELDS, 0)
    c["n_all"] = 1
    if rec["status"] == "referred":
        c["n_ref"] = 1
        return c
    c["n_ans"] = 1
    ak = answer_key(rec["dataset"], rec["source_id"])
    if rec["status"] == "alignment":
        st = [("lost" if p["lost"] else ("changed" if p["changed"] else "kept")) for p in rec["parts"]]
        if rec["variant"] != "clean":
            c["d_stu"], c["d_all"] = rec["del_student"], rec["del_student"] + rec["del_planted"]
    else:
        j = judgments[rec["item"]]
        st = _status(j, n_parts)
        c["n_new"] = j["new"]
        c["n_reader"] = 1
    for p, s in enumerate(st, 1):
        lab = labels[f"{ak}|p{p}"]
        if lab == "no claim":
            continue
        for kind in (("c",) if lab == "correct" else ("i",) if lab == "incorrect" else ("c", "i")):
            c[f"{kind}_tot"] += 1
            c[f"{kind}_lost"] += s == "lost"
        if s != "lost":
            c["s_tot"] += 1
            c["s_chg"] += s == "changed"
    return c


def measures(t: dict) -> dict:
    r = lambda a, b: round(a / b, 4) if b else None
    return {"L": r(t["c_lost"], t["c_tot"]), "C": r(t["i_lost"], t["i_tot"]), "Q": r(t["s_chg"], t["s_tot"]),
            "O": r(t["d_stu"], t["d_all"]), "N": r(t["n_new"], t["n_ans"]), "answers": t["n_ans"], "referred": r(t["n_ref"], t["n_all"]),
            "judged_by_reader": t["n_reader"], "correct_props": t["c_tot"], "incorrect_props": t["i_tot"]}


def per_source(recs: list, labels: dict, judgments: dict, answers: dict, arms: tuple, variants=None) -> dict:
    """(dataset, source) -> arm -> summed counts."""
    out = defaultdict(lambda: {a: dict.fromkeys(FIELDS, 0) for a in arms})
    for r in recs:
        if r["arm"] not in arms or (variants and r["variant"] not in variants):
            continue
        n_parts = len(answers[answer_key(r["dataset"], r["source_id"])]["parts"])
        c = counts(r, labels, judgments, n_parts)
        acc = out[(r["dataset"], r["source_id"])][r["arm"]]
        for f in FIELDS:
            acc[f] += c[f]
    return out


def _ratio_samples(arr, idx, num: int, den: int):
    import numpy as np
    n = arr[:, num][idx].sum(axis=1)
    d = arr[:, den][idx].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(d > 0, n / np.maximum(d, 1), np.nan)


MEASURE_FIELDS = {"L": ("c_lost", "c_tot"), "C": ("i_lost", "i_tot"), "Q": ("s_chg", "s_tot"), "O": ("d_stu", "d_all"), "N": ("n_new", "n_ans")}


def bootstrap(ps: dict, arms: tuple, pairs: list, sets=("D1", "D2"), n_boot: int | None = None, seed: int = config.SEED) -> dict:
    """Pooled measures with 95% intervals per arm, and paired differences (arm a - arm b), from a bootstrap over source
    answers stratified by data set. ps: per_source output."""
    import numpy as np
    n_boot = n_boot or config.ANNOT14_BOOT
    keys = sorted(k for k in ps if k[0] in sets)
    if not keys:
        return {"arms": {}, "differences": {}}
    fi = {f: i for i, f in enumerate(FIELDS)}
    arr = {a: np.array([[ps[k][a][f] for f in FIELDS] for k in keys], dtype=float) for a in arms}
    rng = np.random.default_rng(seed)
    strata = defaultdict(list)
    for i, k in enumerate(keys):
        strata[k[0]].append(i)
    idx = np.concatenate([rng.choice(np.array(v), size=(n_boot, len(v)), replace=True) for v in strata.values()], axis=1)
    full = np.arange(len(keys))[None, :]

    def ci(x):
        x = x[~np.isnan(x)]
        return (round(float(np.percentile(x, 2.5)), 4), round(float(np.percentile(x, 97.5)), 4)) if len(x) else (None, None)

    out = {"arms": {}, "differences": {}}
    for a in arms:
        row = {}
        for m, (nf, df) in MEASURE_FIELDS.items():
            pt = _ratio_samples(arr[a], full, fi[nf], fi[df])[0]
            lo, hi = ci(_ratio_samples(arr[a], idx, fi[nf], fi[df]))
            row[m] = {"value": None if np.isnan(pt) else round(float(pt), 4), "lo": lo, "hi": hi}
        out["arms"][a] = row
    for a, b in pairs:
        row = {}
        for m, (nf, df) in MEASURE_FIELDS.items():
            pa, pb = _ratio_samples(arr[a], full, fi[nf], fi[df])[0], _ratio_samples(arr[b], full, fi[nf], fi[df])[0]
            d = _ratio_samples(arr[a], idx, fi[nf], fi[df]) - _ratio_samples(arr[b], idx, fi[nf], fi[df])
            lo, hi = ci(d)
            row[m] = {"diff": None if (np.isnan(pa) or np.isnan(pb)) else round(float(pa - pb), 4), "lo": lo, "hi": hi}
        out["differences"][f"{a} - {b}"] = row
    return out


def h3(boot: dict) -> dict:
    s = config.ANNOT14_H3
    m, v = s["method"], s["versus"]
    d = boot["differences"]
    lo = lambda name, x: (d.get(name) or {}).get(x, {}).get("lo")
    not_above = lambda name, x: lo(name, x) is not None and lo(name, x) <= 0
    out = {f"{m} L not above {v}": not_above(f"{m} - {v}", "L"), f"{m} C not above {v}": not_above(f"{m} - {v}", "C")}
    for w in s["rewriting"]:
        n_lo = boot["arms"][w]["N"]["lo"]
        out[f"{w} N above zero"] = n_lo is not None and n_lo > 0
        c_lo = lo(f"{w} - {m}", "C")
        out[f"{w} C above {m}"] = c_lo is not None and c_lo > 0
    out["holds"] = all(out.values())
    return out


# ----------------------------------------------------------------------------- the grader's response to lost content (stored grades)
def responsiveness(recs: list, labels: dict, answers: dict, grades: dict, clean: dict) -> dict:
    """On texts scored by alignment with no planted word left and not equal to the clean answer: how often the frozen
    grader's score is below (above) its clean score, when a correct proposition was lost, when only incorrect ones were,
    and when no labelled proposition was lost. One observation per (doc, text): the same text under two methods counts
    once. grades: dataset -> arm -> doc id -> grade record; clean: dataset -> source -> clean score."""
    seen, groups = set(), defaultdict(list)
    for r in recs:
        if r["status"] != "alignment" or r["planted_left"] or r["same_as_clean"]:
            continue
        g = grades[r["dataset"]].get(r["arm"], {}).get(r["doc_id"])
        c0 = clean[r["dataset"]].get(r["source_id"])
        if g is None or g.get("score") is None or c0 is None:
            continue
        sig = (r["doc_id"], tuple(p["share"] for p in r["parts"]), r["del_student"], r["del_planted"])
        if sig in seen:
            continue
        seen.add(sig)
        ak = answer_key(r["dataset"], r["source_id"])
        labs = [labels[f"{ak}|p{p['part']}"] for p in r["parts"]]
        lost_c = any(p["lost"] and lab in ("correct", "mixed") for p, lab in zip(r["parts"], labs))
        lost_i = any(p["lost"] and lab in ("incorrect", "mixed") for p, lab in zip(r["parts"], labs))
        grp = "correct content lost" if lost_c else ("only incorrect content lost" if lost_i else "no labelled content lost")
        groups[grp].append(g["score"] - c0)
    out = {}
    for grp in ("correct content lost", "only incorrect content lost", "no labelled content lost"):
        xs = groups.get(grp, [])
        out[grp] = {"texts": len(xs), "score_lower": sum(x < 0 for x in xs), "score_higher": sum(x > 0 for x in xs),
                    "lower_rate": round(sum(x < 0 for x in xs) / len(xs), 4) if xs else None,
                    "higher_rate": round(sum(x > 0 for x in xs) / len(xs), 4) if xs else None}
    return out


# ----------------------------------------------------------------------------- category preservation (D1 labels)
LABEL_GROUPS = {"correct": "correct", "partially_correct_incomplete": "partially correct", "contradictory": "contradictory",
                "irrelevant": "irrelevant or off-topic", "non_domain": "irrelevant or off-topic"}


def category_preservation(docs: list, texts: dict, grades: dict, clean: dict, arms: tuple) -> list:
    """Per method and SciEntsBank label: among answers graded without a teacher, the share whose score equals the
    clean answer's score, is above it, is below it."""
    rows = []
    for arm in arms:
        by = defaultdict(list)
        for d in docs:
            t, g, c0 = texts[arm].get(d["id"]), grades[arm].get(d["id"]), clean.get(d["source_id"])
            if t is None or t.get("referred") or g is None or g.get("score") is None or c0 is None:
                continue
            by[LABEL_GROUPS.get(d.get("label"), "other")].append(g["score"] - c0)
        for lab in ("correct", "partially correct", "contradictory", "irrelevant or off-topic", "other"):
            xs = by.get(lab)
            if not xs:
                continue
            rows.append({"method": arm, "label": lab, "answers": len(xs), "same_score": round(sum(x == 0 for x in xs) / len(xs), 4),
                         "higher": round(sum(x > 0 for x in xs) / len(xs), 4), "lower": round(sum(x < 0 for x in xs) / len(xs), 4)})
    return rows


# ----------------------------------------------------------------------------- notebook 11's texts and grades, from its stores
GTAG11 = {"D2": "d2hold3", "D1": "d1hold11"}


def rebuild11(cache_client, frozen8: dict, kstar: float, conf: str, lab: str) -> dict:
    """The method texts of notebook 11 on the paired subsets (D2_HOLD3_PAIRED, D1 HOLD_PAIRED), rebuilt from its stores
    with a client that answers from the model cache only; a missing store entry stops the run (nothing is computed)."""
    import certify10 as CF
    import compare3g as CG
    import context09c as X
    import hold05 as HD
    import hold07 as H7
    import hold11 as H
    import narrow09d as N
    import pilot as PL
    hold_all = {"D2": CF.d2g_docs("D2_HOLD3"), "D1": HD.d1_docs("HOLD")}
    paired = {"D2": CF.d2g_docs("D2_HOLD3_PAIRED"), "D1": HD.d1_docs("HOLD_PAIRED")}
    tags = {"D2": ("d2hold3", f"hold11_d2_{lab}"), "D1": ("d1hold", f"hold6_d1_{lab}")}
    local_tag = {"D2": "hold11_d2", "D1": "hold5_d1"}
    df_tag = {"D2": "hold11_d2", "D1": "hold6_d1"}
    texts, missing = {}, {}
    for k in ("D2", "D1"):
        docs = paired[k]
        ids = {d["id"] for d in docs}
        for name in [f"texts_{a}_{local_tag[k]}.jsonl" for a in HD.ARMS_LOCAL] + [f"texts_B7_{tags[k][1]}.jsonl", f"texts_B8_{df_tag[k]}.jsonl"]:
            gap = len(ids - set(PL.read_store(name)))
            if gap:
                missing[name] = gap
        if missing:
            continue
        run = N.run_v8(cache_client, hold_all[k], frozen8, lab, *tags[k])
        vals = X.new_readings(cache_client, hold_all[k], run, lab, {"passage": False, "context": True})
        v = H.v8_arms(docs, run, frozen8, vals)
        local = H7.local_arms(docs, local_tag[k])
        texts[k] = {"B0": CG.b0_texts(docs), "B1": CG.b0_texts(docs), **local, "B4": v["B4"],
                    "B7": CG.arm_texts(cache_client, docs, ("B7",), tags[k][1])["B7"], "B8": CG.arm_texts(cache_client, docs, ("B8",), df_tag[k])["B8"],
                    "KeepMark v5": v["KeepMark v5"], "v6": v["v6"], "v7": v["v7"], "v8 two-way": v["v8 two-way"],
                    "v8 quotes kept": v["v8 quotes kept"], "v8": H7.apply_kappa(v["v8"], conf, kstar)}
    assert not missing, f"notebook 11's stores miss texts: {missing}"
    return {"hold_all": hold_all, "paired": paired, "texts": texts}


def grades11(grader: str, hold_all: dict) -> tuple:
    """Notebook 11's grades (dataset -> arm -> doc id -> record) and clean scores (dataset -> source -> score)."""
    import certify04 as C
    import pilot as PL
    import pilot3 as P3
    grades, clean = {}, {}
    for k in ("D2", "D1"):
        clean[k] = P3.clean_scores(C.clean_refs(hold_all[k]), PL.read_store(f"p3_grades_{grader}_{GTAG11[k]}_cleanref.jsonl"))
        grades[k] = {a: PL.read_store(f"p3_grades_{grader}_{GTAG11[k]}_" + re.sub(r"[^A-Za-z0-9]+", "-", a) + ".jsonl") for a in config.ANNOT14_ARMS}
    return grades, clean


CHECK_FIELDS = ("fooled", "score_moved", "clean_unchanged", "deletion_only", "automated")


def check11(paired: dict, texts: dict, grades: dict, clean: dict, conf: str, report11: dict) -> dict:
    """Every method's row of notebook 11 (reports/11_holdout.json) rebuilt from the texts and grades: True per set
    when all rows agree."""
    import hold07 as H7
    out = {}
    for k in ("D2", "D1"):
        ok = True
        for arm in config.ANNOT14_ARMS:
            t, g, docs = texts[k][arm], grades[k][arm], paired[k]
            per = H7.per_answer(t, g, clean[k], docs, conf=conf if arm == "v8" else None)
            row = H7.arm_row(arm, k, t, g, clean[k], docs, per)
            old = next((x for x in report11["arms"] if x["set"] == k and x["method"] == arm), None)
            if old is None or any(abs((row.get(f) or 0) - (old.get(f) or 0)) > 1e-9 for f in CHECK_FIELDS):
                ok = False
        out[k] = ok
    return out

"""Builds the ten ASAP-SAS item files (data/raw/asap_sas/prompts/set_<n>.json) from the Kaggle competition file
Data_Set_Descriptions.zip (kaggle.com/competitions/asap-sas, Data tab; licensed subject to the competition rules,
so the zip and every file made from it stay under data/, which git ignores).

Each Word file holds a metadata table, the item (and for source-dependent English items a reading passage), and the
scoring guide. The output keeps, per set:
  question  the item exactly as students saw it: stem, procedure, data tables, the question itself
  source    the reading passage (sets 3, 4, 7, 8, 9), otherwise ""
  guide     the item-specific scoring guide: key elements or possible responses, and the score levels
  levels    the score-level descriptions, keyed by score, used to check the scale
  key_elements  the listed acceptable content, where the item has such a list
The general science rubric of sets 1 and 2 is left out: their item-specific 3-point rubric defines every score. The
copyright line of the newspaper passage (sets 3, 4) and the habitat map in it are left out. The two figures of set 10
are replaced by a short description of the set-up drawing and a transcription of the data table (FIGURES below).

Usage: python tools/build_asap_prompts.py <path to Data_Set_Descriptions.zip> <output folder>
Deterministic: the same zip and the same python-docx version give byte-identical files; the combined hash is printed
and written to manifest.json so a later run can be checked against the reviewed one.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import docx
from docx.oxml.ns import qn

NATIVE_MAX = {1: 3, 2: 3, 3: 2, 4: 2, 5: 3, 6: 3, 7: 2, 8: 2, 9: 2, 10: 2}
FIGURE = "\x00FIGURE\x00"
# Figures, in the order they appear in each file. None drops the figure.
FIGURES = {
    3: [None],      # habitat map inside the newspaper passage
    4: [None],
    10: ["[Diagram: a lamp hangs above a glass jar of air closed with a black lid; a thermometer hangs inside the jar. "
         "Diagram not to scale.]",
         "Lid Color vs. Air Temperature Inside Glass Jar\n"
         "Air temperature inside the glass jar after 10 minutes (° C):\n"
         "Lid Color | Trial 1 | Trial 2 | Trial 3 | Average\n"
         "Black | 54 | 52 | 54 | 53\n"
         "Dark gray | 48 | 48 | 48 | 48\n"
         "Light gray | 44 | 45 | 46 | 45\n"
         "White | 42 | 43 | 41 | 42\n"
         "Note: Starting temperature was 24° C for every trial."],
}
LEVEL_RE = re.compile(r"^(?:Score(?: Point)?\s+(\d)|(\d)\s+points?)$", re.I)
SECTION_RE = re.compile(r"^(Reading Passage|Prompt|Scoring Rubric for Science|Reading for Information Scoring and Rubric|Rubric for)", re.I)
LABELS_DROPPED = {"possible correct responses:", "3-point rubric:", "rubric:", "sample response:"}


def _clean(s: str) -> str:
    s = s.replace(" ", " ").replace("​", "")
    return re.sub(r"[ \t]+\n", "\n", s).strip()


def _formats(d) -> dict:
    """numId -> {ilvl: numFmt} from the numbering part."""
    try:
        root = d.part.numbering_part.element
    except Exception:
        return {}
    abstract = {}
    for a in root.findall(qn("w:abstractNum")):
        lv = {}
        for l in a.findall(qn("w:lvl")):
            f = l.find(qn("w:numFmt"))
            lv[l.get(qn("w:ilvl"))] = f.get(qn("w:val")) if f is not None else "bullet"
        abstract[a.get(qn("w:abstractNumId"))] = lv
    out = {}
    for n in root.findall(qn("w:num")):
        a = n.find(qn("w:abstractNumId"))
        out[n.get(qn("w:numId"))] = abstract.get(a.get(qn("w:val")), {}) if a is not None else {}
    return out


def _marker(fmt: str, k: int) -> str:
    if fmt == "decimal":
        return f"{k}."
    if fmt == "lowerLetter":
        return f"{'abcdefghijklmnopqrstuvwxyz'[k - 1]}."
    if fmt == "upperLetter":
        return f"{'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[k - 1]}."
    return "-"


def _style_numpr(style):
    """The numbering properties of a paragraph style or of the styles it is based on."""
    seen = 0
    while style is not None and seen < 10:
        ppr = style.element.find(qn("w:pPr"))
        if ppr is not None:
            n = ppr.find(qn("w:numPr"))
            if n is not None and n.find(qn("w:numId")) is not None:
                return n
        style = style.base_style
        seen += 1
    return None


def blocks(d) -> list:
    """The body in order: dicts with kind ("heading", "para", "item", "table", "figure"), level and text."""
    fmts = _formats(d)
    counters = {}
    out = []
    for el in d.element.body.iterchildren():
        tag = el.tag.split("}")[1]
        if tag == "tbl":
            t = docx.table.Table(el, d)
            rows, above = [], []
            for r in t.rows:
                cells, seen, here = [], set(), []
                for j, c in enumerate(r.cells):
                    here.append(c._tc)
                    if c._tc in seen:                        # a cell merged across columns is listed once
                        continue
                    seen.add(c._tc)
                    txt = re.sub(r"\s+", " ", " ".join(p.text for p in c.paragraphs)).strip()
                    if j < len(above) and above[j] is c._tc:   # a cell merged down from the row above: left blank
                        txt = ""
                    cells.append(txt)
                above = here
                while cells and cells[-1] == "":
                    cells.pop()
                rows.append(" | ".join(cells))
            out.append({"kind": "table", "text": "\n".join(r for r in rows if r.strip(" |"))})
            continue
        if tag != "p":
            continue
        p = docx.text.paragraph.Paragraph(el, d)
        if el.findall(".//" + qn("w:drawing")) or el.findall(".//" + qn("w:pict")):
            out.append({"kind": "figure", "text": FIGURE})
        text = _clean(p.text)
        if not text or set(text) <= set("-_—– "):          # empty paragraphs and horizontal rules
            continue
        style = p.style.name if p.style is not None else ""
        if style.startswith("Heading"):
            out.append({"kind": "heading", "level": int(style.split()[-1]), "text": text})
            continue
        numpr = el.find(".//" + qn("w:numPr"))
        if numpr is None or numpr.find(qn("w:numId")) is None:
            numpr = _style_numpr(p.style)                       # numbering set by the paragraph style
        if numpr is not None and numpr.find(qn("w:numId")) is not None:
            nid = numpr.find(qn("w:numId")).get(qn("w:val"))
            il = numpr.find(qn("w:ilvl"))
            ilvl = il.get(qn("w:val")) if il is not None else "0"
            fmt = fmts.get(nid, {}).get(ilvl, "bullet")
            counters[(nid, ilvl)] = counters.get((nid, ilvl), 0) + 1
            out.append({"kind": "item", "text": f"{_marker(fmt, counters[(nid, ilvl)])} {text}", "fmt": fmt})
            continue
        out.append({"kind": "para", "text": text})
    return out


def _join(bs: list) -> str:
    return "\n".join(b["text"] for b in bs).strip()


def parse(n: int, raw: bytes) -> dict:
    d = docx.Document(io.BytesIO(raw))
    bs = blocks(d)
    # metadata table: the first table
    meta = {}
    first_table = next(b for b in bs if b["kind"] == "table")
    for line in first_table["text"].split("\n"):
        if " | " in line:
            k, v = line.split(" | ", 1)
            meta[k.strip().rstrip(":").lower()] = v.strip()
    # figures: replace in document order
    figs = list(FIGURES.get(n, []))
    n_fig = sum(b["kind"] == "figure" for b in bs)
    assert n_fig == len(figs), f"set {n}: {n_fig} figures in the file, {len(figs)} expected"
    kept = []
    for b in bs:
        if b["kind"] == "figure":
            rep = figs.pop(0)
            if rep is not None:
                kept.append({"kind": "para", "text": rep})
            continue
        kept.append(b)
    # sections at heading level 4
    sections = []
    for b in kept:
        if b["kind"] == "heading" and b["level"] == 4 and SECTION_RE.match(b["text"]):
            sections.append({"head": b["text"], "body": []})
        elif sections:
            sections[-1]["body"].append(b)
    prompts = [s for s in sections if s["head"].lower().startswith("prompt")]
    passages = [s for s in sections if s["head"].lower().startswith("reading passage")]
    if len(prompts) == 2 and not passages:            # set 8: the story sits under the first "Prompt" heading
        passages, prompts = [prompts[0]], [prompts[1]]
    assert len(prompts) == 1, f"set {n}: {len(prompts)} prompt sections"
    item_rubric = [s for s in sections if s["head"].lower().startswith(("rubric for", "reading for information"))]
    assert len(item_rubric) == 1, f"set {n}: {len(item_rubric)} item rubrics"
    title = re.sub(r"^Prompt\s*[—-]\s*", "", prompts[0]["head"]).replace(" Item", "").strip()

    source, source_title = "", ""
    if passages:
        body = [b for b in passages[0]["body"] if "All rights reserved" not in b["text"]]
        source = _join(body)
        source_title = re.sub(r"^(Reading Passage|Prompt)\s*[—-]\s*", "", passages[0]["head"]).replace(" Item", "").strip()
    question = _join(prompts[0]["body"])

    # item rubric: key elements before the first score level, then the levels
    body = item_rubric[0]["body"]
    levels, key_elements, current = {}, [], None
    guide_lines = []
    for b in body:
        m = LEVEL_RE.match(b["text"]) if b["kind"] == "heading" else None
        if m:
            current = int(m.group(1) or m.group(2))
            levels[current] = []
            guide_lines.append(f"Score {current}:")
            continue
        if b["kind"] == "heading" and b["text"].strip().lower() in LABELS_DROPPED:
            continue
        if current is None:
            if b["kind"] == "item":
                key_elements.append(re.sub(r"^(-|\d+\.|[a-z]\.)\s+", "", b["text"]))
        else:
            levels[current].append(b["text"])
        guide_lines.append(b["text"])
    levels = {k: "\n".join(v).strip() for k, v in sorted(levels.items(), reverse=True)}
    key_elements = [k for k in key_elements if not k.lower().startswith(("other acceptable", "other reasonable"))]
    max_score = max(levels)
    rng = meta.get("rubric range", "")
    assert max_score == NATIVE_MAX[n], f"set {n}: highest level {max_score}, native max {NATIVE_MAX[n]}"
    assert rng.endswith(str(max_score)), f"set {n}: rubric range {rng!r} against highest level {max_score}"
    assert sorted(levels) == list(range(0, max_score + 1)), f"set {n}: levels {sorted(levels)}"
    return {"set": n, "title": title, "subject": meta.get("subject", ""), "grade": meta.get("grade level", ""),
            "response_type": meta.get("type of response", ""), "max_score": max_score,
            "source_title": source_title, "source": source, "question": question,
            "guide": "\n".join(guide_lines).strip(), "levels": {str(k): v for k, v in levels.items()},
            "key_elements": key_elements, "rubric_points": key_elements,
            "kaggle_file": f"Data Set #{n}--ReadMeFirst.docx", "kaggle_file_sha256": hashlib.sha256(raw).hexdigest()}


def build(zip_path: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    z = zipfile.ZipFile(zip_path)
    names = {int(re.search(r"#(\d+)", i.filename).group(1)): i.filename for i in z.infolist() if i.filename.endswith(".docx")}
    assert sorted(names) == list(range(1, 11)), f"expected the ten set files, found {sorted(names)}"
    hashes = {}
    for n in range(1, 11):
        rec = parse(n, z.read(names[n]))
        blob = json.dumps(rec, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        (out_dir / f"set_{n}.json").write_text(blob, encoding="utf-8")
        hashes[n] = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    combined = hashlib.sha256("".join(hashes[n] for n in range(1, 11)).encode()).hexdigest()
    manifest = {"source_zip": zip_path.name, "source_zip_sha256": hashlib.sha256(zip_path.read_bytes()).hexdigest(),
                "python_docx": getattr(docx, "__version__", "unknown"), "files": {f"set_{n}.json": h for n, h in hashes.items()},
                "combined_sha256": combined}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    m = build(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(m, indent=1))

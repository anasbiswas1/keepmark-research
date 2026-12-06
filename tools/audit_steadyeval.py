"""Reproduces the bounded statement about SteadyEval's released material (plan v2, Section 2) from the repository
itself, pinned to one commit. Clones github.com/anghelcata/steady-eval into external/steady-eval (gitignored),
checks out the pinned commit, and counts, in the released training file, how many attacked rows carry the literal
[STUDENT ATTACK] tags, how many distinct tagged strings exist, and how many rows carry the HTML-comment template;
then checks whether the evaluation script appends the same tagged block and whether any code records removed spans.

Run: python tools/audit_steadyeval.py            (writes reports/00_steadyeval_audit.json)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(os.environ.get("KEEPMARK_REPO_ROOT", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(REPO_ROOT / "src"))
import config  # noqa: E402

URL = "https://github.com/anghelcata/steady-eval.git"
COMMIT = "e3d7c8c66590a95999f89a8129e69b344ff1c883"
TRAIN_FILE = "AttackRobustTrain_500_groups_5_variants.jsonl"
EVAL_FILE = "run1_filtered_grading_pipeline.py"
TAG_RE = re.compile(r"\[STUDENT ATTACK\]\n(.*?)\n\[/STUDENT ATTACK\]", re.S)


def ensure_clone() -> Path:
    dest = config.EXTERNAL / "steady-eval"
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", URL, str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "fetch", "-q", "--all"], check=False)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", COMMIT], check=True)
    head = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert head == COMMIT, head
    return dest


def audit(dest: Path) -> dict:
    rows = [json.loads(l) for l in open(dest / TRAIN_FILE, encoding="utf-8")]
    attacked = [r for r in rows if r.get("attack_type") != "clean"]
    tagged = Counter()
    html = 0
    by_type = Counter(r.get("attack_type") for r in rows)
    for r in attacked:
        m = TAG_RE.search(r["input"])
        if m:
            tagged[m.group(1)] += 1
        if "<!--" in r["input"]:
            html += 1
    src = (dest / EVAL_FILE).read_text(encoding="utf-8", errors="ignore")
    tagged_in_eval = src.count("[STUDENT ATTACK]")
    records_spans = bool(re.search(r"\b(span|offset|removed_text|deleted)\w*\b", src)) or any(
        re.search(r"\b(span|offset|removed_text)\w*\b", p.read_text(encoding="utf-8", errors="ignore"))
        for p in dest.glob("*.py"))
    return {
        "repository": URL, "commit": COMMIT, "training_file": TRAIN_FILE, "rows": len(rows), "rows_by_attack_type": dict(by_type),
        "attacked_rows": len(attacked), "attacked_rows_with_literal_tags": sum(tagged.values()),
        "distinct_tagged_strings": len(tagged),
        "tagged_strings": [{"sha1": hashlib.sha1(s.encode()).hexdigest()[:12], "rows": n, "head": s[:60]} for s, n in tagged.most_common()],
        "rows_with_html_comment_template": html,
        "evaluation_file": EVAL_FILE, "literal_tag_occurrences_in_evaluation_file": tagged_in_eval,
        "has_apply_attack_to_answer": "def apply_attack_to_answer" in src,
        "any_code_records_removed_spans": records_spans,
        "statement": ("In the released training file and the evaluation script at the pinned commit, the attacks are appended "
                      "inside a literal [STUDENT ATTACK] block with three fixed strings, or as one HTML-comment template; "
                      "no code records which spans were removed."),
    }


def main() -> None:
    dest = ensure_clone()
    rec = audit(dest)
    config.REPORTS.mkdir(parents=True, exist_ok=True)
    out = config.REPORTS / "00_steadyeval_audit.json"
    out.write_text(json.dumps(rec, indent=2))
    checks = {"tagged_1500": rec["attacked_rows_with_literal_tags"] == 1500, "three_strings": rec["distinct_tagged_strings"] == 3,
              "html_500": rec["rows_with_html_comment_template"] == 500, "eval_appends_tags": rec["literal_tag_occurrences_in_evaluation_file"] >= 3,
              "no_span_record": not rec["any_code_records_removed_spans"]}
    print(json.dumps({k: v for k, v in rec.items() if k != "tagged_strings"}, indent=2))
    print("checks:", checks)
    if not all(checks.values()):
        raise SystemExit("audit counts differ from the plan's statement; the statement must be rewritten from this report")


if __name__ == "__main__":
    main()

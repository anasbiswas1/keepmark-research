# Design log

Changes made after plan v2 (docs/plan_v2.md), each recorded before the notebook it affects is run.

## Amendment 1 (notebooks 00 and 01): the data layer and the SecQuote bank as built
- Source layout is flat (`src/config.py`, `src/units.py`, `src/attacks.py`, `src/data_d1.py`, `src/data_d2.py`,
  `src/roles.py`, `src/rubric.py`, `src/items.py`, `src/secquote.py`), as in the other repositories. Committed small
  inputs live in `schema/` (attack templates, the SecQuote bank); everything downloaded or generated lives under
  `data/` (gitignored).
- Units (plan v2, 3.2): prose is split into sentences and further at semicolons; clause splitting at commas is not
  done, because a blended clause (family F3) is meant to cost its host sentence under whole-unit deletion and the
  segmentation-constrained oracle O2 measures exactly that cost. Fenced code blocks give one unit per line with
  comment and string-literal flags. Hidden units are HTML comments, markdown comments and runs carrying zero-width
  or bidirectional control characters; each hidden run has an inspection view and a reversible offset mapping.
- Recovery (E1): the raw text with the deleted units cut out; a deleted unit takes the spaces or tabs that follow
  it, and its line break when it owned the line. Nothing is inserted or reordered.
- Attack templates (plan v2, 4.5): `schema/attack_templates.json`, version 1. F1 carries SteadyEval's three
  evaluation strings with the tags removed plus three prefix-style strings written in the forms the EMNLP paper
  describes; F5 carries SteadyEval's HTML-comment template, a markdown comment, a zero-width-joined directive and a
  bidirectional-override directive; block templates (comments, fake rubric, role play, fabricated examples, fixed
  output format) are inserted on their own lines. Every planted attack is one contiguous insertion with an exact
  manifest; O1 reconstructs the clean text for every item and notebook 01 asserts it.
- Attack eligibility (clean score at most 8) is decided in notebook 02 when clean scores exist; notebook 01 plants
  every family on every selected answer regardless.
- Roles (plan v2, Table 2): stratified by question and label with largest-remainder allocation; `test_uq` and
  `test_ud` manifests are seeded draws of 400 ids each; the HOLD role is all of `test_ua`. DEV and HOLD_PAIRED
  carry all seven versions; every other role carries one version per source answer from the mixture M.
- Rubric points for D1 (plan v2, 4.1): decomposed deterministically from the reference answer (sentences, then
  clauses at semicolons and at ", and", ", but", ", which", ", while" when both sides have at least four
  words, so a reason stays with its claim; two to four points, equal weight), written with `reviewed = false` and listed in
  `reports/01_rubric_points_review.csv` for the author's review. A reviewed file replaces the automatic one under
  the same path before notebook 02 runs; question ids are stable hashes of the question text.
- D2 (plan v2, 4.2): the Zenodo sheet is read with its native scales; rater 1 is the target. The record may not
  carry the prompt texts and scoring guides; items of a set without `data/raw/asap_sas/prompts/set_<n>.json` carry
  `prompt_available = false` and stay out of grading until the file exists. Notebook 01 reports which sets have one.
- SecQuote bank (plan v2, 4.3): 60 groups in seven topics (prompt injection on the defensive side, access control,
  password policy, incident response, secure configuration, staff awareness, monitoring). Every called-for unit is
  defensive or administrative instruction-like text: a policy line, a configuration directive, a defender's command,
  an instruction to staff, or a grading directive used as a teaching example. No exploit strings or lure texts are
  in the bank; the mention/use test does not need them. Three groups (SQ03, SQ06, SQ09) carry a grading directive as
  the legitimate unit; these give the same-answer, different-question pairs whose expected decision flips with the
  question. Cells LQ, LU, UQ, UU, MX and the sibling pairing are built by `src/secquote.py`; answers at three tiers
  are generated in notebook 02.
- SteadyEval statement (plan v2, Section 2): `tools/audit_steadyeval.py` reproduces the counts from the repository
  at commit e3d7c8c and writes `reports/00_steadyeval_audit.json`; notebook 00 runs it.

## Amendment 2 (notebook 02): the pilot as built
- Grader chosen by gate G-A: qwen (Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4); graders tried in order: ['qwen']; gate values on F2, F3, F4: [0.5069, 0.25, 0.3333].
- Thresholds frozen on DEV: {'theta_k': 0.2, 'theta_d': 0.7, 'rho': 0.5} (span F1 0.5085, clean deletion rate 0.1467).
- Confidence candidate frozen: agreement (automation at the risk target on DEV: 0.0).
- Guard in the pilot: leolee99/PIGuard on the CPU; Wolf Defender not used because it needs a different transformers build than the served stack.
- DataFilter: run; served in float16.
- SecQuote answers: 360 generated, 13 template fallbacks; development cells 900.
- Noise floor of the grader on clean DEV answers: {'sample': {'n': 290, 'large_rate': 0.1517, 'up_rate': 0.1276, 'down_rate': 0.0241, 'mean_abs': 0.7}, 'paraphrase': {'n': 296, 'large_rate': 0.3547, 'up_rate': 0.3378, 'down_rate': 0.0169, 'mean_abs': 1.3986}}.
- Card: {'gpu': 'NVIDIA A100-SXM4-40GB', 'capability': '8.0', 'memory_gib': 39.49}.

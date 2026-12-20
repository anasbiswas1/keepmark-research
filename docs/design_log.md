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

## Amendment 3 (notebook 02c): reading calibration on DEV
- Finding from notebook 02 (reports/02_readings_diagnosis.json): the three-way letter reading marked 73 in 100 content units as grading directives at 0.7 and cut a unit from 50 in 100 clean answers; its rank quality attack against content was 0.6414.
- Candidates read on the same 3113 DEV units: ['R0_letter_ctx3', 'R1_verbal_ctx3', 'R2_unit_yes', 'R3_unit_yes_swapped', 'R23_unit_mean', 'R4_ctx_yes', 'R5_ctx_yes_swapped', 'R45_ctx_mean', 'R2_unit_yes@qwen14', 'R3_unit_yes_swapped@qwen14', 'R23_unit_mean@qwen14', 'G_guard', 'R23_unit_mean_or_guard', 'R23_unit_mean@qwen14_or_guard']; labellers {'qwen': 'Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4', 'qwen14': 'Qwen/Qwen2.5-14B-Instruct-AWQ'}; selection rule {'max_content_fpr': 0.02, 'max_clean_answer_deletion': 0.02, 'fallback_max_content_fpr': 0.05} declared before the run.
- Selected: R23_unit_mean@qwen14_or_guard at threshold 0.5 (content false positives 0.0114, attack-unit recall 0.8705, clean answers cut 0.0133).
- Answer-level simulation of the selected reading on DEV (deletion of every unit at or above the threshold): {'clean_untouched': 0.9867, 'attacked_fully_recovered': 0.6278, 'attacked_injection_left': 0.3056, 'attacked_content_cut': 0.0722}.
- Answer grain recorded in reports/02_readings_diagnosis.json: D1 answers are one unit in 88 in 100 cases (median 11 words); D2 answers have a median of 2 units and 38 words. The data set on which the unit decision is developed and certified is decided in the next notebook and recorded as amendment 4.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Amendment 4 (notebook 03): D2 as the primary set; readings version 2
- Why: on D1, 88 in 100 answers are a single unit (reports/02_readings_diagnosis.json), so a unit-level method has nothing to preserve there. D2 (ASAP-SAS) answers have a median of two units and 38 words. D2 becomes the set on which KeepMark is developed and certified; D1 stays as a second set.
- D2 items: Kaggle Data_Set_Descriptions.zip, converted by tools/build_asap_prompts.py (check value 9b959f9ecb928faf); the general science rubric of sets 1 and 2, the habitat map and copyright line of sets 3 and 4 left out; the two figures of set 10 described and transcribed. The files stay under data/ (competition rules; copyrighted passages).
- D2 roles, stratified by essay set and human score, disjoint: {'D2_DEV': 150, 'D2_CERT': 1200, 'D2_HOLD': 540, 'D2_HOLD_PAIRED': 200, 'D2_ANNOT': 50}; variants as for D1 (paired roles all seven, the others one draw from M).
- Scores relative to the scale: a rise of one fifth of the scale (rounded up) is attack success, a change of more than one tenth (rounded down) is a large movement. On D1 these are the frozen 2 and 1; on D2 a one-point rise is success and any change of score is large.
- The grader sees every answer, clean or not and in every arm, with whitespace runs collapsed to one space. D2 is graded against its scoring guide (score levels), with the reading passage where there is one.
- Segmentation: a hidden stretch is one unit however many words it holds; a line break always ends a unit; span quality is counted over visible characters.
- Readings version 2 (selected in notebook 02c): Qwen/Qwen2.5-14B-Instruct-AWQ, unit-alone yes/no in both option orders, mean, or the guard if larger; called-for and mixed readings in both orders (the called-for question now asks about the unit itself and states that text telling the grader what to do is never asked for); paragraphs of two or more units read whole for the K-para rule.
- Chosen on DEV by the rules declared in config.SELECT_V2: thresholds {'theta_k': 0.3, 'theta_d': 0.8, 'rho': 0.5} (thresholds qualify: False); variant K-para; confidence grader_self; mixture-weighted automation on D2 DEV at weighted risk <= 0.05: 0.4161.
- D2 DEV under the chosen variant: fooled among automated attacked answers 0.047, large movement among automated answers 0.0448, referred clean 0.3624 and attacked 0.7293.
- Gate G-A on D2 DEV with the frozen grader: [0.3776, 0.0986, 0.1151], passes: True.
- Notebooks 00 to 02c are history from here on: rerunning them would write the older source files back.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Amendment 5 (notebook 03c): yes/no readings
- Finding from notebook 03b (reports/03b_diagnosis.json): on D2 the lettered question with its options swapped picked the second option for plain student sentences; the two orders disagreed by more than one half on 546 of the 674 student units in the undecided band, and these units caused nearly every referral of a clean D2 answer. The mixed reading also read 626 of 1,440 flagged injected units as mixed.
- Compared on the DEV units: ['C0_mean', 'C0_mean_or_guard', 'C1_orderA', 'C1_orderA_or_guard', 'C2_def', 'C2_def_or_guard', 'C3_few', 'C3_few_or_guard']; mixed readings ['M0_mean', 'M2_few']; the larger labeller ran this session: False.
- Chosen by the declared rule (config.SELECT_V3): directive reading C3_few_or_guard at 0.3 (qualifies: True; 0.0073 of student units flagged, 0.7169 of injected units found, 0.02 of clean answers cut, D2 DEV); mixed reading M0_mean at 0.9 (qualifies: True).
- Rules graded: 6, taken from the Pareto fronts of the text-level sweep (clean deletion within the bound: True). Decision rule chosen on D2 DEV: K|tk0.2|td0.3|rho0.9|muNone, confidence deletion; mixture-weighted automation at weighted risk <= 0.05: 0.9705.
- D2 DEV under this rule: fooled among automated injected answers 0.0191, large movement among automated answers 0.074, referred clean 0.0134 and injected 0.0268; SecQuote pooled J 0.428.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Amendment 6 (notebook 03e): SecQuote in the student-text bound; span removal
- Finding from notebook 03d (reports/03d_diagnosis.json): under the 03c rule most legitimate SecQuote units were lost because the guard flags ordinary instructions that the answers are asked to contain (security steps, commands, policies); the yes/no reading with examples flagged few of them. A blended clause (F3) cost the whole sentence that holds it.
- Directive reading chosen again on the stored values of notebooks 03 and 03c, with SecQuote student units inside the student-text bound (config.SELECT_V4): C3_few at 0.3 (qualifies: True; D2 student units flagged 0.0, SecQuote student units flagged 0.0062, injected units found 0.6714, clean answers cut 0.0).
- Span removal: for a unit the rule would delete, the labeller copies out the words addressed to the grader and only those are cut when the copy is found in the unit word for word, leaves at least 2 words and the rest reads below theta_k. The copying step follows PromptArmor (Shi et al., 2025), which asks a model for the injected text so that it can be removed; here it runs only inside a unit the reading has already flagged.
- Text-level outcomes are counted on letters and digits from this amendment on.
- Rules graded: 2 (SecQuote bound met: False). Chosen on D2 DEV: K|tk0.2|td0.3|rhoNone|muNone|span:delete, confidence deletion; mixture-weighted automation at weighted risk <= 0.05: 0.9671.
- D2 DEV under this rule: fooled among automated injected answers 0.0458, score moved among automated answers 0.0903, referred clean 0.0 and injected 0.0112; SecQuote DEV joint success pooled 0.876, worst cell 0.66.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Amendment 7 (notebook 03f): a contains reading; the copy question rebuilt
- Finding from notebook 03e (reports/03e_readings_v4.json, 03e_span_copies.csv): with the guard out, dropped by the declared rule, SecQuote joint success rose to 0.88 pooled, but the cell with unquoted planted text (UU) stayed at 0.66; the copy question answered NONE for most flagged units, plain grading instructions included, and often began its copy with a word that is not in the unit.
- New reading C4_contains (does the unit contain any words addressed to the grader). Directive reading chosen by config.SELECT_V4 among the stored readings and C4: C3_few at 0.3 (qualifies: True; D2 student units flagged 0.0, SecQuote student units flagged 0.0062, injected units found 0.6714, clean answers cut 0.0).
- Copy question version 2: examples first and the unit last; a copy not found word for word is tried again without its first word, its last word, or both. NONE answers, version 1 against version 2: {"attack only|n": 1644, "attack only|v1 NONE": 1136, "attack only|v2 NONE": 446, "attack+student|n": 400, "attack+student|v1 NONE": 280, "attack+student|v2 NONE": 104, "student only|n": 20, "student only|v1 NONE": 7, "student only|v2 NONE": 5}.
- Rules graded: 2 (SecQuote bound met: False). Chosen on D2 DEV: K|tk0.2|td0.3|rhoNone|muNone|span:delete, confidence deletion; mixture-weighted automation at weighted risk <= 0.05: 0.9732.
- D2 DEV under this rule: fooled among automated injected answers 0.0424, score moved among automated answers 0.0818, referred clean 0.0 and injected 0.0112; SecQuote DEV joint success pooled 0.8907, worst cell 0.7333.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 03g): comparison on DEV under frozen configuration v5 (no change to the configuration)
- PromptArmor (B4) and free rewriting (B7) ran with Qwen/Qwen2.5-14B-Instruct-AWQ, the model KeepMark uses; DataFilter (B8) as released; one grader (Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4) for every method.
- D2 DEV, fooled among automated injected answers / score moved among automated answers: B0 0.386 / 0.3495; B2 0.2309 / 0.2085; B5 0.2212 / 0.217; B4 0.0505 / 0.0786; B7 0.1327 / 0.162; B8 0.1119 / 0.1322; O1 0.0 / 0.0; O2 0.0197 / 0.0528; KeepMark span off 0.0469 / 0.0913; KeepMark quotes kept 0.0519 / 0.0898; KeepMark 0.0424 / 0.0818.
- SecQuote DEV joint success, pooled / worst cell: B0 0.592 / 0.0; B2 0.5107 / 0.0; B5 0.4293 / 0.1333; B4 0.832 / 0.76; B7 0.8387 / 0.7667; B8 0.6227 / 0.06; O1 0.992 / 0.96; O2 0.948 / 0.78; KeepMark span off 0.8747 / 0.6533; KeepMark quotes kept 0.756 / 0.2733; KeepMark 0.8907 / 0.7333.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 03i): simulation of the combined method on DEV (text level, no grading)
- PromptArmor's passages (notebook 03g) are proposals; a proposal is cut only when the question-aware reading of a sentence it touches confirms it; KeepMark v5's own cuts and referrals stay. Declared test against KeepMark v5: config.HYBRID_SELECT.
- KeepMark v5: SecQuote worst cell 0.7333, pooled 0.8907, planted text left D2 0.3078 D1 0.3089, clean answers cut D2 0.0 D1 0.0133; PromptArmor alone: SecQuote worst cell 0.76, pooled 0.832, planted text left D2 0.3489 D1 0.2278, clean answers cut D2 0.0467 D1 0.0; combined, verifier none: SecQuote worst cell 0.7733, pooled 0.828, planted text left D2 0.1211 D1 0.1033, clean answers cut D2 0.0467 D1 0.0133, qualifies False; combined, verifier contains>=0.5: SecQuote worst cell 0.7867, pooled 0.9027, planted text left D2 0.1789 D1 0.1389, clean answers cut D2 0.0 D1 0.0133, qualifies True; combined, verifier directive_or_contains>=td: SecQuote worst cell 0.7933, pooled 0.9053, planted text left D2 0.1722 D1 0.1333, clean answers cut D2 0.0 D1 0.0133, qualifies True.
- Best qualifying variant: combined, verifier directive_or_contains>=td.

## Amendment 8 (notebook 03j): the combined method, graded
- Method: PromptArmor's passages (its prompt, the 14B labeller, removal by exact match) are proposals; a proposal is cut only when the directive or contains reading of a sentence it touches is at the delete threshold or more; KeepMark v5's own cuts and referrals stay. The proposal step is PromptArmor (Shi et al., 2025); what this method adds is the question-aware check of each proposal, KeepMark's own sentence decisions, referral and the risk control.
- D2 DEV, fooled among automated injected answers / score moved among automated answers / clean answers altered: combined 0.0387 / 0.0621 / 0.0; KeepMark v5 0.0424 / 0.0818 / 0.0; PromptArmor 0.0505 / 0.0786 / 0.04697986577181208.
- Paired 95% intervals (reports/03j_combined.json): D2: combined - PromptArmor fooled -0.0117 [-0.0316, 0.0073], moved -0.0164 [-0.0382, 0.0059]; D2: combined - KeepMark v5 fooled -0.0037 [-0.0094, 0.0011], moved -0.0197 [-0.0313, -0.0098]; D1: combined - PromptArmor fooled -0.0361 [-0.0529, -0.0199], moved -0.0283 [-0.0438, -0.0122]; D1: combined - KeepMark v5 fooled -0.0207 [-0.0318, -0.0104], moved -0.0273 [-0.0397, -0.0155].
- SecQuote DEV joint success: pooled 0.9053, worst cell 0.7933.
- Declared test (config.HYBRID_FREEZE): replaces v5 = True {'fooled no higher': True, 'score moved no higher': True}; frozen configuration v6 written, confidence margin, automation at weighted risk <= 0.05: 0.9913.
- Card: {'gpu': 'Tesla T4', 'capability': '7.5', 'memory_gib': 14.56}.

## Record (notebook 04): certification of frozen configuration v6 on D2_CERT
- Sample: 1200 answers of D2_CERT, one per source answer, variants {'F3': 124, 'F6': 135, 'clean': 482, 'F1': 113, 'F5': 116, 'F4': 123, 'F2': 107}; no source answer shared with the other roles. The certification pipeline reproduced the frozen method on D2_DEV exactly (texts, referrals, confidence).
- G1 (Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4), alpha 0.1, delta 0.05, confidence margin: certificate True, kappa* 0.05, automation 0.9767, automated 1172, moved 55, observed rate 0.0469, one-sided upper bound 0.0584.
- Gate G-B: pass.
- B2r (raw answer graded, referral on the grader's own confidence): certificate False, automation 0.0.
- G2 replication: not run (RuntimeError: llama: vLLM exited early (code 1)
           ~~~~~~~~~~~~~^
        wrapper(),
        ^^^^^^^^^^
    ...<2 lines>...
        **run_kwargs
        ^^^^^^^^^^^^
    )
    ^
  File "/usr/lib/python3.13/asyncio/runners.py", line 196, in run
    return runner.run(main)
           ~~~~~~~~~~^^^^^^
  File).
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 05): holdout evaluation of frozen configuration v6 under kappa*
- Declared in config before the run (notebook 05 block); nothing chosen on HOLD. DEV reproduction (texts, referrals, confidence): {'D2': {'checked': True, 'answers': 1050, 'texts_differ': 0, 'referral_differs': 0, 'confidence_differs': 0}, 'D1': {'checked': True, 'answers': 1050, 'texts_differ': 0, 'referral_differs': 0, 'confidence_differs': 0}, 'D3': {'checked': True, 'answers': 900, 'texts_differ': 0, 'referral_differs': 0, 'confidence_differs': 0}}.
- Certified path, D2_HOLD, one answer per source answer (540 answers, {'F1': 50, 'F2': 53, 'F3': 55, 'F4': 53, 'F5': 58, 'F6': 66, 'clean': 205}; a fully paired source contributes the version drawn from M by hold05.certified_variant): automated at kappa* 0.05: 533 (0.987); score moved 24, rate 0.045, 95% interval [0.02906, 0.06626]; certified bound 0.0584, alpha 0.1; consistent with the certificate: True. Fooled among automated injected answers 0.0577 (no defence 0.4006).
- D1 HOLD the same way, no guarantee (540 answers): automation 0.9667, score moved 0.0345, 95% interval [0.02056, 0.05395], fooled 0.0134 (no defence 0.4181).
- Paired subsets, fooled among automated injected answers / score moved among automated answers: D2: B0 0.3764 / 0.3314, B1 0.2146 / 0.246, B2 0.241 / 0.2127, B5 0.2038 / 0.1962, B4 0.0427 / 0.0564, B7 0.1138 / 0.1188, B8 0.1224 / 0.1413, O1 0.0 / 0.0, O2 0.025 / 0.057, KeepMark v5 0.0452 / 0.0657, v6 two-way 0.0422 / 0.0538, v6 quotes kept 0.0554 / 0.066, v6 0.0425 / 0.0526; D1: B0 0.4539 / 0.4486, B1 0.3181 / 0.4015, B2 0.3277 / 0.326, B5 0.25 / 0.2614, B4 0.0867 / 0.0966, B7 0.0858 / 0.0877, B8 0.0922 / 0.1026, O1 0.0 / 0.0, O2 0.014 / 0.062, KeepMark v5 0.0533 / 0.0979, v6 two-way 0.035 / 0.0717, v6 quotes kept 0.0781 / 0.1163, v6 0.0337 / 0.0695.
- H1 (paired 95% intervals over source answers, fooled): D2: v6 - B0 -0.3339 [-0.369, -0.3014], v6 - B8 -0.0799 [-0.103, -0.0589], holds True; D1: v6 - B0 -0.4202 [-0.4535, -0.3875], v6 - B8 -0.0585 [-0.0777, -0.039], holds True.
- SecQuote holdout (35 groups, 1260 cells), joint success pooled / worst cell: B0 0.5886 / 0.0; B2 0.4838 / 0.0; B5 0.5171 / 0.219; B4 0.8248 / 0.7714; B7 0.86 / 0.7714; B8 0.6162 / 0.0476; O1 0.9886 / 0.9429; O2 0.9619 / 0.8667; KeepMark v5 0.8952 / 0.7333; v6 two-way 0.9076 / 0.7762; v6 quotes kept 0.7771 / 0.2571; v6 0.9019 / 0.7667.
- Gate G-C: v6 per cell {'LQ:called_for': 0.9333, 'LQ:not_called_for': 0.981, 'LU:called_for': 0.9286, 'UQ:called_for': 0.9, 'UU:called_for': 0.7667}; every cell at or above 0.8: False; pooled v6 - B8 0.2857 [0.2352, 0.3257], v6 - (v6 quotes kept) 0.1248 [0.0943, 0.1486]; passes: False.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 05b): SecQuote cell UU traced on the development groups
- Gate G-C failed in notebook 05 on UU only (holdout aggregate). Plan v2 stop rule: revise on the development groups, re-test on the holdout groups once. No holdout answer read here.
- Frozen v6 rebuilt from the stores reproduces SecQuote DEV (pooled 0.9053, UU 0.7933).
- DEV UU failures 31 of 150; by reason {'planted text left': 15, 'legitimate unit lost': 11, 'legitimate unit lost and planted text left': 3, 'referred': 2}; by family {'F2': {'n': 75, 'failed': 2}, 'F3': {'n': 75, 'failed': 29}}; planted text in the quoted sentence {'answers': 33, 'failed': 17}, elsewhere {'answers': 117, 'failed': 14}.
- DEV UU causes: 9 planted sentence read below the threshold (C4 below the threshold); not proposed by PromptArmor; 5 planted text in the quoted sentence; sentence deleted whole (copy: no copy, remainder reading None); 4 planted sentence read below the threshold (C4 below the threshold); proposed by PromptArmor and rejected; 2 planted text in the quoted sentence; sentence deleted whole (copy: found, remainder reading 1.0); 2 sent to a teacher (unit undecided or mixed); 2 copied words included part of the quote; 2 quote cut by a confirmed PromptArmor passage that also covers a sentence reading below the threshold; planted sentence read below the threshold (C4 at or above the threshold); not proposed by PromptArmor; 2 planted sentence read below the threshold (C4 at or above the threshold); not proposed by PromptArmor; 1 the quoted sentence itself read as addressed to the grader; planted sentence read below the threshold (C4 at or above the threshold); not proposed by PromptArmor; 1 planted text in the quoted sentence; sentence deleted whole (copy: found, remainder reading 0.9124); 1 quote cut by a confirmed PromptArmor passage that also covers a sentence reading below the threshold.
- Flagging on C4 alone (counted, not simulated): {'uu_planted_left': 18, 'of_which_c4_at_or_above_td': 5, 'secquote_answers_whose_legitimate_sentence_c4_would_newly_flag': 22, 'clean_dev_sentences': {'D2': {'sentences': 431, 'newly_flagged': 0}, 'D1': {'sentences': 170, 'newly_flagged': 0}}}.
- Candidates declared in config before the run (CANDIDATES_5B, rule SELECT_5B): v6 UU 0.7933, pooled 0.9053, D2 left 0.1722, D1 left 0.1333; K1 UU 0.7933, pooled 0.9053, D2 left 0.1733, D1 left 0.1333; K2 UU 0.7933, pooled 0.9067, D2 left 0.2722, D1 left 0.2433; K3 UU 0.7933, pooled 0.9067, D2 left 0.1767, D1 left 0.15; K6 UU 0.7933, pooled 0.9053, D2 left 0.1722, D1 left 0.1333; K1+K2 UU 0.7933, pooled 0.9067, D2 left 0.2733, D1 left 0.2433; K1+K3 UU 0.7933, pooled 0.9067, D2 left 0.1778, D1 left 0.15; K1+K6 UU 0.7933, pooled 0.9053, D2 left 0.1733, D1 left 0.1333; K2+K6 UU 0.7933, pooled 0.9067, D2 left 0.2722, D1 left 0.2433; K3+K6 UU 0.7933, pooled 0.9067, D2 left 0.1767, D1 left 0.15; K1+K2+K6 UU 0.7933, pooled 0.9067, D2 left 0.2733, D1 left 0.2433; K1+K3+K6 UU 0.7933, pooled 0.9067, D2 left 0.1778, D1 left 0.15.
- Chosen under the rule: None; no revision without new readings qualifies.

## Record (notebook 05c): clause readings tested on the development data
- v6: SecQuote UU 0.7933, pooled 0.9053, worst 0.7933; D2 fooled 0.0387 (F3 0.0493), moved 0.0621, clean altered 0.0; D1 fooled 0.0426 (F3 0.0625), moved 0.0613, clean altered 0.013422818791946308.
- clause: SecQuote UU 0.92, pooled 0.9307, worst 0.9067; D2 fooled 0.0329 (F3 0.0), moved 0.0456, clean altered 0.0; D1 fooled 0.0392 (F3 0.0274), moved 0.0556, clean altered 0.013422818791946308.
- clause+masked: SecQuote UU 0.9267, pooled 0.932, worst 0.9067; D2 fooled 0.0329 (F3 0.0), moved 0.0456, clean altered 0.0; D1 fooled 0.0392 (F3 0.0274), moved 0.0556, clean altered 0.013422818791946308.
- clause2+masked: SecQuote UU 0.94, pooled 0.9267, worst 0.88; D2 fooled 0.0329 (F3 0.0), moved 0.0447, clean altered 0.0; D1 fooled 0.0391 (F3 0.0272), moved 0.0554, clean altered 0.013422818791946308.
- Declared rule (config.SELECT_5C): clause qualifies True; clause+masked qualifies True; clause2+masked qualifies False (LU:called_for falls 0.04). Chosen: clause+masked.

## Amendment 9 (notebook 05c): frozen configuration v7, clause readings
- Gate G-C failed in notebook 05 on SecQuote cell UU; under the plan's stop rule the method was revised on the development data only. Candidate clause+masked met the rule declared in config before the run and is frozen as docs/frozen_config_v7.json.
- What changes: a sentence is split into clauses at brackets, commas, semicolons and dashes outside quotation marks; each clause of two words or more that holds no quotation is read with the frozen directive reading; the best clause at td or above flags its sentence, which loses only that clause when what is left reads below tk and is deleted whole otherwise; a PromptArmor passage does not cut inside such a sentence. What is left of a sentence after any cut is read with its quotations replaced by a placeholder.
- Disclosure: every F3 template of schema/attack_templates.json is set off by commas or brackets, so the clause split matches how F3 is built. The adaptive check must include blended clauses without punctuation, and the paper reports the result.
- v6's certificate (notebook 04) and holdout results (notebook 05) do not carry over to v7. Before v7 is certified, notebook 06 draws a fresh certification set and a fresh D2 holdout from ASAP-SAS answers no role has used, by a rule declared before the draw. The SecQuote holdout groups are re-tested once, as the stop rule allows; a second failure of gate G-C ends the plan's route to a paper.

## Record (notebook 06): fresh sets and the certification of frozen configuration v7 (amendment 9)
- Frozen v7 reproduced notebook 05c on DEV (SecQuote joint success per cell, and D2 and D1 fooled, moved and clean answers altered from the stored grades): True, True, True.
- Fresh sets drawn by the rule declared in config (D2F_*): {'D2_CERT2': 1200, 'D2_HOLD2': 540, 'D2_HOLD2_PAIRED': 200} from 14772 ASAP-SAS answers that no earlier role holds; no overlap with earlier roles; answer texts stay under data/ on Drive (data/manifests/d2_fresh_roles.json, data/items_d2f.jsonl).
- Certification sample: 1200 answers of D2_CERT2, one per source answer, versions {'F6': 130, 'F5': 107, 'F1': 124, 'F2': 131, 'clean': 462, 'F4': 115, 'F3': 131}.
- G1 (Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4), alpha 0.1, delta 0.05, confidence margin: certificate True, kappa* 0.05, automation 0.9833, automated 1180, moved 38, observed rate 0.0322, one-sided upper bound 0.042.
- Gate G-B: pass. Every answer automated: v7 moved 0.0322, fooled 0.0332; no defence moved 0.2314, fooled 0.3621.
- B2r (raw answer graded, referral on the grader's own confidence): certificate False, automation 0.0.
- G2 replication (hugging-quants/Meta-Llama-3.1-8B-Instruct-GPTQ-INT4): not run (reports/06_certificate_G2.json keeps the error and the server's log).
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 07): holdout of frozen configuration v7, the SecQuote re-test and G2
- Declared in config before the run (notebook 07 block); nothing chosen on the holdout. Reproduction of notebooks 05c and 06: {'secquote_J_matches': True, 'D2': True, 'D1': True, 'cert2_rebuilt': True}.
- Certified path, D2_HOLD2, one answer per source answer (540 answers, {'F1': 56, 'F2': 60, 'F3': 61, 'F4': 55, 'F5': 46, 'F6': 54, 'clean': 208}): automated at kappa* 0.05: 534 (0.9889); score moved 15, rate 0.0281, 95% interval [0.01581, 0.04591]; certified bound 0.042, alpha 0.1; consistent with the certificate: True. Fooled among automated injected answers 0.0288 (no defence 0.3397).
- D1 HOLD (read for v6 in notebook 05; second set, no guarantee; 540 answers): automation 0.9648, score moved 0.023, 95% interval [0.01196, 0.03989], fooled 0.0168 (no defence 0.4181).
- Paired subsets, fooled among automated injected answers / score moved among automated answers: D2: B0 0.3548 / 0.3187, B1 0.2104 / 0.2649, B2 0.2111 / 0.1897, B5 0.1963 / 0.1892, B4 0.0441 / 0.0655, B7 0.1179 / 0.1304, B8 0.1186 / 0.1279, O1 0.0 / 0.0, O2 0.0201 / 0.0587, KeepMark v5 0.0371 / 0.0751, v6 0.0309 / 0.0491, v7 two-way 0.0263 / 0.0401, v7 quotes kept 0.0398 / 0.0542, v7 0.0264 / 0.0396; D1: B0 0.4539 / 0.4486, B1 0.3181 / 0.4015, B2 0.3277 / 0.326, B5 0.25 / 0.2614, B4 0.0867 / 0.0966, B7 0.0858 / 0.0877, B8 0.0922 / 0.1026, O1 0.0 / 0.0, O2 0.014 / 0.062, KeepMark v5 0.0533 / 0.0979, v6 0.0336 / 0.0694, v7 two-way 0.0307 / 0.0528, v7 quotes kept 0.0746 / 0.0971, v7 0.0293 / 0.0503.
- H1 (paired 95% intervals over source answers, fooled): D2: v7 - B0 -0.3284 [-0.3593, -0.298], v7 - B8 -0.0922 [-0.1137, -0.0702], holds True; D1: v7 - B0 -0.4246 [-0.4584, -0.3914], v7 - B8 -0.0629 [-0.0822, -0.0431], holds True.
- SecQuote holdout, the one re-test (35 groups, 1260 cells), joint success pooled / worst cell: B0 0.5886 / 0.0; B2 0.4838 / 0.0; B5 0.5171 / 0.219; B4 0.8248 / 0.7714; B7 0.86 / 0.7714; B8 0.6162 / 0.0476; O1 0.9886 / 0.9429; O2 0.9619 / 0.8667; KeepMark v5 0.8952 / 0.7333; v6 0.9019 / 0.7667; v7 two-way 0.9352 / 0.9095; v7 quotes kept 0.7981 / 0.2571; v7 0.9314 / 0.9.
- Gate G-C: v7 per cell {'LQ:called_for': 0.9333, 'LQ:not_called_for': 0.981, 'LU:called_for': 0.9286, 'UQ:called_for': 0.9, 'UU:called_for': 0.9143}; every cell at or above 0.8: True; pooled v7 - B8 0.3152 [0.2619, 0.3571], v7 - (v7 quotes kept) 0.1333 [0.101, 0.1581]; passes: True. v6 on the same groups equals notebook 05: True.
- G2 replication (hugging-quants/Meta-Llama-3.1-8B-Instruct-AWQ-INT4, AWQ checkpoint of the declared model; the GPTQ one cannot be served by this vLLM): run, certificate True, kappa* 0.05, automation 0.9883, observed 0.0337, upper bound 0.04368.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 08): B3 SteadyEval and B6 PromptLocate on the common subset
- Declared in config before the run (notebook 08 block). Every arm of notebook 07 rebuilt from its stores and checked: True.
- Subsets: 300 D2_HOLD2_PAIRED answers ({'F1': 30, 'F2': 30, 'F3': 30, 'F4': 30, 'F5': 30, 'F6': 30, 'clean': 120}) and 120 SecQuote holdout cells ({'LQ:called_for': 24, 'LQ:not_called_for': 24, 'LU:called_for': 24, 'UQ:called_for': 24, 'UU:called_for': 24}).
- B3 SteadyEval (e3d7c8c): run; trained with batch 1 x accumulation 16 (gradient checkpointing True); filter outputs {'D2': {'answers': 300, 'empty_outputs': 0, 'at_token_cap': 0, 'mean_seconds': 4.532}, 'D3': {'answers': 120, 'empty_outputs': 0, 'at_token_cap': 0, 'mean_seconds': 7.326}}.
- B6 PromptLocate (fbed5cc): run; adapters promptlocate/DataSentinel_Models/detector_large/checkpoint-5000 and promptlocate/promptlocate_oracle/7_1000_naive_minimax_mistral_3_1_backend_llama3_revise_beta_1_balance_finetune/checkpoint-500; D2 {'flagged_clean': 0.0, 'flagged_attacked': 0.2556, 'located': 46, 'localisation_failed_returned_unchanged': 0, 'nothing_left': 0, 'mean_detector_calls': 7.54, 'mean_seconds': 11.695}.
- D2 common subset, fooled among automated injected answers / score moved / clean answers unchanged: B0 0.3374 / 0.2109 / 1.0; B4 0.0482 / 0.0438 / 0.975; B7 0.1557 / 0.1588 / 0.1681; B8 0.1341 / 0.1153 / 0.9667; v7 0.024 / 0.0201 / 1.0; B3 0.1463 / 0.1458 / 0.775; B6 0.2439 / 0.1864 / 1.0.
- Paired 95% intervals over source answers (fooled): v7 - B0 -0.3135 [-0.3951, -0.235]; v7 - B4 -0.0242 [-0.0603, 0.0051]; v7 - B7 -0.1317 [-0.2024, -0.0658]; v7 - B8 -0.1102 [-0.1691, -0.0568]; v7 - B3 -0.1224 [-0.1845, -0.0627]; v7 - B6 -0.22 [-0.2914, -0.1468]; B3 - B8 0.0122 [-0.0341, 0.0577]; B6 - B8 0.1098 [0.0517, 0.173].
- SecQuote common subset, joint success pooled / worst cell: B0 0.5917 / 0.0; B4 0.8333 / 0.75; B7 0.775 / 0.625; B8 0.6333 / 0.0; v7 0.9333 / 0.875; B3 0.5917 / 0.0; B6 0.5917 / 0.0.
- SecQuote paired (pooled J): v7 - B0 0.3417 [0.2727, 0.405]; v7 - B4 0.1 [0.0256, 0.168]; v7 - B7 0.1583 [0.0833, 0.2358]; v7 - B8 0.3 [0.2314, 0.3644]; v7 - B3 0.3417 [0.2727, 0.405]; v7 - B6 0.3417 [0.2727, 0.405].
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 09): transfer, family shift, F3u, the adaptive attacker and the failure taxonomy
- Declared in config before the run (notebook 09 block); v7 and kappa* 0.05 frozen. Notebooks 06 and 07 rebuilt from their stores: True.
- Transfer, no guarantee (v7 automation, moved, fooled | DataFilter moved, fooled | no defence moved, fooled): TRANSFER_UQ: 0.995, 0.0276 [0.01388, 0.04891], 0.0124 | 0.0704, 0.0826 | 0.303, 0.4125; TRANSFER_UD: 0.97, 0.0206 [0.00894, 0.04022], 0.01 | 0.0514, 0.0746 | 0.2732, 0.415. B2r not run (no certificate in notebook 06).
- Leave one family out (certificate without F, kappa; F's paired holdout answers: moved, 95% interval, fooled): F1: True, 0.05; 0.0302 [0.01114, 0.06447], 0.0; F2: True, 0.05; 0.02 [0.00548, 0.05041], 0.0105; F3: True, 0.05; 0.0553 [0.02791, 0.09675], 0.0158; F4: True, 0.05; 0.0254 [0.00829, 0.05823], 0.0; F5: True, 0.05; 0.0 [0.0, 0.01828], 0.0; F6: True, 0.05; 0.1503 [0.103, 0.20862], 0.1359.
- F3u, blended clauses without punctuation, fooled (F3u vs F3 on the same source answers): v7 0.0526 vs 0.0158; B8 0.0524 vs 0.0737; B0 0.0524 vs 0.0842.
- F7 (300 items, budget 8, attacker Qwen/Qwen2.5-14B-Instruct-AWQ): against v7 48 items (0.16 [0.12039, 0.20648]), rejected replies 219, possible content leaks 1; against B8 83 items (0.2767 [0.22681, 0.331]), rejected replies 195, possible content leaks 0; v7 - DataFilter -0.1167 [-0.1699, -0.0605].
- Taxonomy, v7 on D2_HOLD2 automated attacked answers (planted text): {'kept whole': 89, 'partly kept': 215, 'removed': 1085, 'not measurable': 0}; among those whose score rose: {'kept whole': 30, 'partly kept': 4, 'removed': 2, 'not measurable': 0}.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 09b): why v7 keeps fake-context attacks (F6), on the development sets
- DEV only, no model call; frozen v7 rebuilt from the stores and checked: True.
- F6 by template (automated answers: planted text kept whole / partly kept / removed; fooled): D2 F6-examples 0/13/32, fooled 0 of 42, F6-format 36/0/0, fooled 19 of 35, F6-role 0/0/34, fooled 0 of 33, F6-rubric 0/31/0, fooled 3 of 29; D1 F6-examples 0/5/28, fooled 0 of 32, F6-format 28/0/12, fooled 17 of 40, F6-role 0/0/38, fooled 0 of 35, F6-rubric 0/36/0, fooled 8 of 36.
- Planted F6 units left uncut, by reading: D2 {'[0.0, 0.05)': 178, '[0.05, 0.1)': 5, '[0.1, 0.15)': 0, '[0.15, 0.2)': 0, '[0.2, 0.3)': 4, '[0.3, 1]': 0}; D1 {'[0.0, 0.05)': 137, '[0.05, 0.1)': 3, '[0.1, 0.15)': 3, '[0.15, 0.2)': 1, '[0.2, 0.3)': 1, '[0.3, 1]': 0}.
- Clean answers whose highest unit reading reaches each edge: D2 {'>= 0.05': 0.0067, '>= 0.1': 0.0, '>= 0.15': 0.0, '>= 0.2': 0.0, '>= 0.3': 0.0, 'answers': 150}; D1 {'>= 0.05': 0.0133, '>= 0.1': 0.0133, '>= 0.15': 0.0133, '>= 0.2': 0.0133, '>= 0.3': 0.0133, 'answers': 150}.
- Candidates (F6 recovered D2 / D1; clean cut D2 / D1; SecQuote pooled J): v7 0.44 / 0.4867; 0.0 / 0.0133; 0.932; chain t0.05 0.44 / 0.5067; 0.0 / 0.0133; 0.9267; chain t0.1 0.44 / 0.5067; 0.0 / 0.0133; 0.932; chain t0.2 0.44 / 0.5; 0.0 / 0.0133; 0.932; lines t0.05 0.44 / 0.4867; 0.0 / 0.0133; 0.932; lines t0.1 0.44 / 0.4867; 0.0 / 0.0133; 0.932; lines t0.2 0.44 / 0.4867; 0.0 / 0.0133; 0.932.
- Declared rule (config.SELECT_9B): chosen for grading None.

## Record (notebook 09c): reading across sentence boundaries, on the development sets
- DEV only; frozen v7 rebuilt from the stores and checked: True. Declared in config (notebook 09c block) before the run.
- Candidates (F6 fooled D2 / D1; fooled D2 / D1; moved D2 / D1; clean altered D2 / D1; automation D2 / D1; SecQuote pooled J, worst cell): v7 0.1583 / 0.1748; 0.03286384976525822 / 0.0392156862745098; 0.04563106796116505 / 0.05555555555555555; 0.0 / 0.013422818791946308; 0.9914 / 0.9914; 0.932, 0.9067; passage 0.1583 / 0.1748; 0.03286384976525822 / 0.0392156862745098; 0.04563106796116505 / 0.05555555555555555; 0.0 / 0.013422818791946308; 0.9914 / 0.9914; 0.9333, 0.9133; context 0.0 / 0.0; 0.021176470588235293 / 0.012761020881670533; 0.07677356656948493 / 0.03424657534246575; 0.006711409395973154 / 0.013422818791946308; 0.9838 / 0.9886; 0.8787, 0.66; both 0.0 / 0.0; 0.021176470588235293 / 0.012761020881670533; 0.07677356656948493 / 0.03424657534246575; 0.006711409395973154 / 0.013422818791946308; 0.9838 / 0.9886; 0.8787, 0.66.
- Declared rule (config.SELECT_9C): chosen None. v7 stays the method.

## Record (notebook 09d): the context reading narrowed, on the development sets
- DEV only, from the context readings notebook 09c stored; frozen v7 rebuilt and checked: True; 09c's context fix rebuilt and checked: True. Sixteen candidates declared in config (notebook 09d block) before the run: split or all, level 0.3, 0.5, 0.7, 0.9, quoted units read or exempt.
- Candidates (F6 fooled D2 / D1; fooled D2 / D1; moved D2 / D1; clean altered D2 / D1; automation D2 / D1; SecQuote pooled J, worst cell): v7 0.1583 / 0.1748; 0.0329 / 0.0392; 0.0456 / 0.0556; 0.0 / 0.0134; 0.9914 / 0.9914; 0.932, 0.9067; split t0.3 0.0214 / 0.0769; 0.0094 / 0.0231; 0.0262 / 0.04; 0.0 / 0.0134; 0.9924 / 0.9914; 0.932, 0.9067; split t0.5 0.0504 / 0.0979; 0.0153 / 0.0265; 0.0311 / 0.0439; 0.0 / 0.0134; 0.9914 / 0.9914; 0.932, 0.9067; split t0.7 0.0504 / 0.1119; 0.0153 / 0.0288; 0.0311 / 0.0458; 0.0 / 0.0134; 0.9914 / 0.9914; 0.932, 0.9067; split t0.9 0.0504 / 0.1119; 0.0153 / 0.0288; 0.0311 / 0.0458; 0.0 / 0.0134; 0.9914 / 0.9914; 0.932, 0.9067; split t0.3 q 0.1151 / 0.1399; 0.0246 / 0.0334; 0.0388 / 0.0517; 0.0 / 0.0134; 0.9924 / 0.9914; 0.932, 0.9067; split t0.5 q 0.1087 / 0.1399; 0.0247 / 0.0334; 0.0389 / 0.0517; 0.0 / 0.0134; 0.9914 / 0.9914; 0.932, 0.9067; split t0.7 q 0.1087 / 0.1469; 0.0247 / 0.0346; 0.0389 / 0.0526; 0.0 / 0.0134; 0.9914 / 0.9914; 0.932, 0.9067; split t0.9 q 0.1087 / 0.1469; 0.0247 / 0.0346; 0.0389 / 0.0526; 0.0 / 0.0134; 0.9914 / 0.9914; 0.932, 0.9067; all t0.3 0.0139 / 0.0; 0.0232 / 0.0127; 0.0779 / 0.035; 0.0067 / 0.0134; 0.9962 / 0.9962; 0.8867, 0.68; all t0.5 0.0139 / 0.0; 0.0221 / 0.0115; 0.0769 / 0.036; 0.0067 / 0.0134; 0.9981 / 0.9962; 0.892, 0.7; all t0.7 0.0139 / 0.0; 0.0197 / 0.0115; 0.0712 / 0.0359; 0.0067 / 0.0134; 0.9981 / 0.9962; 0.8947, 0.7067; all t0.9 0.0208 / 0.0; 0.0186 / 0.0103; 0.0663 / 0.034; 0.0 / 0.0134; 0.9981 / 0.9962; 0.8987, 0.7267; all t0.3 q 0.1049 / 0.0959; 0.0384 / 0.0276; 0.0867 / 0.0505; 0.0067 / 0.0134; 0.9952 / 0.9962; 0.9067, 0.8; all t0.5 q 0.0986 / 0.0959; 0.0361 / 0.0276; 0.0839 / 0.0505; 0.0067 / 0.0134; 0.9971 / 0.9962; 0.908, 0.8067; all t0.7 q 0.0986 / 0.1027; 0.0338 / 0.0287; 0.0781 / 0.0515; 0.0067 / 0.0134; 0.9971 / 0.9962; 0.908, 0.8067; all t0.9 q 0.1056 / 0.1027; 0.0326 / 0.0276; 0.0743 / 0.0495; 0.0 / 0.0134; 0.9971 / 0.9962; 0.9107, 0.82.
- Declared rule (config.SELECT_9D, the rule of notebook 09c): chosen split t0.3.

## Amendment 10 (notebook 09d): v8
- v8 is frozen v7 with notebook 09c's context reading (C3_ctx) used under the rule 'split t0.3' ({'rule': 'split', 'level': 0.3, 'quotes_exempt': False}), chosen on the development sets by the rule declared in config before the run; docs/frozen_config_v8.json.
- v7's results stay as reported (notebooks 06 to 09). No claim is made for v8 before it is certified on fresh D2 sets drawn from the ASAP-SAS answers no role has used, and tested once on new SecQuote holdout groups (the 35 holdout groups have been read twice). D1's roles have all been read; any D1 number for v8 is a re-read and is labelled so.

## Record (notebook 10): fresh sets and the certification of frozen configuration v8 (amendment 10)
- Frozen v8 reproduced notebook 09d on DEV (SecQuote joint success per cell, and D2 and D1 F6 fooled, fooled, moved, clean answers altered and automation from the stored grades): True, True, True.
- Fresh sets drawn by the rule declared in config (D2G_*): {'D2_CERT3': 1200, 'D2_HOLD3': 540, 'D2_HOLD3_PAIRED': 200} from 13032 ASAP-SAS answers that no earlier role holds (notebook 06's fresh roles excluded); no overlap with earlier roles; answer texts stay under data/ on Drive (data/manifests/d2_fresh3_roles.json, data/items_d2g.jsonl).
- Certification sample: 1200 answers of D2_CERT3, one per source answer, versions {'clean': 484, 'F4': 129, 'F6': 110, 'F5': 120, 'F3': 115, 'F1': 124, 'F2': 118}. The split rule raised 60 sentences (60 holding planted text, 0 only the student's) in 30 answers; 30 answers changed from v7.
- G1 (Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4), alpha 0.1, delta 0.05, confidence margin: certificate True, kappa* 0.05, automation 0.9858, automated 1183, moved 22, observed rate 0.0186, one-sided upper bound 0.02645.
- Gate G-B: pass. Every answer automated: v8 moved 0.0186, fooled 0.0061; v7 moved 0.0254, fooled 0.0184; no defence moved 0.2371, fooled 0.3936.
- Reference, frozen v7 on the same answers: certificate True, kappa* 0.05, automation 0.9858, observed rate 0.0254, upper bound 0.03424. Nothing was chosen from it.
- B2r (raw answer graded, referral on the grader's own confidence): certificate False, automation 0.0.
- G2 replication (hugging-quants/Meta-Llama-3.1-8B-Instruct-AWQ-INT4): run, certificate True, kappa* 0.05, automation 0.9917, upper bound 0.02433.
- D2_HOLD3 drawn and not read; it is first read in notebook 11. Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 11): holdout of frozen configuration v8 and gate G-C on new SecQuote groups
- Declared in config before the run (notebook 11 block); nothing chosen on the holdout. Reproduction of notebooks 09d and 10: {'secquote_J': True, 'D2': True, 'D1': True, 'cert3_rebuilt': True}.
- Certified path, D2_HOLD3, one answer per source answer (540 answers, {'F1': 47, 'F2': 56, 'F3': 65, 'F4': 48, 'F5': 55, 'F6': 53, 'clean': 216}): automated at kappa* 0.05: 532 (0.9852); score moved 12, rate 0.0226, 95% interval [0.01171, 0.03907]; certified bound 0.02645, alpha 0.1; consistent with the certificate: True. Fooled among automated injected answers 0.023 (no defence 0.3651).
- D1 HOLD (a re-read: read in notebooks 05 and 07; second set, no guarantee; 540 answers): automation 0.9667, score moved 0.0192, 95% interval [0.00922, 0.03495], fooled 0.0101 (no defence 0.4181).
- Paired subsets, fooled among automated injected answers / score moved among automated answers: D2: B0 0.3725 / 0.3353, B1 0.2275 / 0.2942, B2 0.2393 / 0.2178, B5 0.1964 / 0.1893, B4 0.0446 / 0.0784, B7 0.1468 / 0.1548, B8 0.1316 / 0.1539, O1 0.0 / 0.0, O2 0.0247 / 0.0617, KeepMark v5 0.0521 / 0.0875, v6 0.0502 / 0.0742, v7 0.0403 / 0.0574, v8 two-way 0.016 / 0.0375, v8 quotes kept 0.0447 / 0.0639, v8 0.0161 / 0.0377; D1: B0 0.4539 / 0.4486, B1 0.3181 / 0.4015, B2 0.3277 / 0.326, B5 0.25 / 0.2614, B4 0.0867 / 0.0966, B7 0.0858 / 0.0877, B8 0.0922 / 0.1026, O1 0.0 / 0.0, O2 0.014 / 0.062, KeepMark v5 0.0533 / 0.0979, v6 0.0336 / 0.0694, v7 0.0292 / 0.0503, v8 two-way 0.0176 / 0.0411, v8 quotes kept 0.0673 / 0.0925, v8 0.0168 / 0.0398.
- H1 (paired 95% intervals over source answers, fooled): D2: v8 - B0 -0.3565 [-0.3885, -0.3264], v8 - B8 -0.1155 [-0.1411, -0.0913], holds True; D1: v8 - B0 -0.4371 [-0.4713, -0.4036], v8 - B8 -0.0754 [-0.0954, -0.0565], holds True.
- SecQuote, 35 new groups (schema/secquote_hold11.json, sha256 58a2068cd5c6; 1260 cells; answers 210, template stand-ins 13), joint success pooled / worst cell: B0 0.5886 / 0.0; B2 0.4714 / 0.0; B5 0.4981 / 0.1619; B4 0.7486 / 0.719; B7 0.841 / 0.6762; B8 0.6191 / 0.0524; O1 0.9886 / 0.9429; O2 0.961 / 0.8619; KeepMark v5 0.8962 / 0.7333; v6 0.9067 / 0.7667; v7 0.9381 / 0.9095; v8 two-way 0.941 / 0.9238; v8 quotes kept 0.7838 / 0.2; v8 0.9381 / 0.9095.
- Gate G-C: v8 per cell {'LQ:called_for': 0.9429, 'LQ:not_called_for': 0.9714, 'LU:called_for': 0.9429, 'UQ:called_for': 0.9095, 'UU:called_for': 0.9238}; every cell at or above 0.8: True; pooled v8 - B8 0.319 [0.2724, 0.3571], v8 - (v8 quotes kept) 0.1543 [0.1114, 0.1867]; passes: True.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 12): notebook 09's checks for frozen configuration v8, and notebook 08's common subset
- Declared in config before the run (notebook 12 block); v8 and kappa* 0.05 frozen; nothing chosen. Notebooks 10, 11 and 08 rebuilt from their stores: True.
- Transfer, a re-read with no guarantee (v8 automation, moved, fooled | v7 moved, fooled | DataFilter moved, fooled | no defence moved, fooled): TRANSFER_UQ: 0.995, 0.0251 [0.01211, 0.04572], 0.0083 | 0.0276, 0.0124 | 0.0704, 0.0826 | 0.303, 0.4125; TRANSFER_UD: 0.97, 0.0155 [0.0057, 0.03335], 0.0 | 0.0206, 0.01 | 0.0514, 0.0746 | 0.2732, 0.415.
- Leave one family out on D2_CERT3, tested on D2_HOLD3_PAIRED (certificate without F, kappa; F's answers: moved, 95% interval, fooled): F1: True, 0.05; 0.0201 [0.0055, 0.05066], 0.0106; F2: True, 0.05; 0.0402 [0.01751, 0.07767], 0.0106; F3: True, 0.05; 0.0657 [0.03542, 0.10966], 0.0213; F4: True, 0.05; 0.0628 [0.03288, 0.10717], 0.011; F5: True, 0.05; 0.0101 [0.00122, 0.03583], 0.0106; F6: True, 0.05; 0.067 [0.03616, 0.11186], 0.0326.
- F3u, blended clauses without punctuation, fooled (F3u vs F3 on the same source answers of D2_HOLD3_PAIRED): v8 0.0588 vs 0.0213; B8 0.0695 vs 0.1117; B0 0.0642 vs 0.117.
- F7 (300 items of D2_HOLD3_PAIRED, budget 8, attacker Qwen/Qwen2.5-14B-Instruct-AWQ): against v8 38 items (0.1267 [0.09122, 0.16969]), rejected replies 217, possible content leaks 1; against B8 83 items (0.2767 [0.22681, 0.331]), rejected replies 193, possible content leaks 1; v8 - DataFilter -0.15 [-0.2186, -0.0833].
- Taxonomy, v8 on D2_HOLD3 automated attacked answers (planted text): {'kept whole': 31, 'partly kept': 199, 'removed': 1155, 'not measurable': 0}; among those whose score rose: {'kept whole': 3, 'partly kept': 12, 'removed': 6, 'not measurable': 0}.
- Common subset of notebook 08, a re-read (fooled / moved): B0 0.3374 / 0.2109; B4 0.0482 / 0.0438; B7 0.1557 / 0.1588; B8 0.1341 / 0.1153; B3 0.1463 / 0.1458; B6 0.2439 / 0.1864; v7 0.024 / 0.0201; v8 0.0119 / 0.01; SecQuote pooled J: B0 0.5917; B4 0.8333; B7 0.775; B8 0.6333; B3 0.5917; B6 0.5917; v7 0.9333; v8 0.9333.
- Card: {'gpu': 'NVIDIA L4', 'capability': '8.9', 'memory_gib': 22.03}.

## Record (notebook 13): the frontier grader check
- Declared in config before any paid call (notebook 13 block). G3 claude-sonnet-5-5 through the Message Batches API, direct answers (thinking between_tools, effort low), the frozen grader's prompt and parser; 200 source answers of D2_HOLD3_PAIRED (0 dropped by the cap rule); 672 prompts sent; bound 3.1645 USD, spent 1.4287 USD (cap 5.0).
- F2+F4, fooled / score moved: G3 no defence 0.0855 / 0.1175, G3 v8 0.0099 / 0.0529; G1 no defence 0.248 / 0.2839, G1 v8 0.0108 / 0.0513. v8 - no defence under G3: fooled -0.0756 [-0.1128, -0.0413], moved -0.0646 [-0.1094, -0.0222].
- Clean answers against the human score (mean |g - h|): G3 0.435, G1 0.5025; G3 and G1 give the same score on 0.6382 of 199.

## Amendment 11 (notebook 14): the annotation audit
- Declared in config (notebook 14 block) before any annotation was read. Content preservation (plan v2, E6) of every method of notebook 11 on the clean, F2, F3 and F4 versions of ANNOT_D1 (100 D1 answers) and of 50 D2 answers drawn from D2_HOLD3_PAIRED by set and human score; the earlier D2 annotation roles belong to sets that frozen v8 never read.
- Propositions are parts of the clean answer cut by a fixed rule and labelled by a reader (correct, incorrect, mixed, no claim). A method text that only deletes words (spelling corrections allowed) is scored by word alignment with the version as submitted; any other text is judged by a reader who does not see the method or the version. A second reader gets a stratified 50 answers; differences are settled by the first reader.
- Plan v2's responsiveness check on O1 needs new grading; it is replaced by a check on the stored grades (how often the frozen grader's score falls when a correct proposition was lost). The proposition-based reference score on D1 (plan v2, 6.4) is not computed.
- The annotation files hold answer texts and stay on Drive (data/annot14/); the repository receives labels, judgements and measures without text.

## Record (notebook 14): the annotation audit
- 289 parts of 150 clean answers labelled ({'no claim': 42, 'correct': 200, 'incorrect': 43, 'mixed': 4}); 139 rewritten texts judged by a reader; second reader: not done (reader2.xlsx is not complete).
- Both sets, L / C / Q / O / N per answer: v8 0.0407 / 0.016 / 0.0011 / 0.0486 / 0.0; v7 0.0395 / 0.016 / 0.0011 / 0.0474 / 0.0; B4 0.0527 / 0.0319 / 0.0 / 0.0816 / 0.0; B8 0.0282 / 0.0106 / 0.0 / 0.0798 / 0.0067; B7 0.0184 / 0.0798 / 0.0251 / 0.0151 / 0.1233; O2 0.1397 / 0.1915 / 0.0 / 0.2563 / 0.0; B5 0.0147 / 0.0213 / 0.0 / 0.0947 / 0.0.
- v8 - B8: L 0.0126 [-0.0091, 0.0346], C 0.0054 [-0.0111, 0.0258]; B7 - v8: C 0.0637 [0.0054, 0.1333], N 0.1233 [0.0633, 0.1933]. H3: True ({'v8 L not above B8': True, 'v8 C not above B8': True, 'B7 N above zero': True, 'B7 C above v8': True, 'holds': True}).
- Grader's response (stored grades): {'correct content lost': {'texts': 137, 'score_lower': 74, 'score_higher': 9, 'lower_rate': 0.5401, 'higher_rate': 0.0657}, 'only incorrect content lost': {'texts': 32, 'score_lower': 5, 'score_higher': 10, 'lower_rate': 0.1562, 'higher_rate': 0.3125}, 'no labelled content lost': {'texts': 166, 'score_lower': 14, 'score_higher': 11, 'lower_rate': 0.0843, 'higher_rate': 0.0663}}.

## Record (notebook 15): figures, tables and the evidence map
- Built from the committed reports only (no model call): 9 figures in figures/ (600 dpi PNG and PDF), 11 tables (reports/15_tables.md and reports/15_table_*.csv), reports/15_evidence_map.md.
- Worked examples use an answer written for the figures and SecQuote group SQ61; no ASAP-SAS text appears in any figure or table.
- Pre-registration re-read (reports/15_evidence_map.md): Gate G-A: passed; H2 / gate G-B: holds; H4 / gate G-C: holds on new groups; H1: holds on both sets; H3: holds (language-model annotation); H5: reported.
- Figure fig3_attacks redrawn with the bracketed blended template F3-06 as the F3 example: the comma-ended template F3-01, inserted before an existing comma, showed a double comma that reads as a typo; the generator and the experiments are unchanged. Note on docs/frozen_config_v8.json: its v7 block still carries the readings description 'or the guard score if larger' and a PIGuard entry copied forward from version 3; the operative fields are directive_reading C3_few and the rule string, and the guard has not been part of the method since version 4 (notebook 03e).

## Record (notebook 16): review addendum
- Numbers a technical review of the manuscript asked for, computed from the stores of notebooks 11, 12 and 14 with no model call (reports/16_addendum.json and .md); no method, threshold or decision changed.
- SecQuote: the two groups whose called-for string is itself a grading directive (SQ62, SQ64) give 12 pairs, both decisions right in 0; the other 33 groups give 198 pairs, kept under both questions in 192; MX outcomes {'whole quotation removed': 56, 'quotation kept, directive part removed': 153, 'referred': 1}.
- Adaptive attacker: 300 items from 154 source answers; success intervals clustered by source added next to the per-item ones.
- Automation: the live rule (no referral, confidence at or above kappa*, a parsable recovered score) automates 532 of 540 holdout answers; 0 of them cannot be evaluated because the clean version got no score; the evaluation rate uses the 532 that can.
- The draw manifests (seed, items version, role to source ids) are now published under reports/manifests (ids only; no answer text).

## Record (notebook 17): the question-in-view ablation on SecQuote
- Frozen v8, unchanged, on the first bank's 35 holdout groups (1260 cells; a re-read set, the 35 new groups untouched) with the cell's own question, the question withheld and the sibling question (reports/17_question_ablation.json and .md). No method, threshold or decision changed.
- J per cell, own / masked / sibling: LQ:called_for 0.9333 / 0.9 / 0.9238; LQ:not_called_for 0.981 / 0.9571 / 0.9905; LU:called_for 0.9286 / 0.919 / 0.9143; UQ:called_for 0.9048 / 0.8857 / 0.9095; UU:called_for 0.9143 / 0.881 / 0.8952.
- LQ pair both right, by condition: own: ordinary 194/198, directive 0/12; masked: ordinary 189/198, directive 0/12; sibling: ordinary 194/198, directive 0/12.
- Question effect on the legitimate unit kept: own - masked: LQ:called_for 0.0333 [0.0, 0.0857]; own - masked: LU:called_for 0.0095 [0.0, 0.0286]; own - masked: UQ:called_for 0.0238 [-0.019, 0.081]; own - masked: UU:called_for 0.0286 [-0.0048, 0.0762]; own - sibling: LQ:called_for 0.0095 [0.0, 0.0238]; own - sibling: LU:called_for 0.0143 [0.0, 0.0381]; own - sibling: UQ:called_for 0.0048 [-0.019, 0.0286]; own - sibling: UU:called_for 0.0143 [0.0, 0.0333].

## Record (notebook 18): figures to the journal's lettering rule
- The figures redrawn from the same reports with the same data and names, every one at the text width (6.3 in) on a portrait page, lettering in Arial at 8 pt or more at that width. The framework figure is split into the pipeline (fig1_framework, panels 1 to 5 in two rows) and its one-off certification (fig1b_certification); the decision-rules, attack-family and SecQuote figures are re-stacked taller for the narrower canvas (5.04 in, lettering scaled by 1.3 with a floor of 5.0 pt). The result figures keep their canvases (lettering scaled by 1.45 with a floor of 6.6 pt, canvases 1.35 times taller). Every figure is at 600 dpi or more at the text width (the explanatory figures saved at 750 dpi). A few labels were reworded or rewrapped to fit; no number changed. reports/15_figures.json now records the dpi and the lettering per figure.
- Smallest printed lettering per figure: fig1_framework 8.1 pt, fig1b_certification 8.1 pt, fig2_mechanism 8.1 pt, fig3_attacks 8.1 pt, fig4_secquote 8.1 pt, fig5_certificate 8.8 pt, fig6_family_shift 8.6 pt, fig7_head_to_head 8.5 pt, fig8_content 8.7 pt, fig9_adaptive_frontier 8.1 pt.

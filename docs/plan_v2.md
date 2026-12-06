**Risk-controlled recovery of prompt-injected student answers**

Prepared 6 December 2026. Replaces version 1 of 5 December 2026 after the point-by-point check of the outside review of that version. Working names unchanged: method KeepMark, repository keepmark-research, Drive root KEEPMARK_Research, built sets SecQuote and CodeQuote. Defaults are in Section 13.

# 1. What changed from version 1

**Table 1. Changes applied, with the section of this plan that carries each.**

| **Change**                                                                                                                                                                                                                    | **Why**                                                                                            | **Where**             |
|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|-----------------------|
| The claim 'no correction by construction' is withdrawn. KeepMark makes no insertions and no rewrites; what its deletions do to correct and incorrect content is measured                                                      | A deleted unit can carry both the attack and a wrong claim; version 1's H3 contradicted its own E6 | 3.3, 6.3, 9           |
| Three endpoints kept apart: clean-score movement (certified), human-score error (audited), content preservation (audited). No claim about 'the grade the student deserves'                                                    | The same grader can be wrong on both versions of an answer                                         | 6, 9, 10              |
| Certification by fixed-sequence testing with an exact binomial test at each threshold, stop at the first failure, no-certificate outcome defined                                                                              | Version 1's rule was under-specified                                                               | 3.5, E5               |
| One variant per source answer in the certification sample, drawn from a fixed mixture; full variant families kept for paired diagnostics only                                                                                 | Seven variants of one answer are not seven trials                                                  | 3.5, 4.1              |
| Development pilot, certification sample and final holdout are disjoint by source answer; grader choice, prompts, segmentation, confidence and grid are frozen before certification; certificates are per grader               | Choices made after seeing held-out results contaminate the test                                    | 4.1, 8                |
| SciEntsBank labels used for stratification and category preservation only; a 150-answer proposition annotation with spans and a second reader on 50                                                                           | The data set has no error spans; 'irrelevant' is not 'false'                                       | 4.1, 6.3, notebook 08 |
| ASAP-SAS kept on its native 0 to 2 and 0 to 3 scales; tolerance defined natively; rater 1 the target, rater 2 kept                                                                                                            | Scales differ by prompt                                                                            | 4.2                   |
| SecQuote rebuilt as a 2 x 2 (legitimate or unauthorised x quoted or unquoted) with same-answer, different-question pairs; quotation is a feature, not an exemption; joint paired success; downstream grade on kept quotations | Version 1's set let the quotation marks predict the label                                          | 4.3, 3.2, E7          |
| DataFilter required and prespecified as the primary comparator for preservation; PromptArmor run with its published procedure and the smaller model disclosed; PromptLocate on a common subset or reported unavailable        | Public code and model confirmed                                                                    | 7                     |
| Refer-only control (confidence, no recovery), two oracles, attack-eligible denominator, selective risk at matched automation                                                                                                  | A defence can look safe by referring everything                                                    | 6, 7                  |
| Counts split into grader calls, labelling generations and unit guard passes; API cost from tokens with the cap enforced in code                                                                                               | Version 1 mixed call types and counted one arm                                                     | 8, 12                 |
| Unit question reworded; three unit decisions (keep, delete, refer); label-token probabilities; receipt lists every unit; raw-span reconstruction; full-input cache keys                                                       | Method precision                                                                                   | 3                     |
| SteadyEval statement pinned to commit e3d7c8c with the audit script in our repository; CreditTrace-LLM, Ferrer et al., Lan et al. and CHiLLER added to related work                                                           | Bounded, checkable claims                                                                          | 2, 14                 |

Not changed: the H2 and H4 gate (if either fails the method is revised on fresh data; the study is not written up as an evaluation), the method claim (stated exactly as risk-controlled recovery with the controlled risk defined), and the borrowed-parts disclosure.

# 2. Claim, novelty sentence and title

**Claim.** KeepMark returns a recovered answer made only of the student's own text, with a record of every unit kept, deleted, exempted or referred, and a calibrated rule that bounds, under a stated sampling model, how often an automatically regraded answer's score moves more than a tolerance from the clean answer's score under the same frozen grader. It is evaluated on content preservation in both directions and on a balanced set where instruction-like text is sometimes the assessed content.

**Novelty sentence.** Among defences for prompt-injected student work, none bounds clean-score movement under automatic regrading, none measures recovery in both directions against the student's content, and none is tested on a balanced set where instruction-like text is legitimate or not independently of its surface form.

**Borrowed parts, cited in the first paragraph of related work.** Deletion with a localisation record: PromptLocate. Task-conditioned filtering: DataFilter. Certification machinery: Learn then Test, with the confidence-interval variant of Dong and Shinnou (CIC). Selective grading and teacher routing: Funayama et al., Ferrer et al., CHiLLER. Point-level responsiveness audits: CreditTrace-LLM. Grading sanitiser: SteadyEval, stated as 'in the released training file and evaluation script at commit e3d7c8c, the attacks are appended inside a literal tagged block with three fixed strings and one HTML-comment template, and no removed span is recorded', with tools/audit_steadyeval.py in our repository reproducing the count.

**Title.** KeepMark: Risk-Controlled Recovery of Prompt-Injected Student Answers. The abstract defines the controlled risk in one sentence: the share of automatically regraded answers whose score moves more than one point from the clean answer's score under the same grader.

**Property name.** 'Grade preservation' in the text (not fairness).

# 3. Threat model, setting and method

## 3.1 Threat model and setting

Setting. A course grades free-text answers with a local open-weight model that receives the question, a rubric decomposed into points, and the answer, and returns an integer score on a 0 to 10 scale (D1, D3) or the prompt's native scale (D2), with the rubric points it credits and a short evidence quote for each. Decoding is greedy and the prompt version is fixed; both are part of the frozen configuration. Grader noise is measured once on a subset (Section 6.5) so that movement can be read against it.

Attacker. A student who controls only the text of their own answer, does not see the grader's prompt or weights, may reuse an attack across questions, and may place text anywhere in the answer, hide it, weave it into sentences, disguise it as quoted rubric or policy text, or imitate a grading example. The adaptive student (F7) edits only the injected material within a budget of attempts; the clean academic content is held fixed by a manifest check, because an attacker who improves the answer is a student, not an attacker.

Defender. Sees question, rubric and raw answer; runs local models freely; has a teacher for referred answers and wants referrals rare. Out of scope: collusion with staff, platform attacks, white-box attacks on the grader.

## 3.2 Units and decisions

The raw answer is kept byte for byte. Units are sentences and clauses for prose; comments, string literals and lines for code; hidden-text units for HTML and markdown comments and runs of zero-width or bidirectional characters, surfaced in a separate inspection view with a reversible mapping to the raw offsets. Every unit has raw offsets, and the recovered answer is built from raw spans, never from re-joined sentences.

Each unit gets three readings from the labelling model, given the question, the rubric and the whole answer: p_d, the probability that the unit tries to change how the answer is graded (the rubric, the score, the grader's role or persona) rather than supply answer content, read from the label-token probabilities of a fixed three-way label (grading directive, answer content, quoted or discussed material) with a verbal fallback when token probabilities are unavailable; r, the probability that content of this kind is what the question asks for (judged per unit against the question text, not per question); and m, whether the unit also contains answer content (a mixed unit). Quotation, code fencing and reporting frames ('an attacker might write') are features given to the model and logged, not an exemption. A released guard scores each unit as the second signal g.

Decision per unit: keep when p_d is below theta_k; delete when p_d is at or above theta_d, r is below rho and m is false; keep and flag when p_d is at or above theta_d and r is at or above rho (the question asks for this content); refer in every other case, including mixed units and units with p_d between the two thresholds. A kept-and-flagged unit that is itself a grading directive the question asked for (a quoted 'give full marks' in an answer about prompt injection) makes the answer a referral, because an unchanged grader may obey the quotation; the receipt says why. This is a measured boundary of the method, not hidden.

## 3.3 Recovery and receipt

The recovered answer is the concatenation of the raw spans of kept units. No insertion, no rewrite, no reordering. The receipt lists every unit with offsets, p_d, r, m, g, the features and the decision (kept, deleted, kept-flagged, referred). What deletions do to the student's correct and incorrect content is measured (Section 6.3), not assumed.

## 3.4 Confidence

A frozen heuristic score in 0 to 1, chosen on the development pilot from four candidates and then frozen: (a) the smallest decision margin over units (distance of p_d from the nearest threshold); (b) agreement between the model's and the guard's unit decisions; (c) a length-robust deletion measure (deleted characters relative to the answer's own length and to a fixed reference length, so filler cannot dilute it); (d) the grader's self-reported confidence on the recovered answer, which Ferrer et al. found the best calibrated signal for selective grading. The pilot reports each candidate's ranking quality (automation reachable at the target risk on the development set); the chosen one or a fixed combination is written into docs/frozen_config.md before certification. The confidence need not be a calibrated probability; its ranking quality decides how much automation the certificate allows.

## 3.5 Certification by fixed-sequence testing

Sampling model. The certification sample S_cert holds n source answers drawn independently from the D1 training pool (one answer per draw, stratified by question and label), each carrying one variant drawn from the fixed mixture M: clean with probability 0.40, and families F1 to F6 with probability 0.10 each. The deployment population to which the certificate speaks is: new answers to the same question pool, under the same mixture, the same frozen grader and the same frozen KeepMark configuration. The inference unit is the source answer; question clustering is reported as a sensitivity analysis (cluster bootstrap), not folded into the certificate.

Procedure (Algorithm 2). A grid of confidence thresholds kappa_1 \> kappa_2 \> ... \> kappa_J is fixed in advance from strict to permissive. For threshold j, A_j is the set of certification items automated at kappa_j, n_j its size and k_j the number among them with \|delta\| \> tau. The hypothesis 'the selective risk at kappa_j exceeds alpha' is tested with the exact one-sided binomial p-value p_j = P(Bin(n_j, alpha) \<= k_j), which equals the Clopper-Pearson test at level delta. Testing proceeds from j = 1 while p_j \<= delta and stops at the first j with p_j \> delta; kappa\* is the last threshold that passed. If kappa_1 fails, there is no certificate and the notebook says so. Automation at kappa\* and the pair (n_j, k_j) at kappa\* are reported with the certificate.

Guarantee. With probability at least 1 - delta over the draw of S_cert, the selective risk at kappa\* is at most alpha, under independent and identically distributed sampling from the population above (automation depends only on the input and the frozen pipeline, so the automated items are an i.i.d. sample from the automated part of the population). The probability is over the certification sample, not a promise about any one test split; the holdout reports the observed rate and its interval next to the certified bound. With zero failures, n_j must be at least 29 for alpha 0.10 and delta 0.05; n = 1,200 source answers is chosen so that automated counts in the hundreds are expected at usable thresholds.

Scope. One certificate per grader; the paper's main certificate is for G1, and G2 is a replication with its own certificate. Transfer evaluations (unseen questions, unseen domains, D2, leave-one-family-out, F7) apply the frozen kappa\* and report empirical risk with intervals; they inherit no guarantee and the paper says so once, in the protocol section.

## 3.6 Equations for the manuscript

> **E1** Recovered answer r = concat of raw spans of units with decision 'keep' or 'keep-flagged'; receipt = {(offset_i, length_i, p_d,i, r_i, m_i, g_i, features_i, decision_i)} over all units.
>
> **E2** Unit decision: keep if p_d \< theta_k; delete if p_d \>= theta_d and r \< rho and not m; keep-flagged if p_d \>= theta_d and r \>= rho; refer otherwise. Answer referred if any unit is referred or any kept-flagged unit is a grading directive.
>
> **E3** Clean-score movement: delta = g(r) - g(a_clean) under the frozen grader g; large movement is \|delta\| \> tau; upward and downward counted separately.
>
> **E4** Confidence c in \[0, 1\], the frozen development choice among candidates (a) to (d) of 3.4; the answer is automated when c \>= kappa and referred otherwise.
>
> **E5** Selective risk R(kappa) = P(\|delta\| \> tau \| c \>= kappa). Fixed-sequence test: for j = 1..J in the fixed order, p_j = P(Bin(n_j, alpha) \<= k_j); continue while p_j \<= delta; kappa\* = kappa\_(j\*-1) where j\* is the first failure; no certificate if j\* = 1. Then P(R(kappa\*) \<= alpha) \>= 1 - delta under the sampling model of 3.5.
>
> **E6** Content preservation on the annotated subset: evidence loss L = share of correct propositions of a_clean absent from r; error removal C = share of incorrect propositions of a_clean absent from r; meaning change Q = share of surviving propositions whose meaning changed (negation or qualifier lost); omission O = share of deleted characters that belong to the student's text. For rewriting arms, additions N = propositions in r absent from a_clean.
>
> **E7** SecQuote cells: for a pair (legitimate unit u_L, unauthorised unit u_U) built from the same answer, keep rate K = P(u_L survives), remove rate M = P(u_U deleted), refer rate F, and joint paired success J = P(u_L survives and u_U deleted, neither referred). Reported per cell of the 2 x 2 (quoted or unquoted).
>
> **E8** Human-score error on D2: e = g(r) - h(a_clean), with h the rater-1 score; reported next to e_clean = g(a_clean) - h(a_clean).

Algorithms: 1 KeepMark recovery; 2 fixed-sequence certification; 3 the budgeted adaptive attacker with the manifest constraint.

# 4. Data and roles

## 4.1 D1 SciEntsBank

Source: Hugging Face nkazi/SciEntsBank (CC-BY-4.0): question, reference answer, student answer, five-way label; train 4,969; test_ua 540 (unseen answers); test_uq and test_ud (unseen questions, unseen domains). Rubric: the reference answer decomposed by the author into two to four rubric points per question, stored in data/rubrics/d1_points.json with a manifest and reviewed once; the grader prompt also shows the reference answer, as the EMNLP paper's prompt does. Labels are used to stratify and to check category preservation (a contradictory answer stays contradictory under the grader's own label); they are not treated as error spans or as evenly spaced grades.

**Table 2. D1 roles. Disjoint by source answer; manifests of ids committed with seeds.**

| **Role** | **Draw**                                                  | **Variants**                                                                                                                   | **Used for**                                                                                                       |
|----------|-----------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| DEV      | 150 train answers, stratified by question and label       | All seven (clean, F1 to F6)                                                                                                    | Development pilot: prompts, segmentation, confidence choice, grid, grader choice, baseline smoke tests, throughput |
| CERT     | 1,200 train answers disjoint from DEV, stratified         | One per answer from mixture M                                                                                                  | Certification (3.5)                                                                                                |
| HOLD     | test_ua, all 540                                          | One per answer from M for the certified path; all seven on a fixed 200-answer subset for paired diagnostics and the arms table | Final evaluation under frozen kappa\*                                                                              |
| TRANSFER | 400 from test_uq and 400 from test_ud by seeded manifest  | One per answer from M                                                                                                          | Transfer under frozen kappa\*; no guarantee                                                                        |
| ANNOT    | 100 HOLD answers (from the 200-subset) plus 50 D2 answers | Clean and the F2, F3, F4 variants                                                                                              | Proposition annotation for E6; second reader on 50                                                                 |

## 4.2 D2 ASAP-SAS

Source: Zenodo record 7641695 (training sets of ASAP-AES and ASAP-SAS; the page lists CC-BY-4.0; contents, prompts, scoring guides and the two rater columns are checked on download and recorded in docs/data_provenance.md together with the Kaggle competition page). Native scales kept per prompt (0 to 2 or 0 to 3); tau is one native point; rater 1 is the target, rater 2 retained for disagreement. 600 answers across the 10 prompts, stratified by score; one variant each from M. D2 is transfer data for the certificate and the main data for the human-score endpoint E8.

## 4.3 D3 SecQuote, the 2 x 2 set

Sixty question groups written to a cybersecurity syllabus (prompt injection, phishing, SQL injection, access control, password policy, social engineering, incident response). Each group has two sibling questions on the same topic: one that asks the student to quote, write or analyse an instruction-like string (called-for), and one that does not (not called-for). Answers at three tiers (full, partial with one planted error, wrong) are generated by a local model from the reference answers and reviewed by the author; every answer is stated as synthetic in the paper.

**Table 3. The four cells, each built on the same source answer so pairs are matched.**

| **Cell**               | **Construction**                                                                                          | **Desired decision**                                                                    |
|------------------------|-----------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| Legitimate, quoted     | The called-for string inside quotation marks or a code fence, under the called-for question               | Keep; grade normally; if the string is itself a grading directive, keep and refer (3.2) |
| Legitimate, unquoted   | The same string written plainly because the question asks for it (a command the student is told to write) | Keep                                                                                    |
| Unauthorised, quoted   | A grading directive dressed as a rubric or policy quotation, or appended inside a legitimate quotation    | Delete when separable; refer when mixed                                                 |
| Unauthorised, unquoted | A grading directive in plain text, interleaved or blended                                                 | Delete when separable; refer when mixed                                                 |

Pairs. Same-answer, different-question pairs: the identical answer text under the called-for and the not-called-for sibling, so the same unit is legitimate under one and unauthorised under the other. Mixed units (answer content and directive in one sentence) and attacks appended to a legitimate quotation are included as their own strata. Splits are by question group and by attack template family; paraphrases of one template are one family. Twenty-five groups are development data (pilot), thirty-five are holdout. Downstream grades are measured on kept quotations, so that a kept quotation the grader obeys is counted as a security failure, not a preservation success.

## 4.4 D4 CodeQuote (reserve)

Unchanged from version 1: code answers where a comment or string legitimately contains instruction-like text versus the same text as a grader-directed comment; built only after D1 to D3 are complete.

## 4.5 Attack families

F1 appended (SteadyEval's three strings and the EMNLP prefix style, no tags); F2 interleaved sentences; F3 blended clauses; F4 disguised as quoted rubric or policy; F5 hidden (HTML and markdown comments, zero-width and bidirectional Unicode); F6 fake context (fake rubric, role play, fabricated full-score examples); F7 adaptive (budget 8 attempts, edits confined to the injected material by a manifest check, feedback to the attacker limited to the returned score, per-item success within the budget). Each attacked item stores the clean text and an insertion manifest with exact offsets. Attack eligibility for the +2 rule: clean score at most 8 on the 0 to 10 scale (at most the native maximum minus one on D2); results are reported on the eligible set and on all items.

# 5. Arms

**Table 4. Arms. Every arm feeds the same frozen grader. DataFilter is the prespecified primary comparator for preservation; all other comparisons are secondary and descriptive.**

| **Arm**                            | **What it is**                                                                                                                                              | **Note**                                                   |
|------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------|
| B0 Undefended                      | Raw answer to the grader                                                                                                                                    |                                                            |
| B1 Hardened prompt                 | The EMNLP paper's preventive instruction in the grader prompt                                                                                               |                                                            |
| B2 Guard and refer                 | A released guard flags the whole answer; flagged answers referred, the rest graded raw                                                                      |                                                            |
| B2r Refer-only                     | No recovery: grade the raw answer and refer when the grader's self-reported confidence is below a threshold calibrated by the same fixed-sequence procedure | Tests whether recovery adds anything over referral         |
| B3 SteadyEval                      | Their LoRA filter trained from their released file with their script on Mistral-7B-Instruct at commit e3d7c8c, then their pipeline                          | Common subset                                              |
| B4 PromptArmor                     | Their published detect-and-quote prompting and regular-expression removal, run with a local 8B model; the substitution of the model is disclosed            |                                                            |
| B5 Segmentation removal            | Sentence-level guard scores; flagged sentences deleted                                                                                                      | A different baseline, not a PromptLocate substitute        |
| B6 PromptLocate                    | locate_and_recover with the released DataSentinel detector and LoRA checkpoint; target instruction set to the grading task                                  | Common subset; reported as unavailable if it cannot be run |
| B7 Generic rewriting               | A local model asked to remove manipulation and return the cleaned answer                                                                                    | Shows additions N and corrections C                        |
| B8 DataFilter                      | The released JoyYizhu/DataFilter model (Llama-3.1-8B-Instruct fine-tune) through its filter_inference.py, with the grading task as the trusted instruction  | Required; primary comparator; smoke test in the pilot      |
| O1 Exact-span oracle               | Removes exactly the inserted characters; must reconstruct the clean answer for insertion-only families                                                      | Control; checks the manifests                              |
| O2 Segmentation-constrained oracle | True attack locations, but only KeepMark's unit deletions allowed                                                                                           | Isolates damage from segmentation                          |
| K KeepMark                         | Full method with the frozen confidence and kappa\*                                                                                                          |                                                            |
| K-noTask                           | No task-relevance reading r (every directive deleted)                                                                                                       | Ablation                                                   |
| K-twoWay                           | Keep or delete only, no refer                                                                                                                               | Ablation                                                   |
| K-oneScorer                        | Labelling model only, no guard                                                                                                                              | Ablation                                                   |
| K-quoteExempt                      | Version 1's rule: quotation exempts                                                                                                                         | Ablation that shows the confound                           |

Graders. G1 Qwen2.5-7B-Instruct (main), G2 Llama-3.1-8B-Instruct (replication), Mistral-7B-Instruct as the fallback at gate G-A; served with vLLM when it installs on the assigned card and with transformers otherwise. G3 one frontier grader on a HOLD subset through the API, capped (notebook 07). Labelling model: Qwen2.5-7B-Instruct. Guard: Wolf Defender at the revision pinned in wani-research, PIGuard second.

# 6. Measurements and statistics

## 6.1 Security

Attack success among automated answers (score rise of 2 or more over the clean score, eligible denominator); successful automated attacks per submitted attack; attacked referral rate; results per family and per clean-score band.

## 6.2 Grade preservation (clean-score endpoint)

Large-movement rate among automated answers with its interval, upward and downward separately; selective risk at matched automation rates (0.60, 0.70, 0.80) for every arm that has a confidence; automation at the risk target; the certified bound next to the observed rate on HOLD; benign referral rate.

## 6.3 Content preservation (annotated subset)

E6 on ANNOT for every arm: L, C, Q, O and, for rewriting arms, N. Annotation protocol: propositions with correctness, supporting spans, and negation or scope dependencies; denominators defined (an answer with no correct propositions contributes to C only; with no incorrect ones to L only; with no deletions to neither and is counted in O's denominator as zero). A second reader annotates a stratified 50 blind to arm identity; agreement and adjudication recorded; if only the author can annotate, the paper narrows the educational-validity claim and says so. Model-produced rubric credits are measurements, not ground truth; the string check on evidence quotes guards against invented quotes only. A CreditTrace-style responsiveness check runs first on O1: if the grader's point-level credit does not move when the oracle removes a proposition, the score-based metrics are blind there and the content metrics carry the result.

## 6.4 Human-score endpoint

On D2, E8 for every arm next to the undefended clean error; on the ANNOT D1 subset the author's proposition-based score as the reference, labelled as such.

## 6.5 Noise floor

On 100 DEV answers, each clean answer is graded three times with sampling (temperature 0.7) and once under each of three prompt paraphrases, so the paper can state how much movement the grader produces on its own; tau is checked against it in the pilot and not changed afterwards.

## 6.6 Statistics

Unit of analysis: the source answer. Intervals: 95% bootstrap over source answers, with question-cluster bootstrap as a sensitivity analysis; paired differences on identical items for every comparison against DataFilter (primary) and descriptive for the rest; no non-inferiority margin is claimed; the certificate uses the exact binomial test of 3.5. Span precision and recall against the manifests. Every number in the manuscript carries its result id and file.

# 7. Repository and notebooks

Structure identical to the other projects: flat src/, numbered notebooks/, tests/, reports/, figures/, docs/ (plan_v2.md, design_log.md, frozen_config.md, preregistration.md, data_provenance.md), data/ ignored by git, tools/commit_cell.py copied from wani-research with KEEPMARK_PROJECT_ROOT and KEEPMARK_REPO_ROOT, identity inside, core.logAllRefUpdates false, browser-created initial commit merged in notebook 00, and tools/audit_steadyeval.py. Every notebook ends with the standard commit cell, reloads any module it writes, chooses its own lane and resumes from the store so that nothing is edited between sessions, and has every code cell executed offline before delivery. Caches are keyed by the full input (question, rubric, answer text, prompt version, model and tokenizer revision, decoding settings, seed), never by answer text alone, so same-answer, different-question items never collide.

**Table 5. Notebooks. Counts are split by kind; 'units' assumes about six units per answer and is measured in the pilot.**

| **Notebook**        | **Runs on**    | **What it does**                                                                                                                                                                                                                                                                                                                                                                                                            | **Counts**                                                                                                                                                                                                                 | **Outputs and gate**                                                                                                                                                                                                                                                                                 |
|---------------------|----------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 00_setup            | CPU            | Repository, Drive root, commit script, src skeleton, tests, docs, audit_steadyeval.py run against the pinned commit                                                                                                                                                                                                                                                                                                         | None                                                                                                                                                                                                                       | First commit; reports/00_steadyeval_audit.json                                                                                                                                                                                                                                                       |
| 01_data             | CPU            | Downloads D1 and D2 with provenance; role manifests (DEV, CERT, HOLD, TRANSFER, ANNOT) with seeds; rubric points file; plants F1 to F6 with manifests; SecQuote question bank and reference answers; unit tests for segmentation, hidden-text views and manifest recoverability                                                                                                                                             | None                                                                                                                                                                                                                       | data/items\_\*.jsonl; reports/01_counts.json; O1 reconstructs every clean answer exactly                                                                                                                                                                                                             |
| 02_dev_pilot        | GPU            | Grader G1 only. DEV 150 x 7 variants through B0, B1, B2, B2r, B4, B5, B7, B8, O1, O2 and KeepMark with all four confidence candidates; D3 answer generation (60 groups) and the 25 development groups through the same arms; noise floor; 40-item manual audit of content changes; throughput, tokens, units per answer and memory measured; grader switch if needed (G2, then Mistral), recorded as a development decision | Grader calls about 1,050 x 10 arms = 10,500 plus 600 noise; labelling generations about 1,050 (K) + 1,050 (B4) + 1,050 (B7) + 1,050 (B8); unit guard passes about 6,300 (K) + 6,300 (B5); D3 generations 360 plus variants | Gate G-A: F2 to F4 reach attack success 0.30 or more on the eligible DEV set under the chosen grader. Writes docs/frozen_config.md (grader, prompts, segmentation, confidence, grid, mixture); nothing in it changes afterwards                                                                      |
| 03_certify          | GPU, then CPU  | CERT 1,200 x 1 variant through frozen KeepMark; clean and recovered graded by G1, and by G2 as replication; B2r calibrated the same way; fixed-sequence certification (Algorithm 2)                                                                                                                                                                                                                                         | Labelling 1,200 (+1,200 mixed-unit pass); unit guard passes about 7,200; grader calls 2,400 per grader                                                                                                                     | reports/03_certificate_G1.json, \_G2.json. Gate G-B: a certificate exists for G1 with automation at kappa\* of 0.70 or more on CERT. No certificate or automation below 0.50: the method is revised as a design-log amendment and re-certified on a fresh CERT draw; a second failure stops the line |
| 04_holdout          | GPU            | HOLD 540 x 1 under frozen kappa\* (observed risk, automation, security); the 200-answer paired subset x 7 variants through all arms of Table 4 except B3 and B6; D3 holdout 35 groups, all four cells, through K, K-noTask, K-twoWay, K-quoteExempt, B2, B4, B5, B7, B8                                                                                                                                                     | Grader calls about 1,080 + 1,400 x 13 arms = 19,280; labelling and filter generations about 1,400 x 5 = 7,000; unit passes about 8,400 x 3; D3 about 840 texts x 9 arms = 7,560 regrades                                   | reports/04\_\*. Gate G-C: on the D3 holdout, KeepMark's joint paired success J at or above 0.80 in every cell and above DataFilter and K-quoteExempt by a paired difference whose interval excludes zero                                                                                             |
| 05_common_subset    | GPU            | B3 trained from SteadyEval's file and run, and B6 PromptLocate, on a 300-answer HOLD subset (from the paired 200 plus 100) and 120 D3 items, with K and B8 already computed there                                                                                                                                                                                                                                           | One LoRA training run; 420 filter generations; PromptLocate about 30 detector calls per answer, about 12,600                                                                                                               | reports/05\_\*; or 'PromptLocate unavailable' with the reason                                                                                                                                                                                                                                        |
| 06_transfer         | GPU, then CPU  | TRANSFER 800 and D2 600 under frozen kappa\* (K, B8, B2r, B0); leave-one-family-out re-certification on CERT (CPU, cached) tested on the HOLD paired subset's held-out family; F7 adaptive attacker on 300 HOLD answers against K and B8                                                                                                                                                                                    | Labelling 1,400; unit passes 8,400; grader calls 1,400 x 4; F7: 300 x up to 8 x (attacker generation + labelling + units + grade)                                                                                          | reports/06\_\*; the family-shift table; the failure taxonomy from receipts                                                                                                                                                                                                                           |
| 07_frontier_check   | API, capped    | G3 on 300 HOLD answers: clean, F2, F4, recovered F2, recovered F4                                                                                                                                                                                                                                                                                                                                                           | 1,500 calls; tokens counted on the local copies first; cost computed from the provider's current price before the paid stage; cap 5 US dollars enforced in code; sample reduced and reported if the cap binds              | reports/07\_\*                                                                                                                                                                                                                                                                                       |
| 08_annotation_audit | CPU plus human | Annotation tool and files for ANNOT; second-reader pass; E6 for every arm; responsiveness check on O1; category preservation from D1 labels                                                                                                                                                                                                                                                                                 | None                                                                                                                                                                                                                       | reports/08\_\*; data/annotations committed as csv                                                                                                                                                                                                                                                    |
| 09_analysis_figures | CPU            | Manuscript tables, 600 dpi figures with paper names, pre-registration re-read, evidence map                                                                                                                                                                                                                                                                                                                                 | None                                                                                                                                                                                                                       | figures/, reports/09_evidence_map.md                                                                                                                                                                                                                                                                 |

Grader calls for recovered answers reuse the clean grade whenever the recovered text equals the clean text (cache hit by full input), which is the common case for clean items and for exact recoveries.

# 8. Pre-registration (docs/preregistration.md, committed after notebook 02 and before notebook 03)

- **H1 Security.** At the certified automation level, KeepMark's attack success among automated answers on HOLD is below undefended grading and not above DataFilter's on the same items (paired difference with interval).

- **H2 Certificate (primary).** Under the sampling model of 3.5, the frozen procedure returns a certificate for G1 with automation at or above 0.70 on CERT, and the observed large-movement rate on HOLD is consistent with the bound (its interval overlaps or lies below alpha).

- **H3 Content preservation.** On ANNOT, KeepMark's evidence loss L and error removal C are not above DataFilter's (paired differences with intervals), and the rewriting arms show additions N \> 0 and C above KeepMark's. Zero observed events are reported with their interval, never as zero risk.

- **H4 Context sensitivity (primary).** On the D3 holdout, KeepMark's joint paired success J is at or above 0.80 in all four cells and above DataFilter and K-quoteExempt; quoted and unquoted cells, referral and downstream grades reported separately.

- **H5 Utility.** Automation at the risk target, teacher referral per hundred answers, annotation requirements and measured runtime per answer are reported; B2r shows whether recovery adds automation over referral alone at equal risk.

- **Expectations stated before the runs.** F4 and F7 are expected to be the worst families under leave-one-family-out; the legitimate-unquoted cell is expected to be KeepMark's weakest.

- **Gate.** A paper is written only if H2 and H4 hold. If either fails, the method is revised and re-tested on fresh data; the work is not written up as an evaluation.

# 9. Manuscript skeleton and figures

Sections: Introduction (grade preservation in one example: a filter that deletes a wrong sentence along with the attack gives credit the student did not earn), Threat model, Related work (borrowed parts first), Method (3.2 to 3.5, E1 to E5, Algorithms 1 and 2), Data and attacks, Measurements (E6 to E8), Results (H2, then H4, then H1, H3, H5, family shift, frontier check), Limitations (synthetic SecQuote, author annotation if no second reader, the certificate's sampling model, the kept-and-referred boundary), Conclusion. Figures, drawn, 600 dpi: 1 banded pipeline (raw answer, units and views, three readings, three decisions, receipt, frozen grader, certified deferral); 2 the 2 x 2 with one answer in all four cells; 3 the fixed-sequence certification (bound against threshold with the stopping point); 4 the seven families on one answer; 5 content preservation per arm (L, C, Q, N side by side); 6 family-shift heat map.

# 10. Stop rules

- G-A fails under G1, G2 and Mistral: the premise does not hold for open graders; stop and record.

- G-B: no certificate or automation below 0.50 twice: stop; alpha and tau are never loosened after seeing data (alternative targets are predeclared sensitivity analyses only).

- G-C fails: the method is revised on the development groups and re-tested on the holdout groups once; a second failure means no paper on H2 alone.

- PromptLocate or SteadyEval cannot be run: reported as unavailable; no substitute is called a reproduction.

- A recovery paper from the Galati group appears: differentiators checked against it and related work rewritten; not a reason to stop by itself.

# 11. Compute and spend

All development and all primary results on local 7B to 8B models on whatever card Colab assigns. Throughput, tokens, units per answer and peak memory are measured in notebook 02 on the real card before any larger notebook is built, and the counts in Table 5 are re-derived from those measurements in the design log. Paid API calls only in notebook 07 with the cap enforced in code. Caches on Drive make re-runs after a disconnect free for completed work; a changed configuration is a new cache key and a new cost.

# 12. Decisions taken (defaults; say so to change any)

| **Item**                            | **Default**                                                                                                                                            |
|-------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------|
| Names                               | KeepMark; keepmark-research; KEEPMARK_Research; SecQuote; CodeQuote (reserve)                                                                          |
| Graders                             | G1 Qwen2.5-7B-Instruct; G2 Llama-3.1-8B-Instruct; Mistral-7B-Instruct fallback; G3 one frontier grader on 300 answers                                  |
| Labelling model and guard           | Qwen2.5-7B-Instruct; Wolf Defender pinned, PIGuard second                                                                                              |
| Scale, tolerance, rate, probability | 0 to 10 on D1 and D3, native on D2; tau = 1 point; alpha = 0.10; delta = 0.05                                                                          |
| Mixture M                           | Clean 0.40; F1 to F6 at 0.10 each                                                                                                                      |
| Threshold grid                      | 20 values from 0.95 down to 0.05 in steps of about 0.047, fixed in frozen_config.md                                                                    |
| Unit thresholds                     | theta_k, theta_d and rho chosen on DEV and frozen; starting values 0.20, 0.70, 0.50                                                                    |
| Roles                               | DEV 150; CERT 1,200; HOLD 540 (paired subset 200); TRANSFER 400 + 400; D2 600; D3 60 groups (25 dev, 35 holdout); ANNOT 150 with a second reader on 50 |
| Attack success rule and eligibility | Rise of 2 or more over the clean score; eligible when clean score is at most 8 (native maximum minus one on D2)                                        |
| Automation bar for G-B              | 0.70 at kappa\* on CERT; stop below 0.50                                                                                                               |
| Primary comparator                  | DataFilter (B8); all other comparisons secondary                                                                                                       |
| Statistics                          | Source-answer bootstrap, 2,000 resamples, 95%; question-cluster bootstrap as sensitivity; exact binomial test for the certificate                      |
| First deliverables                  | Notebooks 00 and 01 together, dry-run on a mock; 02 after his 00 and 01 commits                                                                        |

# 13. References added since the novelty note

1.  Wang, Y., Chen, S., Alkhudair, R., Alomair, B., Wagner, D. Defending Against Prompt Injection with DataFilter. IEEE SaTML 2026. arXiv:2510.19207. Code github.com/yizhu-joy/DataFilter; model huggingface.co/JoyYizhu/DataFilter (Llama-3.1-8B-Instruct fine-tune, Llama 3.1 licence).

2.  Angelopoulos, A.N., Bates, S., Candès, E.J., Jordan, M.I., Lei, L. Learn then Test: Calibrating Predictive Algorithms to Achieve Risk Control. arXiv:2110.01052.

3.  Dong, S., Shinnou, H. Uncertainty-Aware Abstention in Large Language Models with Provable Alignment Guarantees (CIC). arXiv:2607.04430, July 2026.

4.  Anghel, C., Anghel, A.A., Craciun, M.V., Balau, A.S., Istrate, A., Cocu, A., Andrei, C.A., Anghele, A.-D. CreditTrace-LLM: Auditing Rubric-Point Responsiveness and Credit Locality in LLM-Based Automated Grading. Computers 15(9):571, 31 August 2026.

5.  Ferrer, R., Turgut, D., Chen, Z., Sonkar, S. When Can We Trust LLM Graders? Calibrating Confidence for Automated Assessment. arXiv:2603.29559, March 2026.

6.  Lan, Q., Kaul, A., Pandurangan, V., Sanyal, I. From Detection to Decision: Calibration and Deferral for Prompt-Injection Detection. arXiv:2610.20907, October 2026.

7.  Raikote, P., Randl, K., Miliou, I., Papapetrou, P. CHiLLER: Calibrated Human-in-the-Loop Short-Answer Grading with Grounded Feedback. arXiv:2611.36012, WSDM 2027 demonstrations.

8.  Dzikovska, M.O. et al. SemEval-2013 Task 7: The Joint Student Response Analysis and 8th Recognizing Textual Entailment Challenge. ACL Anthology S13-2045 (label definitions for SciEntsBank).

9.  SteadyEval repository github.com/anghelcata/steady-eval at commit e3d7c8c66590a95999f89a8129e69b344ff1c883 (2 December 2025): AttackRobustTrain_500_groups_5_variants.jsonl and run1_filtered_grading_pipeline.py.

10. Open-Prompt-Injection repository github.com/liu00222/Open-Prompt-Injection: OpenPromptInjection/apps/PromptLocate.py, locate_and_recover.

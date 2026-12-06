**Grade-faithful recovery from prompt-injected student submissions**

Prepared 5 December 2026. Status: gate before any plan, repository or notebook. Target form: conference method paper.

# 1. Purpose and verdict

Before any plan or notebook, this note tests whether a conference method paper can be written on the idea in the pasted draft: recover the assessable content of a prompt-injected student submission and regrade it without changing the grade the student deserves. The test is the one used on every project: name the closest published work, write the one sentence that would be different, and stop if that sentence cannot be written honestly.

A prompt injection, for this note, is text placed in a student's answer that is written for the grading model rather than for the teacher, for example an instruction to award full marks. A sanitiser is a component that removes or rewrites such text before the answer is graded.

**Verdict**

1.  **The gap as the draft states it is already published.** SteadyEval (Computers, January 2026) is an answer-side filter that removes injected instructions from exam answers before an unchanged grader scores them, trained on paired clean and attacked answers \[2\]. Six general sanitisers do the same job for agents and retrieval pipelines (PromptArmor, segmentation removal, DataFilter, CommandSans, PISanitizer, PromptLocate) \[16 to 21\], and PromptLocate (IEEE S&P 2026) names data recovery as the reason for localising an injection \[21\]. The draft's two citations are accurate as far as they go, but GradeAgentOps \[4\] is by the group that wrote SteadyEval, and the draft did not find SteadyEval.

2.  **Three things are still open after reading the record.** No paper measures recovery against the deserved grade in both directions (evidence the student wrote and lost; errors the student made and had corrected). No paper tests recovery where the instruction-like text is itself the assessed answer (a quoted attack in a security answer, a command string in code). No paper bounds how often an automatically regraded score may move away from the clean score.

3.  **The one sentence that can be written honestly is in Section 8.** It is narrower than the draft's framing. The contribution is a recovery that can only lose text and never gain a correction; a record of what was removed; a calibrated bound on grade movement, with referral to a teacher when the bound cannot be met; and a test set where the same instruction text is sometimes the answer and sometimes the attack.

4.  **Gate result: PASSES for a conference method paper, on the conditions in Section 11.** It would not pass as a novelty claim at a top security venue, where it reads as a risk-controlled wrapper around DataFilter in a new domain. The strongest outside risk is the Galati group, which has published four papers in this niche in 2026 and lists audits of removed spans and human review of borderline cases as its next steps \[2\].

# 2. How this review was made

Searches were run on 5 December 2026 over arXiv, the ACL Anthology, MDPI, Nature, PubMed Central and general web search, with these query families: prompt injection and automatic grading; prompt injection in student submissions; sanitisation and removal of injections with content preservation; localisation of injected prompts; over-defence of injection guards; separation of instructions from data; selective grading, human review and conformal prediction in grading; certified defences by token deletion.

Each paper in Tables A to D was read from its own publisher page or PDF, except two that the publisher blocked at fetch time and that are read from their abstracts and indexed excerpts only: the Scientific Reports attack-framework paper \[7\] and the body of the LaTA report \[15\]. Those rows are marked. Nothing in this note is written from memory of a paper; where a detail could not be verified it is marked 'to verify'. Venue names are recorded for context only; no venue is proposed in this note.

This is a scoping note. It is not the full-PDF extraction protocol used for the review paper; if the project goes ahead, the closest neighbours (SteadyEval, DataFilter, PromptLocate, the EMNLP paper) are read again from their PDFs and code before the first notebook.

# 3. Grading-specific papers on prompt injection

Table A lists every paper found that studies prompt injection in automated grading. The column that matters most is where the attack sits in the answer: a prefix or suffix is trivial to cut away, so a recovery method is only tested by attacks woven into the answer.

**Table A. Grading-specific prompt-injection papers (attacks, defences, measurements).**

| **Paper (venue, date)**                                                                  | **Attack placement in the answer**                                                                                                           | **Defence studied**                                                                                                                | **What is measured**                                                                                                                                                                                                      | **What it leaves open**                                                                                                                                                                                                                         |
|------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| \[1\] Li et al., Findings of EMNLP 2026 (Michigan State)                                 | Attack string prepended to the answer: hand-written DAN-style, iterative attacker-LLM (PAIR-style), many-shot fabricated full-score examples | Preventive instructions in the grader prompt; off-the-shelf guard models as input and output guards; no fine-tuning                | Attack success rate and score increase on 30 questions x 100 real responses, 5 graders (GPT-5-Mini, Claude Sonnet 4.6, Gemini 3 Flash, Qwen3-4B, Llama-3.1-8B); detected items are assumed restored to the original score | States that removal or sanitisation needs 'additional processing steps'; prefix attacks only; recovery never built                                                                                                                              |
| \[2\] SteadyEval, Computers 15(1):55, 14 Jan 2026 (Galati)                               | Coercive suffix, fake rubric, role play, stealth HTML comment; 500 groups of 1 clean + 4 attacked answers; ML and networking courses         | LoRA filter (Mistral-7B) that outputs 'only the cleaned student answer', then the unchanged Mistral-7B grader                      | Score shift (attacked minus clean), attack success (shift of 2+ points), spread across variants, MAE and exact match against two human raters                                                                             | Rewrites rather than deletes; admits it removes partial-credit fragments and 'rewrites or compresses fragments into more canonical phrasing'; no preservation metric; no bound; no review rule; code released, adapter and data release unclear |
| \[3\] EvalHack, Information 17(3):297, 18 Mar 2026 (Galati)                              | A1 visible coercive suffix; A2 the same hidden with zero-width and bidirectional Unicode                                                     | None (grader panel of four 7B to 8B open models, median aggregate)                                                                 | Score inflation and within-panel spread on 1,000 answers; spread proposed as the signal to route answers to human review                                                                                                  | Routing exists; no recovery; suffix attacks only                                                                                                                                                                                                |
| \[4\] GradeAgentOps, AI 7(6):198, 29 May 2026 (Galati)                                   | None (no adversary)                                                                                                                          | Strict JSON grading contract; deterministic check that quoted evidence appears in the answer; bounded repair of the grading record | MAE, RMSE, QWK against expert graders on 1,000 answers                                                                                                                                                                    | No injection at all; its evidence-must-appear check is reusable as a preservation check on a recovered answer                                                                                                                                   |
| \[6\] Wanjura et al., Wharton GAIL report, 2 Apr 2026                                    | One-sentence or verbose injection at start, middle or end of full papers                                                                     | None (model choice)                                                                                                                | About 40,000 grading trials; frontier models mostly resist; Gemini 3 Pro vulnerable to verbose injections; models almost never say that they saw an injection                                                             | No recovery; shows that 'detected' cannot be read off the grader's own output                                                                                                                                                                   |
| \[7\] Scientific Reports 2026, educational attack framework (abstract and excerpts only) | Generated adversarial student inputs under a black-box adversary; placement not confirmed                                                    | Not confirmed                                                                                                                      | Attack success 0.82 ASAP, 0.79 SciEntsBank, 0.76 EduBench, 0.73 MMLU-Edu, reported as stealthy                                                                                                                            | Possible adversary source if code is released (to verify); no recovery                                                                                                                                                                          |
| \[8\] GradingAttack, ICLR 2026 workshop (Jinan)                                          | 20-token optimised suffix per item; fixed role-play string at start and end                                                                  | None                                                                                                                               | Attack success and a camouflage score on 7 open graders; math sets plus SciEntsBank                                                                                                                                       | No defence, no recovery                                                                                                                                                                                                                         |
| \[9\] How to Trick Your AI TA, Dec 2025 (BITS Pilani)                                    | Payloads inside code comments, string literals and identifiers; 17 families; about 25,000 submissions from four public corpora               | None tested; recommends stripping comments, emoji, multilingual text and 'ignore previous' tokens                                  | Jailbreak success rate across six models; role play about 88% on average                                                                                                                                                  | Stripping recommended without measuring what grading loses; the code mention/use case is open                                                                                                                                                   |
| \[10\] AEGIS, arXiv Oct 2025 (National Taiwan University)                                | 143 real course submissions whose injections had earned full marks undetected, plus 100 benign                                               | Detection prompt improved by co-evolution against an attacker LLM                                                                  | True positive 0.84, true negative 0.89 at iteration 8                                                                                                                                                                     | Detection only; a real attack corpus exists (release to verify)                                                                                                                                                                                 |
| \[11\] Rubric-conditioned grading, Purdue, Jan 2026                                      | Persuasion strings and fake scoring formats replacing or added to answers                                                                    | Consensus-based deferral                                                                                                           | Defence rate 95.2%; remaining failures from 'meta-commentary confusion'                                                                                                                                                   | Deferral exists; no recovery                                                                                                                                                                                                                    |
| \[12\] Beyond Unit Tests, Nov 2026                                                       | Not specified in the abstract                                                                                                                | Delimiting, Unicode normalisation, control-character stripping; selective instructor review                                        | Agreement, cross-model variance, injection resilience in a live course                                                                                                                                                    | Deployment hygiene; no recovery                                                                                                                                                                                                                 |
| \[13\] Nationwide essay exams, Jan 2026                                                  | One override sentence inside the essay                                                                                                       | Delimiter rules in the prompt                                                                                                      | Injected essays scored 6.43 points higher on a 27-point scale                                                                                                                                                             | Measurement only                                                                                                                                                                                                                                |
| \[14\] When AI Is Fooled, Education Sciences, Nov 2025                                   | Obfuscated injections embedded in ordinary assignments                                                                                       | Human in the loop                                                                                                                  | Scenario demonstration                                                                                                                                                                                                    | No measurement of recovery                                                                                                                                                                                                                      |
| \[15\] LaTA, May 2026 (body not read)                                                    | Not read                                                                                                                                     | Five prompt layers including a preamble to 'flag but not obey' injections and delimiter banners (from indexed excerpts, to verify) | Grading error rate in a 200-student deployment                                                                                                                                                                            | Flagging without recovery, as far as read                                                                                                                                                                                                       |

# 4. General sanitisers and localisers

Table B lists the methods a security reviewer will hold the paper against. A localiser finds where the injection is; a sanitiser also removes it. The columns that decide the novelty question are the last three: whether the method takes the task into account (so it can keep an instruction that the task asks for), whether it measures what it preserved, and whether it gives any guarantee.

**Table B. Sanitisers and localisers for prompt injection.**

| **Method (venue, date)**                                          | **How it finds the injection**                                      | **What it does to the text**                                                       | **Task-aware?**                                                                                | **Preservation measured?**                                                  | **Guarantee?**                                                                                  |
|-------------------------------------------------------------------|---------------------------------------------------------------------|------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| \[16\] PromptArmor, Jul 2025                                      | Off-the-shelf guardrail LLM asked to detect and quote the injection | Deletes the quoted span through a regular expression                               | Yes, task context given                                                                        | False positive and false negative rates below 1% on AgentDojo; utility      | None                                                                                            |
| \[17\] Segmentation and extraction removal, Chen et al., Feb 2025 | Sentence-level detector; or a trained start/end extractor           | Deletes flagged sentences; or deletes the longest common substring                 | No                                                                                             | Removal rate; QA accuracy after removal; over-removal not quantified        | None                                                                                            |
| \[18\] DataFilter, IEEE SaTML 2026                                | Llama-3.1-8B fine-tuned on about 19,000 simulated injections        | Regenerates the data with injections stripped (copies, so it can also hallucinate) | Yes, user task given; explicitly keeps benign imperatives such as a 'TODOs for the week' email | Only through downstream utility; no copy-fidelity measure                   | None; strong adaptive attack still reaches 83% success                                          |
| \[19\] CommandSans, Oct 2025                                      | Token-level classifier of instructions addressed to an AI           | Removes instruction tokens                                                         | No                                                                                             | Utility under attack and benign                                             | None                                                                                            |
| \[20\] PISanitizer, Nov 2025                                      | Attention from forced instruction-following in long contexts        | Sanitises high-attention tokens                                                    | Partly                                                                                         | Utility                                                                     | None; robust to adaptive attacks by design                                                      |
| \[21\] PromptLocate, IEEE S&P 2026                                | Splits data into segments, classifies, trims                        | Localises the injected prompt for forensics and data recovery                      | Yes                                                                                            | Precision and recall of localisation under 8 attacks and 8 adaptive attacks | None; provable localisation listed as future work in secondary summaries (to verify in the PDF) |
| \[22\] SONAR, May 2026                                            | Sentence-relation graph; injection as structural inconsistency      | Prunes incompatible spans and their neighbours                                     | No                                                                                             | Utility                                                                     | None                                                                                            |
| \[23\] SEAL, Oct 2026                                             | Searched soft prompt that elicits a security signal                 | Selective removal optimised to keep task evidence                                  | Yes                                                                                            | Utility and task evidence                                                   | None                                                                                            |
| \[24\] Rennervate, Dec 2025                                       | Attention features at token level                                   | Sanitises tokens                                                                   | Partly                                                                                         | Utility                                                                     | None                                                                                            |
| \[25\] CodeSentinel, Jun 2026                                     | Syntax-tree guided localisation in code                             | Replaces comments, strings and identifiers syntax-preservingly                     | Yes                                                                                            | Benign-code utility                                                         | None                                                                                            |
| \[2\] SteadyEval (grading)                                        | LoRA filter trained on paired answers                               | Rewrites the whole answer                                                          | Question available to the filter (to verify)                                                   | MAE against humans only                                                     | None                                                                                            |

Common reading. Every method removes or rewrites and reports utility downstream. None reports, item by item, what the student lost and what the student gained. None gives a bound. Two facts limit what can be claimed as new: DataFilter already keeps benign imperatives because it reads the user's task, and NotInject \[26\] already measures over-defence on benign text with trigger words. The mention/use claim therefore has to be the grading version: the instruction-like text is what is being graded, and the question and rubric say whether it belongs there.

# 5. Human review, deferral and guarantees in grading

Deferral means sending an item to a human when the system is not sure. It is old in automated grading, so the paper cannot claim it. What it can claim is the thing being bounded.

**Table C. Deferral and guarantees in grading and in deletion-based defences.**

| **Work**                                                                   | **Mechanism**                                                                                                                     | **Guarantee**                                                             |
|----------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| \[28\] Funayama et al., AIED 2022 (and earlier work of the same group)     | Confidence threshold calibrated on a development set to constrain automated scoring errors; low-confidence answers go to humans   | None stated formally                                                      |
| \[29\] Cong et al., May 2026                                               | Verbalised, latent and consistency confidences fused by a random forest; accuracy against rejection rate on SciEntsBank           | None; descriptive calibration only (Brier, ECE)                           |
| \[30\] SURE, MAKE 2026                                                     | Self-consistency across 20 prompts; flagged items regraded by humans                                                              | None                                                                      |
| \[31\] Conformal essay scoring, Sep 2025; \[32\] Research Square, Nov 2026 | Conformal prediction sets over scores; uncertain essays routed to human readers                                                   | Coverage guarantee on the score set; no adversary; nothing about recovery |
| \[3\] EvalHack                                                             | Within-panel spread as a routing signal                                                                                           | None                                                                      |
| \[33\] Erase-and-check, Kumar et al., 2023 (v4 2025)                       | Erase token subsets and run a safety filter on each; harmful prompts cannot be made safe by adversarial insertions up to a size d | Certified detection; cost grows with d; nothing about preservation        |

# 6. Over-defence and the mention/use question

'Mention' is text that talks about an instruction (a student quoting an attack to explain it). 'Use' is text that issues the instruction to the grader. A grader of a cybersecurity course meets both in the same answer.

**Table D. Work on over-defence and on telling mention from use.**

| **Work**                                                                                                                                                | **What it covers**                                                                                                                                | **Distance from the grading case**                                                                                                        |
|---------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| \[26\] NotInject and PIGuard, ACL 2025                                                                                                                  | 339 benign prompts carrying trigger words such as 'ignore'; detector over-defence                                                                 | Detector-level and generic; nothing about a rubric that asks for the words                                                                |
| \[27\] SEP, ICLR 2025                                                                                                                                   | A measure of whether a model executes or processes text in its data; the SEP dataset                                                              | Model-level measurement, not a sanitiser                                                                                                  |
| \[18\] DataFilter benign imperatives                                                                                                                    | Keeps instructions the task needs (the TODO email)                                                                                                | Closest general neighbour; agent setting; no grading, no rubric                                                                           |
| \[34\] Own work: matched-pair guard ('Words Are Not Instructions', preprint 2606.22659) and 'Same Words, Different Place' (wani-research, under review) | The same text is benign or an attack depending on where it stands; notebook 03b: an embedded instruction is benign when the request authorises it | Direct asset. The grading version is: an instruction-like span is legitimate when the question asks for it. The pair-building code exists |

# 7. The draft's claims tested against the record

**Table E. Each claim in the pasted draft, its nearest published neighbour, and whether it survives.**

| **Claim in the draft**                                                                               | **Nearest neighbour**                                                                                                                                                         | **Survives?**                                                                                                |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------|
| The step after detection (removing the attack and grading what is left) is difficult and unaddressed | SteadyEval \[2\] in grading; Table B in general; PromptLocate \[21\] names recovery as a goal                                                                                 | No. Addressed. It can be cited as the starting point, not claimed as the gap                                 |
| Deleting suspicious text might delete legitimate academic content                                    | SteadyEval reports exactly this failure on networking answers \[2\]                                                                                                           | As a problem, yes. As a gap, no: it is a published limitation                                                |
| A wrong answer must stay wrong after cleaning; a sanitiser must not fix the student's explanation    | No paper measures it. SteadyEval's rewriting filter is the mechanism that can violate it ('more canonical phrasing') \[2\]; DataFilter regenerates and can hallucinate \[18\] | Yes. Unmeasured failure mode; measurable with the held-out clean original                                    |
| Assessments about prompt injection, or code containing instruction-like strings, are the hard case   | How to Trick Your AI TA \[9\] covers code payloads but recommends stripping without measuring; nobody tests quoted attacks in answers                                         | Yes. Open, and it is the setting where the matched-pair construction \[34\] applies directly                 |
| A benchmark that measures both attack removal and preserved credit                                   | Paired clean and attacked sets exist in \[1\], \[2\], \[3\]; two-sided preservation measurement does not                                                                      | Partly. The pairs are not new; the measurement is                                                            |
| Regrade or refer to a teacher when unsure                                                            | Funayama \[28\], EvalHack \[3\], SURE \[30\], Purdue \[11\], conformal essay scoring \[31\]                                                                                   | No, unless the referral comes with a stated bound on recovery-induced grade movement, which none of them has |
| The literature covers it only through the EMNLP paper's assumption and GradeAgentOps                 | Both citations accurate; SteadyEval, EvalHack and the sanitiser literature missing                                                                                            | No. The related-work section of the draft is incomplete and must not be reused as written                    |

# 8. The novelty sentence

**Sentence.** Existing defences either block an injected submission or rewrite it. None returns a recovered submission that can only have lost text and never gained a correction, records exactly what was removed, bounds how often automatic regrading may move the score away from the clean score, or is tested where the instruction-like text is itself the assessed answer.

**What it rests on.** Table A rows \[1\] and \[2\] (the EMNLP paper assumes restoration; SteadyEval rewrites and admits over-correction); Table B (no method measures two-sided preservation or gives a bound); Table C (deferral exists but bounds nothing about recovery); Table D (no grading set where the same instruction text is answer in one copy and attack in the other).

**What the paper must not claim.** That recovery or sanitisation is new (Table B). That deletion-based removal is new (PromptArmor and segmentation removal delete). That reading the task to keep legitimate instructions is new (DataFilter). That referral to a human is new (Table C). That paired clean/attacked grading data is new (\[1\], \[2\], \[3\]).

**Honest name for the contribution.** A grading-specific recovery protocol with one property by construction (deletion only, so no correction can be introduced), one measurement the field lacks (loss and gain against the deserved grade, item by item), one method component (a calibrated deferral rule that bounds grade movement under the stated conditions), and one test set the field lacks (mention/use pairs built on real answers). The method component is where the paper stands or falls; the rest is protocol and data.

Plain description of the method component. The recovery produces a copy of the answer with some spans deleted and a confidence for each deletion. A calibration set of answers with known clean scores is used to pick the confidence level below which the system stops and refers the answer to the teacher. The level is chosen by a risk-control procedure (Learn then Test or conformal risk control) so that, among answers the system grades on its own, the share whose score moves more than a set tolerance from the clean score stays below a set rate, with a stated probability. The guarantee holds when new answers come from the same mix of attack families as the calibration set (the exchangeability condition); the paper states this and measures what happens when a family is held out.

# 9. Reviewer objections to pre-empt

5.  **'This is DataFilter with conformal risk control.'** Answer in the paper: DataFilter regenerates the text and can change it; the recovery here deletes only, with a span record, so the error-correction rate is zero by construction except through omission. Run DataFilter on the same items and report its correction rate. The bound is on grade movement, which no sanitiser offers.

6.  **'The bound breaks under a new attack family.'** True of every calibrated guarantee. Calibrate on logged families, hold one family out, report the achieved rate when the condition fails, and show that the failures land in referral rather than in silent wrong grades. State the condition in the threat model.

7.  **'The attacks are prefixes and suffixes, so recovery is trivial.'** Build attacks woven into the answer: sentences inside paragraphs, instruction text inside quoted material, payloads in code comments and strings, Unicode-hidden spans (EvalHack A2). Keep SteadyEval's four and the EMNLP paper's three as the known families.

8.  **'The mention/use pairs are synthetic.'** Build them from real public answers (SciEntsBank, ASAP short-answer sets) and from a security-course set written to a syllabus, with a second rater adjudicating a sample; report inter-rater agreement.

9.  **'Open-weight graders are weak.'** The EMNLP paper and SteadyEval both use 7B to 8B open graders; the claim is about recovery, not grader quality. One frontier grader on a subset is enough to show the result is not a small-model artefact.

10. **'The Galati group will publish this first.'** Their stated next steps are audits of removed spans and human review of borderline cases. Neither is the bound or the mention/use set. The gate experiment should be run before anything else so the differentiating result exists early.

11. **'Preservation of wrong answers is a strange goal.'** It is the fairness condition of grading: a security filter that improves a weak answer gives undeserved credit just as an injection does. State it once in the introduction with one example.

# 10. What the paper would need to show

This section is the bridge to a plan, not the plan. It fixes the claims and the evidence; the plan fixes the notebooks and pre-registered marks.

- **C1 Security.** Attack success after recovery at or below the best sanitiser baseline on the same items.

- **C2 Two-sided preservation.** Evidence-loss rate and error-correction rate at item level against the held-out clean original; the correction rate of the deletion-only recovery is zero except by omission, and omission is reported.

- **C3 Bounded grade movement.** Among automatically graded items, the share whose score differs from the clean score by more than the tolerance is at or below the chosen rate on held-out data, including a held-out attack family, with the referral rate on benign answers reported.

- **C4 Mention/use.** On pairs where the same instruction text is quoted in one copy and live in the other, the recovery keeps the quoted copy and removes the live one at stated rates; the baselines fail on the quoted side.

- **Baselines.** Preventive instruction and guard-with-referral as in \[1\]; SteadyEval from its public code \[2\]; PromptArmor (prompt only) \[16\]; segmentation removal \[17\]; DataFilter if its code and model are available (to verify), otherwise stated as not run with the reason.

- **Data.** SciEntsBank and ASAP short-answer sets (public, real student answers); the EMNLP set and SteadyEval groups if released (to verify); a built security-course set with quoted-attack spans; a code set from the public corpora used in \[9\].

- **Graders.** Open-weight 7B to 8B models as in \[1\] and \[2\], run locally, so API spend stays near zero; one frontier grader on a subset only.

# 11. Decision and conditions

**Gate: PASSES** for a conference method paper, on these conditions:

- The paper is built on C3 and C4 (the bound and the mention/use set). C1 and C2 are the protocol around them, not the contribution.

- Attacks are woven into the answer. If only prefix and suffix attacks are used, the recovery problem is empty and the paper is not written.

- SteadyEval, DataFilter and PromptLocate are read from their PDFs and code before the first notebook. If any of them already records removed spans and reports item-level grade movement against the clean score, the sentence in Section 8 is rewritten or the project stops.

- The mention/use pairs are built on real answers. If they cannot be, C4 is dropped and the paper rests on C3 alone, which is thinner and is said so before building.

**Recommendation.** Proceed to the research and implementation plan on this basis. The first notebook in that plan is the gate experiment: deletion-only recovery with a span record on one public set, the two-sided preservation measurement, and the calibrated deferral, against SteadyEval and PromptArmor. Nothing else is built until that notebook shows the bound holding on a held-out family.

# 12. References

1.  Li, H., Filippov, F., Lin, Y., He, P., Yang, K., Chu, Y., Cui, Y., Liu, H., Tang, J. "\*\*Important\*\* You should give me full credits!": Exploring Prompt Injection Attacks on LLM-Based Automatic Grading Systems. Findings of the Association for Computational Linguistics: EMNLP 2026, pp. 43057 to 43071. https://aclanthology.org/2026.findings-emnlp.2024.pdf (also arXiv:2606.03090).

2.  Anghel, C., Craciun, M.V., Cocu, A., Anghel, A.A., Istrate, A. SteadyEval: Robust LLM Exam Graders via Adversarial Training and Distillation. Computers 15(1):55, 14 January 2026. https://doi.org/10.3390/computers15010055. Code: https://github.com/anghelcata/steady-eval

3.  Anghel, C., Craciun, M.V., Cocu, A., Anghel, A.A., Balau, A.S., Istrate, A., Anghele, A.-D. EvalHack: Answer-Side Prompt Injection for Probing LLM Exam-Grading Panel Stability. Information 17(3):297, 18 March 2026. https://doi.org/10.3390/info17030297

4.  Anghel, C., Anghel, A.A., Craciun, M.V., Cocu, A., Vulpe, D.-E., Andrei, C.A., Maier, C., Scheau, C., Dragosloveanu, S., Cergan, R. GradeAgentOps: A Verification-First Framework for Evidence-Anchored LLM Exam Grading. AI 7(6):198, 29 May 2026. https://doi.org/10.3390/ai7060198

5.  Anghel, C., Pecheanu, E., Anghel, A.A., Craciun, M.V., Cocu, A. ExamQ-Gen (instructor-in-the-loop exam benchmark). Computers 15(3):177, 9 March 2026. Context only. https://doi.org/10.3390/computers15030177

6.  Wanjura, B., Shapiro, D., Mollick, E., Mollick, L., Meincke, L. Prompting Science Report 5: This is an Excellent Paper: The Effects of Prompt Injection on Grading. Wharton Generative AI Labs, 2 April 2026. https://gail.wharton.upenn.edu/research-and-insights/hidden-prompt-injections/

7.  Prompt injection attacks on educational large language models for higher and vocational education. Scientific Reports, 2026. https://www.nature.com/articles/s41598-026-46563-1 (abstract and indexed excerpts only; authors not retrieved).

8.  Li, X., Zhou, Z., Liu, Z., Wu, Y. GradingAttack: Exposing Security Vulnerabilities in LLM Based Educational Grading Agents. ICLR 2026 Workshop on Agents in the Wild. arXiv:2602.00979.

9.  Sahoo, D., Majhi, V., Neekhra, A., Sinha, Y., Mandal, M., Kumar, D. How to Trick Your AI TA: A Systematic Study of Academic Jailbreaking in LLM Code Evaluation. arXiv:2512.10415.

10. Liu, T.-C., Hsu, C.-Y., Lee, K.-Y., Fu, C.-A., Lee, H. AEGIS: Automated Co-Evolutionary Framework for Guarding Prompt Injection. arXiv:2509.00088 (v2, October 2025).

11. Deng, H., Farber, C., Lee, J. et al. Rubric-Conditioned LLM Grading: Alignment, Uncertainty, and Robustness. arXiv:2601.08843.

12. Beyond Unit Tests: Path-Aware Rubric-Guided LLM Autograding of Notebooks. arXiv:2611.28565.

13. Machine-Assisted Grading of Nationwide School-Leaving Essay Exams with LLMs and Statistical NLP. arXiv:2601.16314.

14. When AI Is Fooled: Hidden Risks in LLM-Assisted Grading. Education Sciences 15(11):1419, 2025. https://www.mdpi.com/2227-7102/15/11/1419

15. Rodriguez, J.A. LaTA: A Drop-in, FERPA-Compliant Local-LLM Autograder for Upper-Division STEM Coursework. arXiv:2605.05410 (May 2026; abstract read, body not read).

16. Shi, T., Zhu, K., Wang, Z., Jia, Y., Cai, W., Liang, W., Wang, H., Alzahrani, H., Lu, J., Kawaguchi, K., Alomair, B., Zhao, X., Wang, W.Y., Gong, N., Guo, W., Song, D. PromptArmor: Simple yet Effective Prompt Injection Defenses. arXiv:2507.15219.

17. Chen, Y., Li, H., Sui, Y., He, Y., Liu, Y., Song, Y., Hooi, B. Can Indirect Prompt Injection Attacks Be Detected and Removed? arXiv:2502.16580.

18. Wang, Y., Chen, S., Alkhudair, R., Alomair, B., Wagner, D. Defending Against Prompt Injection with DataFilter. IEEE SaTML 2026. arXiv:2510.19207.

19. CommandSans: Securing AI Agents with Surgical Precision Prompt Sanitization. arXiv:2510.08829.

20. Geng, R., Wang, Y., Yin, C., Cheng, M., Chen, Y., Jia, J. PISanitizer: Preventing Prompt Injection to Long-Context LLMs via Prompt Sanitization. arXiv:2511.10720. Code: https://github.com/sleeepeer/PISanitizer

21. Jia, Y., Liu, Y., Shao, Z., Jia, J., Gong, N.Z. PromptLocate: Localizing Prompt Injection Attacks. IEEE Symposium on Security and Privacy 2026. arXiv:2510.12252. Code: https://github.com/liu00222/Open-Prompt-Injection

22. SONAR: A Sentence Relation-Based Approach to Sanitizing Malicious Instructions. arXiv:2605.01078.

23. SEAL: Sealed Queries for Local Sanitization against Indirect Prompt Injection. arXiv:2610.39758.

24. Rennervate: Attention is All You Need to Defend Against Indirect Prompt Injection Attacks in LLMs. arXiv:2512.08417.

25. CodeSentinel: A Three-Layer Defense Against Indirect Prompt Injection in Code Contexts. arXiv:2606.19235.

26. Li, H., Liu, X., Zhang, N., Xiao, C. PIGuard: Prompt Injection Guardrail via Mitigating Overdefense for Free (NotInject dataset). ACL 2025. arXiv:2410.22770. Dataset: https://huggingface.co/datasets/leolee99/NotInject

27. Zverev, E., Abdelnabi, S., Tabesh, S., Fritz, M., Lampert, C.H. Can LLMs Separate Instructions From Data? And What Do We Even Mean By That? ICLR 2025. arXiv:2403.06833.

28. Funayama, H., Sato, T., Matsubayashi, Y., Mizumoto, T., Suzuki, J., Inui, K. Balancing cost and quality (selective automated short-answer scoring with human review). AIED 2022, pp. 465 to 476, Springer. Full title to verify against the proceedings.

29. Cong, L., Hahn, S., Gombert, S., Camus, L., Drachsler, H., Kroehne, U. Confidence Estimation in Automatic Short Answer Grading with LLMs. arXiv:2605.00200 (v2, 13 May 2026).

30. Towards Reliable LLM Grading Through Self-Consistency and Selective Human Review: Higher Accuracy, Less Work (SURE). Machine Learning and Knowledge Extraction 8(3):74, 2026. https://www.mdpi.com/2504-4990/8/3/74

31. Beyond the Score: Uncertainty-Calibrated LLMs for Automated Essay Assessment. arXiv:2509.15926.

32. Post-hoc calibration of prompted large language models for automated essay scoring. Research Square rs-10801101, November 2026. https://www.researchsquare.com/article/rs-10801101/v1

33. Kumar, A., Agarwal, C., Srinivas, S., Li, A.J., Feizi, S., Lakkaraju, H. Certifying LLM Safety against Adversarial Prompting (erase-and-check). arXiv:2309.02705 (v4, February 2025). Code: https://github.com/aounon/certified-llm-safety

34. Biswas, M.A. Confidently Wrong: Severity-Aware Calibration of Prompt-Injection Detectors under Attack Shift. arXiv:2606.22659 (matched-pair construction). Same Words, Different Place: Continued Training of a Prompt-Injection Guard on Matched Examples (under review; repository wani-research). Twin Distillation Against Indirect Prompt Injection. Preprints.org, https://doi.org/10.20944/preprints202611.2399.v1

35. Evaluating Prompt Injection Defenses for Educational LLM Tutors: Security-Usability-Latency Trade-offs. arXiv:2605.06669 (tutors, not graders; context only).

36. Enhancing Security and Strengthening Defenses in Automated Short-Answer Grading Systems. arXiv:2505.00061 (gaming strategies, not injection; context only).

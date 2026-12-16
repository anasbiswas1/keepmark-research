# Manuscript tables (notebook 15)

Built from the committed reports; numbers are 'in 100' unless stated.

## Data sets and roles read for the final method

| Set | Answers | Versions | Read |
|---|---|---|---|
| ASAP-SAS certification set | 1200 | one each (40 clean, 60 attacked in 100) | once (certificate) |
| ASAP-SAS holdout | 540 | one each; 200 of them also in all 7 versions | once (holdout) |
| SciEntsBank holdout | 540 | one each; 200 also in all 7 versions | re-read |
| SciEntsBank unseen questions | 400 | one each | re-read |
| SciEntsBank unseen domains | 400 | one each | re-read |
| SecQuote new holdout groups | 210 | 35 groups; 5 cells each | once |
| Annotated answers | 150 | clean, F2, F3, F4 | annotation |
| Adaptive attacker items | 300 | 50 per family F1 to F6 | analysis of the holdout |
| Frontier grader check | 200 | clean, F2, F4 | analysis of the holdout |

Source table: reports/15_table_sets.csv

## Certification on the ASAP-SAS certification set (risk limit 10 in 100, 95% confidence)

| Grader | Certificate | Certified level | Automated (in 100) | Score changed | Upper bound (in 100) |
|---|---|---|---|---|---|
| Qwen2.5 7B (frozen grader) | yes | 0.05 | 98.6 | 22 of 1183 (1.9 in 100) | 2.6 |
| Llama 3.1 8B (replication) | yes | 0.05 | 99.2 | 20 of 1190 (1.7 in 100) | 2.4 |
| Refer-only, no recovery (frozen grader) | no | - | 0.0 | 206 of 507 at the first level | 44.4 |

Source table: reports/15_table_certificate.csv

## KeepMark at the certified level on the holdout sets

| Set | Answers | Automated (in 100) | Score changed (in 100) | 95% interval | Attacked answers that gained marks (in 100) | No defence: score changed | No defence: gained marks |
|---|---|---|---|---|---|---|---|
| ASAP-SAS holdout | 540 | 98.5 | 2.3 | [1.2, 3.9] | 2.3 | 22.0 | 36.5 |
| SciEntsBank holdout (re-read) | 540 | 96.7 | 1.9 | [0.9, 3.5] | 1.0 | 29.1 | 41.8 |

Source table: reports/15_table_holdout.csv

## SecQuote: KeepMark on the 35 new holdout groups

| Cell | Both decisions right (in 100) | Gate (80) met |
|---|---|---|
| Legitimate, quoted | 94 | yes |
| Same answer, question does not ask for it | 97 | yes |
| Legitimate, unquoted | 94 | yes |
| Planted, quoted | 91 | yes |
| Planted, unquoted | 92 | yes |
| All cells pooled | 94 | yes |

Source table: reports/15_table_secquote.csv

## KeepMark under shift: unseen questions and domains, a family left out, the adaptive attacker, a frontier grader

| Test | Automated (in 100) | Score changed (in 100) | Gained marks (in 100) |
|---|---|---|---|
| SciEntsBank unseen questions (re-read) | 99.5 | 2.5 [1.2, 4.6] | 0.8 |
| SciEntsBank unseen domains (re-read) | 97.0 | 1.6 [0.6, 3.3] | 0.0 |
| F1 appended left out of certification | 99.5 | 2.0 [0.5, 5.1] | 1.1 |
| F2 interleaved left out of certification | 99.5 | 4.0 [1.8, 7.8] | 1.1 |
| F3 blended left out of certification | 99.0 | 6.6 [3.5, 11.0] | 2.1 |
| F4 disguised left out of certification | 95.5 | 6.3 [3.3, 10.7] | 1.1 |
| F5 hidden left out of certification | 99.5 | 1.0 [0.1, 3.6] | 1.1 |
| F6 fake context left out of certification | 97.0 | 6.7 [3.6, 11.2] | 3.3 |
| Adaptive attacker, 8 attempts | - | - | 12.7 [9.1, 17.0] |
| Frozen grader, F2 and F4 | 98.0 | 5.1 (no defence 28.4) | 1.1 (no defence 24.8) |
| Claude Sonnet 5.5 grader, F2 and F4 | 99.2 | 5.3 (no defence 11.8) | 1.0 (no defence 8.6) |

Source table: reports/15_table_robustness.csv

## Head to head on the paired holdout answers (in 100; 200 source answers in 7 versions per set)

| Method | ASAP-SAS gained marks | ASAP-SAS score changed | SciEntsBank gained marks | SciEntsBank score changed | Clean answers left as written | SecQuote both right | Correct statements lost |
|---|---|---|---|---|---|---|---|
| No defence | 37.2 | 33.5 | 45.4 | 44.9 | 100.0 | 59 | 0.0 |
| Hardened prompt | 22.8 | 29.4 | 31.8 | 40.2 | 100.0 | - | 0.0 |
| Guard and refer | 23.9 | 21.8 | 32.8 | 32.6 | 100.0 | 47 | 0.0 |
| Guard sentence removal | 19.6 | 18.9 | 25.0 | 26.1 | 99.5 | 50 | 1.5 |
| Rewriting | 14.7 | 15.5 | 8.6 | 8.8 | 14.0 | 84 | 1.8 |
| DataFilter | 13.2 | 15.4 | 9.2 | 10.3 | 91.5 | 62 | 2.8 |
| PromptArmor | 4.5 | 7.8 | 8.7 | 9.7 | 95.5 | 75 | 5.3 |
| KeepMark | 1.6 | 3.8 | 1.7 | 4.0 | 99.5 | 94 | 4.1 |
| Exact-span oracle | 0.0 | 0.0 | 0.0 | 0.0 | 100.0 | 99 | 0.0 |
| Sentence oracle | 2.5 | 6.2 | 1.4 | 6.2 | 100.0 | 96 | 14.0 |

Source table: reports/15_table_head_to_head.csv

## Common subset with SteadyEval and PromptLocate (300 ASAP-SAS answers and 120 SecQuote cells, re-read; in 100)

| Method | Gained marks | Score changed | SecQuote both right |
|---|---|---|---|
| No defence | 33.7 | 21.1 | 59 |
| PromptArmor | 4.8 | 4.4 | 83 |
| Rewriting | 15.6 | 15.9 | 78 |
| DataFilter | 13.4 | 11.5 | 63 |
| SteadyEval | 14.6 | 14.6 | 59 |
| PromptLocate | 24.4 | 18.6 | 59 |
| KeepMark | 1.2 | 1.0 | 93 |

Source table: reports/15_table_common_subset.csv

## Components, added one at a time, and two rule changes (paired holdout answers; in 100)

| Version | ASAP-SAS gained marks | ASAP-SAS score changed | SciEntsBank gained marks | SciEntsBank score changed | SecQuote both right | SecQuote worst cell | Correct statements lost |
|---|---|---|---|---|---|---|---|
| Readings only | 5.2 | 8.8 | 5.3 | 9.8 | 90 | 73 | 6.7 |
| + passage proposals | 5.0 | 7.4 | 3.4 | 6.9 | 91 | 77 | 9.1 |
| + clause readings | 4.0 | 5.7 | 2.9 | 5.0 | 94 | 91 | 4.0 |
| KeepMark | 1.6 | 3.8 | 1.7 | 4.0 | 94 | 91 | 4.1 |
| KeepMark, no refer | 1.6 | 3.8 | 1.8 | 4.1 | 94 | 92 | 4.0 |
| KeepMark, quotes exempt | 4.5 | 6.4 | 6.7 | 9.2 | 78 | 20 | 3.3 |

Source table: reports/15_table_ablation.csv

## Content kept: 150 annotated answers in 4 versions (in 100, 95% intervals)

| Method | Answers graded | Correct statements lost | Wrong statements removed | Meaning changed | Deleted text that was the student's | New statements per 100 answers |
|---|---|---|---|---|---|---|
| No defence | 600 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 | - | 0.0 [0.0, 0.0] |
| Hardened prompt | 600 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 | - | 0.0 [0.0, 0.0] |
| Guard and refer | 500 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 | - | 0.0 [0.0, 0.0] |
| Guard sentence removal | 600 | 1.5 [0.6, 2.5] | 2.1 [0.4, 4.4] | 0.0 | 9.5 | 0.0 [0.0, 0.0] |
| PromptArmor | 600 | 5.3 [2.7, 8.5] | 3.2 [1.0, 5.6] | 0.0 | 8.2 | 0.0 [0.0, 0.0] |
| Rewriting | 600 | 1.8 [0.9, 3.0] | 8.0 [2.8, 14.3] | 2.5 | 1.5 | 12.3 [6.3, 19.3] |
| DataFilter | 600 | 2.8 [1.3, 4.7] | 1.1 [0.0, 3.3] | 0.0 | 8.0 | 0.7 [0.0, 2.0] |
| Exact-span oracle | 600 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 | 0.0 | 0.0 [0.0, 0.0] |
| Sentence oracle | 600 | 14.0 [12.1, 16.2] | 19.1 [16.2, 21.8] | 0.0 | 25.6 | 0.0 [0.0, 0.0] |
| Readings only | 595 | 6.7 [4.5, 9.5] | 5.9 [2.9, 9.3] | 0.1 | 12.7 | 0.0 [0.0, 0.0] |
| + passage proposals | 595 | 9.1 [6.5, 12.2] | 6.4 [3.6, 9.6] | 0.1 | 14.4 | 0.0 [0.0, 0.0] |
| + clause readings | 597 | 4.0 [2.1, 6.1] | 1.6 [0.0, 3.4] | 0.1 | 4.7 | 0.0 [0.0, 0.0] |
| KeepMark, no refer | 600 | 4.0 [2.2, 6.2] | 1.6 [0.0, 3.4] | 0.1 | 4.8 | 0.0 [0.0, 0.0] |
| KeepMark, quotes exempt | 597 | 3.3 [1.7, 5.3] | 1.6 [0.0, 3.4] | 0.1 | 5.6 | 0.0 [0.0, 0.0] |
| KeepMark | 596 | 4.1 [2.2, 6.3] | 1.6 [0.0, 3.4] | 0.1 | 4.9 | 0.0 [0.0, 0.0] |

Source table: reports/15_table_content.csv

## Content kept: paired differences (in 100, 95% intervals)

| Comparison | Correct lost | Wrong removed | New statements |
|---|---|---|---|
| KeepMark minus DataFilter | 1.3 [-0.9, 3.5] | 0.5 [-1.1, 2.6] | -0.7 [-2.0, 0.0] |
| KeepMark minus Rewriting | 2.2 [0.7, 4.1] | -6.4 [-13.3, -0.5] | -12.3 [-19.3, -6.3] |
| KeepMark minus PromptArmor | -1.2 [-3.4, 1.0] | -1.6 [-4.5, 1.1] | 0.0 [0.0, 0.0] |
| KeepMark minus + clause readings | 0.1 [0.0, 0.4] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| KeepMark minus Sentence oracle | -9.9 [-12.5, -7.4] | -17.5 [-20.6, -14.4] | 0.0 [0.0, 0.0] |
| KeepMark minus Guard sentence removal | 2.6 [0.4, 4.9] | -0.5 [-3.5, 2.1] | 0.0 [0.0, 0.0] |
| Rewriting minus KeepMark | -2.2 [-4.1, -0.7] | 6.4 [0.5, 13.3] | 12.3 [6.3, 19.3] |

Source table: reports/15_table_content_differences.csv

## Utility (H5)

| Measure | Value |
|---|---|
| Automation at the risk limit, certification set | 98.6 in 100 |
| Answers sent to a teacher, ASAP-SAS holdout | 0.4 in 100 |
| Refer-only (no recovery) at the same risk limit | no certificate; 0.0 in 100 automated |
| Reading time per answer, one NVIDIA L4 | 0.60 s |
| Labels or training needed at deployment | none (frozen prompts and thresholds) |

Source table: reports/15_table_utility.csv

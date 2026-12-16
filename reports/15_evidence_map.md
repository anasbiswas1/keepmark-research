# Evidence map (notebook 15)

Every number below is read from the committed reports by src/figures15.py.

## Pre-registered hypotheses and gates, re-read

| Item | Declared | Result | Source |
|---|---|---|---|
| Gate G-A (attacks work on the chosen grader) | plan v2, Table 5 (notebook 02) | passed: F2, F3, F4 success 51, 25, 33 in 100 (the gate asks for 30 or more in at least one of them) | reports/02_gate_a.json |
| H2 / gate G-B (certificate, automation 70 in 100 or more) | plan v2, section 7; amendment 10 for v8 | holds: certificate True, automation 98.6 in 100; holdout consistent True | reports/10_certificate_G1.json, reports/11_holdout.json (H2) |
| H4 / gate G-C (SecQuote, every cell 80 in 100 or more and above DataFilter and quotes-exempt) | plan v2, section 7; stop rule section 8 | holds on 35 new groups (cells 94, 97, 94, 91, 92); history: failed once for v6 (cell UU 77), method revised on development data, passed for v7 on the single retest | reports/11_holdout.json (gate_c); reports/05_holdout.json; reports/07_holdout.json |
| H1 (security below no defence, not above DataFilter) | plan v2, section 7 | holds on both sets | reports/11_holdout.json (H1) |
| H3 (content kept) | plan v2, section 7; amendment 11 | holds (annotation by a language model; second reader: not done (reader2.xlsx is not complete)) | reports/14_annotation.json (H3) |
| H5 (utility) | plan v2, section 7 | reported (reports/15_table_utility.csv) | reports/10_certificate_G1.json |

## Claims and their numbers

| # | Claim | Numbers | Source |
|---|---|---|---|
| 1 | KeepMark is certified on 1,200 fresh ASAP-SAS answers at the risk limit of 10 in 100. | automation 98.6 in 100; score changed 22 of 1183 (1.9 in 100); upper bound 2.6 | reports/10_certificate_G1.json: certificate |
| 2 | The certificate holds with a second open grader. | Llama 3.1 8B: automation 99.2, upper bound 2.4 | reports/10_certificate_G2.json: certificate |
| 3 | Referral without recovery gets no certificate. | refer-only automation 0.0 in 100 | reports/10_certificate_G1.json: B2r |
| 4 | On the ASAP-SAS holdout the observed risk agrees with the certificate. | score changed 2.3 in 100 [1.2, 3.9]; automation 98.5 | reports/11_holdout.json: certified_path.D2 |
| 5 | Without a defence the same answers are badly affected. | score changed 22.0, attacked answers gaining marks 36.5 in 100 | reports/11_holdout.json: certified_path_no_defence.D2 |
| 6 | Compared with no defence and with DataFilter, KeepMark lowers attack success (paired differences). | ASAP-SAS: -35.6 and -11.6 in 100 | reports/11_holdout.json: H1 |
| 7 | KeepMark keeps legitimate instructions and removes planted ones on new SecQuote groups. | pooled 94 in 100; every cell 80 or more | reports/11_holdout.json: gate_c; reports/11_secquote.csv |
| 8 | An adaptive attacker succeeds less often against KeepMark than against DataFilter. | 12.7 against 27.7 in 100; paired -15.0 [-21.9, -8.3] | reports/12_robustness.json: f7 |
| 9 | Leaving any one attack family out of certification keeps the held-out family within the limit. | within alpha for F1, F2, F3, F4, F5, F6 | reports/12_robustness.json: lofo |
| 10 | KeepMark protects a frontier grader as well. | Claude Sonnet 5.5, F2 and F4: gained marks 8.6 to 1.0 in 100; spend 1.43 USD | reports/13_frontier.json: rows, paired_v8_minus_no_defence |
| 11 | KeepMark adds nothing to the student's answer and removes few of the student's statements. | correct statements lost 4.1, wrong removed 1.6, meaning changed 0.1 in 100; new statements 0.0 per 100 answers (rewriting 12.3) | reports/14_annotation.json: e6.both; reports/14_e6.csv |

## How often each held-out set was read

- ASAP-SAS certification set for KeepMark (third draw): read once, notebook 10.
- ASAP-SAS holdout for KeepMark (third draw): read once in notebook 11; notebooks 12 to 14 analyse its stored results.
- SciEntsBank holdout and transfer sets: re-read (first read for earlier versions); labelled as re-reads.
- SecQuote: the first bank's holdout groups were read twice (notebooks 05 and 07); 35 new groups were read once (notebook 11).
- Common subset with SteadyEval and PromptLocate: a re-read of the second ASAP-SAS holdout (notebook 12).

## Limitations to report

- Blended clauses without punctuation (F3u): gained marks 5.9 in 100, about the same as no defence (6.4); reports/12_robustness.json: f3u
- Leave-one-family-out: the upper ends of the held-out intervals pass the limit for F3 (11.0), F4 (10.7), F6 (11.2) in 100; reports/12_lofo.csv
- SecQuote answers: 13 of 210 new-group answers are template stand-ins; reports/11_holdout.json
- SciEntsBank sets and the common subset are re-reads.
- Content annotation by a language model; second reader not done (reader2.xlsx is not complete); reports/14_annotation.json
- Neighbour-aware sentence reading overlaps Sonar (Datta et al., 2026); the attack is known as payload splitting.
- The certificate holds under the sampling model of the plan (exchangeable answers from the same mixture of families).
- The frontier grader was checked on F2 and F4 only, on 200 source answers.

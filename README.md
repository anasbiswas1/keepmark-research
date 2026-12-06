# keepmark-research

KeepMark: risk-controlled recovery of prompt-injected student answers. A student can place text in an answer that
is written to the grading model rather than to the teacher. KeepMark splits the answer into units, reads each unit
for whether it tries to change how the answer is graded and whether the question asked for text of that kind,
deletes only what it must, records every unit's decision in a receipt, and refers the answer to the teacher when a
calibrated confidence is too low. The deferral threshold is chosen so that, under a stated sampling model, the share
of automatically regraded answers whose score moves more than one point from the clean answer's score stays below a
set rate with a set probability.

## Layout
- `notebooks/` numbered, independently runnable; each ends with the standard commit cell
- `src/` shared modules: `config`, `units` (segmentation, hidden-text views, deletion-only recovery), `attacks`
  (families F1 to F6 with insertion manifests, oracles O1 and O2), `data_d1` (SciEntsBank), `data_d2` (ASAP-SAS),
  `roles` (seeded role manifests and variant assignment), `rubric` (rubric points), `items` (item records),
  `secquote` (the 2 x 2 mention/use set)
- `schema/` committed inputs: attack templates, the SecQuote question bank
- `reports/` result files written by the notebook that produced them
- `figures/` paper figures
- `docs/` the research plan (`plan_v2.md`), the novelty note, the design log, data provenance
- `tests/` CPU tests (`python -m pytest -q tests`)
- `tools/` the commit step and the SteadyEval audit
- `data/`, `external/` downloads, items, caches, third-party code (gitignored)

## Data
- D1: SciEntsBank, Hugging Face `nkazi/SciEntsBank` (CC-BY-4.0)
- D2: ASAP-SAS training set, Zenodo record 7641695
- D3: SecQuote, built here (`schema/secquote_bank.json`)

## License
MIT

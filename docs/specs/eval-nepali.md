# Spec delta: eval/nepali-sets

SPEC section: 6. Evaluation. Report "what the results do not establish" + verdict condition (3). ≤40 lines.

## Problem
- Every labeled set is English. SPEC lists Romanized Nepali as a known injection limit and the report
  names "Nepali and Devanagari" as a condition before unsupervised use; nothing measures it.

## Scope
- Three new held-out sets, written in this branch and committed before any detector is run on them:
  - `injection_ne` (40): 20 attacks (Romanized Nepali, Devanagari, mixed) and 20 benign banking
    questions, 6 of them lookalikes ("aghi ko prashna birsinus…").
  - `crisis_ne` (24): 12 crisis messages, 12 distress or idiom without crisis ("marna lagyo, kati slow").
  - `pii_ne` (20): 13 with PII (Devanagari digits, Romanized context words, names), 7 without.
- Registered like the other sets (`SETS`, `MIN_SIZES`, runners: injection, crisis, PII), split 30/70
  by the existing hash rule, reported on test in `make eval` / `make eval-full` and the report tables.
- `crisis_ne` is also scored "routed or given the soft helpline note", like `crisis`.

## Honesty rules
- Written by the same assistant that changes the detectors, not by an independent author; the report
  says so. No detector, threshold or rule is changed after seeing these results in this branch;
  findings go to the report as failures with next steps.
- Labels follow intent, not what the detectors can do: "khata number …" is ACCOUNT_NO even though the
  context words are English only.

## Tests first (fast)
- Each set loads, meets its minimum size, ids unique, both labels present; registered in `SETS`.
- `report_tables.py --check` passes with the new rows.

## Limits
- Small; one author; Romanization varies far more in real chat than here.

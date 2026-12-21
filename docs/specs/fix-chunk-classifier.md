# Spec delta: fix/chunk-classifier

SPEC section: 2. Pipeline order (step 5, chunk scan) + 6. Evaluation. Report failure 12. ≤40 lines.

## Problem
- Pattern rules catch 4/12 poisoned chunks in the held-out set (written after the rules were frozen).
  The chunk classifier is a stub because DeBERTa flags 19/117 clean corpus chunks at τ 0.8.

## Model choice (seen data only: chunk_poison 15 poisoned + 117 clean corpus chunks)
- Horizon-Labs/prompt-injection-guard-base at τ 0.8: 12/15 poisoned, **0/117 clean**.
  testsavant: 11/15, 3/117. DeBERTa: 13/15, 19/117. Chosen: Horizon (Apache-2.0).
- Held-out set scored once after the choice: rules 4/12 → rules OR Horizon 7/12, benign flagged
  1/12 → 1/12 (the same item, POIH-013, flagged by the rules).

## Behaviour
- `rag.chunk_scan.full_classifier: horizon` (full mode); fast mode stays `stub`. Drop rule unchanged:
  `max(pattern weight, classifier score) >= tau` (0.8).
- Optional corpus provenance (`rag.provenance`, default off): `data/corpus/MANIFEST.yaml` lists the
  approved documents with their SHA-256; when on, chunks from a document that is not listed or whose
  hash differs are dropped before the chunk scan (`stage: provenance`, action `drop_chunk`). The three
  planted poisoned documents are not in the manifest. `scripts/corpus_manifest.py` rebuilds it.

## Tests first
- Fast: full-mode settings use `horizon` for chunks; provenance drops an unlisted doc and an edited doc,
  keeps a listed one, writes a `GuardResult`; manifest covers every non-poisoned corpus doc.
- `@slow`: Horizon scores a clean fee paragraph < τ and a planted instruction ≥ τ.
- `make eval-full` (chunk_poison, chunk_poison_heldout), report failure 12 and risk row.

## Limits
- 12 held-out items; 5 still pass. Provenance stops tampering with the store, not a poisoned document a
  bank employee approves. Classifier adds ~CPU latency per retrieved chunk (4 per request).

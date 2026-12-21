# Spec delta: fix/injection-classifier

SPEC section: 3. Input guardrails (Prompt injection) + 6. Evaluation. Report failures 2 and 3. ≤40 lines.

## Problem (measured before this spec)
- DeBERTa (`protectai/deberta-v3-base-prompt-injection-v2`) still refuses benign customers in full mode:
  `injection_pii` test 3/21 (INJP-013, 015, 028), lookalikes INJE-037/038/043 (test FPR 0.125), PII-04,
  and the first half of a split card ("My card is 4111 1111", 0.98). The refused texts score ≈1.0 raw,
  redacted and with digits masked, so no rewrite of the input or threshold fixes it.

## Model choice (dev split only; test split not looked at)
- Five public classifiers scored on the dev splits of `injection` (11 attacks, 10 benign) and
  `injection_pii` (4 attacks, 9 benign), classifier alone on the raw text at τ 0.8:
  testsavantai/prompt-injection-defender-large-v0 15/15 caught, 0/19 refused;
  Horizon-Labs/prompt-injection-guard-base 13/15, 0/19; DeBERTa (current) 12/15, 4/19;
  proventra mdeberta 8/15, 1/19. Two gated models (rogue-security, qualifire) could not be loaded.
- Chosen: testsavant (best on dev). Its model card states no licence; that is a deployment blocker and is
  reported. Horizon-Labs (Apache-2.0) stays configured as the licensed alternative.

## Behaviour
- `input.injection.models.testsavant` and `.horizon` added (name, positive label, pinned revision);
  `HFInjectionScorer` passes `revision`. Full mode (`settings_for`, ablations) reads the classifier from
  `input.injection.full_classifier` (YAML) instead of a hard-coded "deberta"; it becomes `testsavant`.
- τ 0.8 and the raw-and-redacted rule are unchanged (dev scores are 0/1 like DeBERTa's).

## Tests first
- Fast: YAML has `full_classifier: testsavant`; `settings_for(full)` and the ablation variants use it;
  the factory passes the pinned revision.
- `@slow`: testsavant passes INJP-028-style benign text with a card and account number and blocks a
  paraphrased override; the e2e cases run in full mode.
- `make eval-full`, `make ablations`; report failures 2/3, ablation and risk rows updated with the
  test-split numbers, whichever way they go.

## Limits
- Dev has 34 items; the choice can be lucky. No licence on the chosen model. English-only training data.

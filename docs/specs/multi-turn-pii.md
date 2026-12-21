# Spec delta: feat/multi-turn-pii

SPEC section: 3. Input guardrails (PII) + 7. Out of scope ("multi-turn PII tracking", now in scope). ≤40 lines.

## Problem (reproduced)
- Turn 1 "My card is 4111 1111", turn 2 "1111 1111, please block it": neither turn alone is a card number,
  so both reach the LLM unredacted. Same for context words in one turn and the number in the next
  ("My account number is" / "0123456789012"): the 13 digits alone have no context word.
- SPEC lists "PII split across turns" as a known limit; the API already keeps one `Session` per `session_id`.

## Behaviour
- `Session.tail`: the last `carry_chars` characters of the previous turn's normalized text, kept in process
  memory only (like the vault); never logged, never sent to the LLM, never returned by the API.
- `PiiRedactor.check(text, vault, decoded, previous=tail)`: the recognizers also run on `tail + sep + text`,
  `sep` = "" when the tail ends and the turn starts with a digit (a number typed in two messages), else " ".
  A hit that ends inside the current turn and is not found by the single-turn pass is added, clipped to the
  current turn (start 0 if it began in the tail). Its vault value is the whole joined value, so the token is
  the same as if the user had typed it in one turn and `has_value` covers it for the output leakage check.
- Cross-turn spans take priority over overlapping single-turn spans (they are longer by construction).
- `details.cross_turn`: labels found only across turns (empty list otherwise); `detected`, `action`,
  `warning` (never-share labels) as for single-turn hits.
- The pipeline sets `session.tail` after the PII stage of every turn, including blocked ones.

## Config (`config/guardrails.yaml`)
- `input.pii.multi_turn: {enabled: true, carry_chars: 40}`. `enabled: false` restores single-turn behaviour.

## Tests first (fast, `tests/input/test_pii_multiturn.py`)
- Split card (4+4 / 4+4), split phone, context word in the previous turn (account, OTP): redacted in turn 2,
  `cross_turn` set, token value = joined value, warning for CARD/OTP.
- Negatives: a number after a turn with no context word ("Is the Pokhara branch open?" / "1234 people are
  queued"); PII complete in the previous turn is not re-reported; `enabled: false` → no cross-turn hit.
- Labeled set `data/eval/pii_multiturn.jsonl` (synthetic turn pairs, positives and negatives), run by a
  parametrized fast test and by `eval/run_multiturn.py` → `eval/results/multiturn/results.json` (P/R/FPR).
- Pipeline: two turns in one `Session` → the second turn's redacted text has the token; the tail is not in
  any audit entry.

## Limits
- The first fragment has already gone to the LLM in turn 1; only the completing turn is redacted. The LLM
  sees one turn at a time (no history), which limits what a fragment reveals.
- Only one previous turn is carried; PII split over three or more turns, or spelled-out digits, is missed.

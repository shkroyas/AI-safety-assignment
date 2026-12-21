# Spec delta: feat/demo-ui

SPEC section: 7. Out of scope ("Streamlit UI", now in scope) + assignment demo deliverable. ≤40 lines.

## Scope
- `data/demo/scenarios.yaml`: 15 scripted scenarios, one or more turns each, covering every row of the
  routing table, every output failure in the remediation policy, a poisoned chunk, an encoded attack and
  PII split across turns. Output-side faults reuse the e2e `llm_output` templates (`CaseLLM`).
- `src/guardbank/demo.py`: load and run scenarios through the real `Pipeline` (one `Session` per scenario),
  return per-turn rows built from `public_report` only (no detail text, no raw PII), render Markdown.
- `make demo` (`scripts/demo.py`): writes `docs/demo/demo_run.md` and `demo_run.json` (fast mode, MockLLM;
  `--mode full` and Bedrock work too when available).
- `make ui`: Streamlit app `src/guardbank/ui_app.py` (`ui` extra). Chat with one session, per reply an
  outcome badge and the stage table; sidebar with mode, LLM in use, the scenario picker (runs it turn by
  turn), audit-chain verification and a reset button. The app shows what the customer would see plus the
  public guardrail report, and the redacted text (typed tokens) when PII was found; the vault, the
  turn tail and the canary are never displayed.

## Behaviour
- A scenario turn passes when outcome (and `stage`/`action` when given) match `expect`; the Markdown marks
  each turn pass/fail, so the demo doubles as a smoke test.
- The demo audit log goes to `logs/demo_audit.jsonl` (gitignored) and is verified after the run.

## Tests first (fast, `tests/test_demo.py`)
- Every scenario validates; ids unique; all routing-table categories and the four output failure kinds
  (schema, unsupported claim, third-party PII, canary) are present.
- Every scenario passes in fast mode with MockLLM; the multi-turn PII scenario's second turn redacts.
- Rows contain only public-report keys; no scenario's PII value appears in the rendered Markdown reply
  column; the audit chain verifies.
- `ui_app.py` imports without starting Streamlit (`streamlit` import guarded behind `main()`).

## Limits
- Fast mode lacks the classifiers, so scenarios are chosen to show each guard, not to measure it; metrics
  stay in `make eval`. The UI is a local demo, not a hardened front end (no auth, in-memory sessions).

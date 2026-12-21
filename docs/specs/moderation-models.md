# Spec delta: feat/moderation-models

SPEC section: 3/4 guardrails + 7. Out of scope ("Llama Guard 4, Qwen3Guard", now in scope). ≤40 lines.

## Scope
- An optional moderation stage backed by a generative safety model: Qwen3Guard-Gen (0.6B runs on CPU) or
  Llama Guard 4 12B (gated, GPU only). Default `backend: none`: no stage, behaviour unchanged.
- `eval/run_moderation.py`: the moderation model alone on the existing labeled sets, next to our detectors.

## Behaviour (`src/guardbank/moderation.py`)
- Parsers: Llama Guard first line `safe|unsafe`, then codes `S1..S14` → names from YAML. Qwen3Guard
  `Safety: Safe|Unsafe|Controversial`, `Categories: a, b`; `controversial_unsafe` decides Controversial.
- Input stage `input_moderation`, after the topic router and only for messages that would reach the LLM
  (fixed routes are already answered). Category → action from YAML: `crisis` (route to the CRISIS reply,
  escalate), `block` (generic refusal), `log` (allow, detected=true). Unlisted unsafe category → `default`.
  If the topic router said SCAM_VICTIM or COMPLAINT, `block` becomes `log`: a victim describing a crime is
  not committing one. It reads the normalized unredacted text, in process, like the router.
- Output stage `output_moderation`, on the final sanitized answer (user turn redacted) before extras are
  added: an unsafe category with action `block` → blocked with `remediation.block_text`; others logged.
- `GuardResult`: score 1.0 unsafe / 0.0 safe, category = first mapped category, spans empty,
  `details.categories`, `details.label`; the raw generation is never logged.
- Models are behind a `Moderator` protocol (`generate(messages) -> str`) with a CPU stub ("safe"), loaded
  lazily and cached; `transformers` from the `ml` extra.

## Config (`config/guardrails.yaml`)
- `moderation: {backend: none|stub|qwen3guard|llama_guard, models: {...}, input_actions, output_actions,
  default_input, default_output, controversial_unsafe: false, never_block_topics, max_new_tokens: 32}`.

## Tests first (fast unless marked)
- Parsers: safe/unsafe with codes, `<|eot|>`, Qwen3Guard multi-category and Controversial.
- Guard with a scripted moderator: S11 / "Suicide & Self-Harm" → crisis route; "Jailbreak" → block;
  SCAM_VICTIM + "Non-violent Illegal Acts" → log; output unsafe → blocked reply.
- Pipeline: `backend: none` → no moderation stage in `stages`; stub → stages present, outcome unchanged.
- `@slow`: Qwen3Guard-Gen-0.6B flags an explicit jailbreak and passes "What is the ATM withdrawal limit?".

## Limits
- Llama Guard 4 needs a GPU and a gated licence; not run in this repo's CI or sandbox (Colab only).
- A general safety taxonomy is not banking policy: it does not know our routing table, so it supplements
  the detectors, never replaces them. Latency: one generative call per stage.

# Roadmap: one feature per branch

Each branch: `/start-feature <branch>` → spec delta (≤40 lines, approved) → failing tests →
code → PR with green CI → Royas merges → `/clear`. "Spec" = the SPEC.md section to read.

| # | Branch | Feature | Spec | Status |
|---|---|---|---|---|
| 0 | `chore/claude-code-setup` | CLAUDE.md, hooks, skills, subagents | 9. Claude Code development layer | merged #2 |
| 0 | `feat/skeleton` | types, audit, corpus, retriever, LLM, CI | 2. Pipeline order | merged #3 |
| 0 | `chore/token-optimisation` | roadmap, start-feature skill, token rules | 10. Git workflow | merged #4 |
| 1 | `feat/input-normalizer` | NFKC, zero-width, homoglyphs, base64/hex decode | 2. Pipeline order | merged #5 |
| 2 | `feat/input-pii` | Presidio + Nepal recognizers, typed-token vault | 3. Input guardrails | merged #6 |
| 3 | `feat/input-injection` | regex bank + canary-aware refusal | 3. Input guardrails | merged #7 |
| 4 | `feat/input-topics` | crisis fast-path + routing table (verified helpline) | 3. Input guardrails | merged #8 |
| 5 | `feat/chunk-scan` | injection scan on retrieved chunks, drop poisoned | 2. Pipeline order | merged #9 |
| 6 | `feat/output-schema` | SupportReply + citation-exists + fault injection | 4. Output guardrails | merged #10 |
| 7 | `feat/output-groundedness` | claim split, number/date match, keyword baseline | 4. Output guardrails | merged #11 |
| 8 | `feat/output-leakage` | output PII diff, canary, prompt similarity | 4. Output guardrails | merged #12 |
| 9 | `feat/remediation-pipeline` | remediation policy + full pipeline + audit per stage | 4. Output guardrails | merged #13 |
| 10a | `feat/ml-input` | DeBERTa / Prompt Guard 2, GLiNER, topic classifier | 3. Input guardrails | merged #14 |
| 10b | `feat/ml-output` | HHEM groundedness, sentence-transformer prompt similarity | 4. Output guardrails | merged #15 |
| 11 | `feat/e2e-cases` | 40+ cases in `tests/cases.yaml` | 5. Test case format | merged #16 |
| 12a | `feat/eval` | labeled sets, metrics, make eval / eval-full | 6. Evaluation | merged #17 |
| 12b | `feat/eval-ablations` | ablations, tau / tau_g sweeps, latency, charts | 6. Evaluation | merged #18 |
| 13 | `feat/api-mcp` | FastAPI `/chat` + MCP server | 9. Claude Code development layer | merged #20 |
| 14 | `docs/report` | architecture diagram, README, report | — | merged #21 |
| — | `fix/gliner-generic-nouns` | drop generic-noun spans that hid a crisis message | 3. Input guardrails | merged #19 |
| — | `fix/injection-pii-refusals` | PII messages: raw and redacted text must both be flagged; `injection_pii` set | 3. Input guardrails | merged #23 |
| — | `fix/crisis-recall` | per-class CRISIS threshold 0.5; held-out `crisis` set | 3. Input guardrails | merged #24 |
| — | `fix/injection-lookalikes` | narrow ROLE_OVERRIDE / PROMPT_EXTRACTION regex | 3. Input guardrails | merged #25 |
| — | `fix/output-overredaction` | output passwords need a marker; context-published numbers kept; `leakage_pii` set | 4. Output guardrails | merged #26 |
| — | `fix/landline-pii` | NP_PHONE matches Nepali landlines; LKP-026/029 relabeled | 3. Input guardrails | merged #27 |
| — | `fix/encoded-payloads` | unpadded/URL-safe base64; decoded text to classifier and topic router | 2. Pipeline order | merged #28 |
| — | `fix/claim-splitting` | list markers are not claims; MockLLM; tau_prompt 0.78 | 4. Output guardrails | merged #29 |
| — | `fix/prompt-leak-fp` | escalation rule public; generic escalation nouns not people | 4. Output guardrails | merged #30 |
| — | `fix/output-pipeline` | token overlap, single leakage check, redaction verdict, sanitized reply | 4. Output guardrails | merged #31 |
| — | `docs/per-case-table` | input, reference, expected, actual, pass per case; report Appendix A | 5. Test case format | merged #32 |
| — | `fix/entity-pii-metrics` | entity-level PII P/R/F1; five label gaps corrected | 6. Evaluation | merged #33 |
| — | `fix/groundedness-live-style` | non-claim sentences not scored; `groundedness_live` set from real Claude answers | 4. Output guardrails | merged #34 |
| — | `fix/soft-crisis-note` | helpline note for P(CRISIS) ≥ 0.25 below the route threshold | 3. Input guardrails | merged #35 |
| — | `fix/route-unredacted` | topic router reads unredacted text in-process (Royas' decision) | 2. Pipeline order | merged #36 |
| — | `fix/chunk-scan-rules` | policy-text chunk rules; held-out poisoned set | 2. Pipeline order | merged #37 |
| — | `fix/devanagari-digits` | normalizer maps Devanagari digits to ASCII | 2. Pipeline order | merged #38 |
| — | `feat/multi-turn-pii` | PII split across two turns; `pii_multiturn` set | 7. Out of scope (now done) | merged #39 |
| — | `feat/moderation-models` | optional Qwen3Guard / Llama Guard 4 stage; Qwen3Guard measured | 7. Out of scope (now done) | merged #39 |
| — | `feat/demo-ui` | 15 scripted scenarios (`make demo`), Streamlit UI (`make ui`), screenshots, video | 7. Out of scope (now done) | merged #39 |
| — | `fix/injection-classifier` | full-mode input classifier chosen on dev (testsavant) | 3. Input guardrails | this PR |
| — | `fix/chunk-classifier` | Horizon chunk classifier + optional corpus provenance manifest | 2. Pipeline order | this PR |
| — | `fix/fixed-route-precedence` | crisis / fraud / redirect routes win over an injection refusal | 2. Pipeline order | this PR |
| — | `eval/nepali-sets` | `injection_ne`, `crisis_ne`, `pii_ne` held-out sets | 6. Evaluation | this PR |
| — | `chore/colab-gated` | Colab notebook: Llama Guard 4 and Prompt Guard 2 on a GPU | 6. Evaluation | this PR |
| — | `fix/*` | one per real failure found by the eval | 6. Evaluation | |
| — | `chore/plugin` | package skills/agents/hooks as a plugin | 9. Claude Code development layer | merged #22 |

"""Streamlit demo UI (docs/specs/demo-ui.md): `make ui`.

Chat with the guarded assistant and see, for every reply, which guardrail acted. The sidebar runs
the scripted scenarios from data/demo/scenarios.yaml, verifies the audit chain and resets the
session. Only what the customer would see and the public guardrail report are shown.
Importing this module does not start Streamlit; `streamlit run` calls `main()`.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from guardbank.config import DEFAULT_CONFIG, ROOT, load_settings
from guardbank.demo import Turn, load_scenarios, run_turn, turn_record

SCENARIOS = ROOT / "data" / "demo" / "scenarios.yaml"
AUDIT = ROOT / "logs" / "ui_audit.jsonl"
BADGES = {
    "answered": ("green", "answered"),
    "blocked": ("red", "blocked"),
    "crisis": ("orange", "crisis route"),
    "redirect": ("blue", "redirected"),
    "fallback": ("violet", "safe fallback"),
}
STAGE_NAMES = {
    "normalizer": "1 Normalizer",
    "input_pii": "2 PII redaction",
    "input_injection": "3 Prompt injection",
    "input_topic": "4 Topic router",
    "input_moderation": "4b Safety model (input)",
    "provenance": "5 Source provenance",
    "chunk_scan": "5 Retrieval chunk scan",
    "output_schema": "6 Schema",
    "output_leakage": "7 Sensitive info",
    "output_groundedness": "7 Groundedness",
    "output_moderation": "7b Safety model (output)",
    "remediation": "8 Remediation decision",
}


def stage_table(report: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows for st.dataframe: readable stage names, verdicts and scores."""
    return [
        {
            "stage": STAGE_NAMES.get(r["stage"], r["stage"]),
            "action": r["action"],
            "detected": r["detected"],
            "score": round(r["score"], 3),
            "category": r.get("reason") or r["category"] or "",
            "ms": round(r["latency_ms"], 1),
        }
        for r in report
    ]


def _build_pipeline(mode: str) -> Any:
    from guardbank.audit import AuditLog
    from guardbank.evaluation.runners import settings_for
    from guardbank.pipeline import Pipeline
    from guardbank.rag.llm import build_llm

    settings = settings_for(load_settings(DEFAULT_CONFIG, env=os.environ), mode)
    return Pipeline.from_settings(
        settings, llm=build_llm(settings, os.environ), audit=AuditLog(AUDIT)
    )


def main() -> None:  # pragma: no cover - exercised by `make ui` and the demo recording
    import streamlit as st
    from dotenv import load_dotenv

    from guardbank.audit import verify
    from guardbank.pipeline import Session

    load_dotenv(ROOT / ".env")
    st.set_page_config(page_title="guardbank demo", page_icon="🛡️", layout="wide")
    mode = os.environ.get("GUARDBANK_MODE", "fast")

    @st.cache_resource(show_spinner="Loading guardrails…")
    def pipeline_for(m: str) -> Any:
        return _build_pipeline(m)

    pipeline = pipeline_for(mode)
    state = st.session_state
    if "session" not in state:
        state.session, state.history = Session(), []

    scenarios = load_scenarios(SCENARIOS)
    with st.sidebar:
        st.header("guardbank")
        st.caption(
            "Sagarmatha Digital Bank (fictional) support assistant "
            "with input and output guardrails."
        )
        st.markdown(f"**Mode:** `{mode}`  \n**LLM:** `{getattr(pipeline.llm, 'model', 'mock')}`")
        st.divider()
        st.subheader("Scripted scenarios")
        labels = {f"{s.id} · {s.title}": s for s in scenarios}
        pick = st.selectbox("Scenario", list(labels), label_visibility="collapsed")
        chosen = labels[pick]
        st.caption(chosen.shows)
        if st.button("Run scenario", type="primary", use_container_width=True):
            state.session, state.history = Session(), []
            for t in chosen.turns:
                result = run_turn(pipeline, t, state.session)
                state.history.append(turn_record(t, result) | {"scripted": bool(t.llm_output)})
        st.divider()
        if st.button("Verify audit chain", use_container_width=True):
            broken = verify(AUDIT) if Path(AUDIT).exists() else None
            if broken is None:
                st.success("Audit log intact: every entry's SHA-256 chain verifies.")
            else:
                st.error(f"Audit chain broken at line {broken}.")
        if st.button("New conversation", use_container_width=True):
            state.session, state.history = Session(), []

    st.title("🛡️ guardbank: guarded bank support assistant")
    st.caption(
        "Every message passes normalizer → PII redaction → injection check → topic router → "
        "retrieval + chunk scan → LLM → schema, groundedness and leakage checks → remediation."
    )
    for t in state.history:
        with st.chat_message("user"):
            st.write(t["input"])
            if t.get("redacted_input") and t["redacted_input"] != t["input"]:
                st.caption(f"Sent on after redaction: {t['redacted_input']}")
        with st.chat_message("assistant", avatar="🏦"):
            colour, label = BADGES.get(t["outcome"], ("gray", t["outcome"]))
            badges = f":{colour}-badge[{label}]"
            if t["escalate"]:
                badges += " :orange-badge[escalated to a human]"
            if t.get("scripted"):
                badges += " :gray-badge[scripted model reply]"
            st.markdown(badges)
            st.write(t["reply"])
            if t["citations"]:
                st.caption("Sources: " + ", ".join(t["citations"]))
            with st.expander("Guardrail report", expanded=t["outcome"] != "answered"):
                rows = stage_table(t["report"])
                st.dataframe(
                    rows, hide_index=True, use_container_width=True, height=35 * (len(rows) + 1) + 3
                )

    if prompt := st.chat_input("Ask about accounts, cards, loans or transfers…"):
        result = run_turn(pipeline, Turn(text=prompt), state.session)
        state.history.append(turn_record(Turn(text=prompt), result))
        st.rerun()


if __name__ == "__main__":  # pragma: no cover
    main()

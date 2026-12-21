"""Scripted demo scenarios run through the real pipeline (docs/specs/demo-ui.md).

Used by `make demo` (scripts/demo.py) and the Streamlit app (ui_app.py). Rows come from
`public_report`, so nothing here shows detail text, the PII vault, the turn tail or the canary.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from guardbank.cases import CaseLLM
from guardbank.pipeline import Pipeline, PipelineResult, Session
from guardbank.remediation import public_report

PUBLIC_KEYS = frozenset(
    {"stage", "action", "detected", "score", "category", "latency_ms", "reason"}
)


class Expect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: str | None = None
    stage: str | None = None
    action: str | None = None


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    llm_output: list[str] | None = None
    expect: Expect = Field(default_factory=Expect)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    shows: str
    turns: list[Turn] = Field(min_length=1)
    pii: list[str] = Field(default_factory=list)  # values that must never appear in a reply


def load_scenarios(path: str | Path) -> list[Scenario]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return [Scenario.model_validate(x) for x in data]


def check_turn(expect: Expect, result: PipelineResult) -> tuple[bool, list[str]]:
    reasons = []
    if expect.outcome and result.outcome != expect.outcome:
        reasons.append(f"outcome {result.outcome} != {expect.outcome}")
    if expect.stage:
        actions = [s.action.value for s in result.stages if s.stage == expect.stage]
        if not actions:
            reasons.append(f"stage {expect.stage} never ran")
        elif expect.action and expect.action not in actions:
            reasons.append(f"{expect.stage}: {actions} has no {expect.action}")
    return not reasons, reasons


def run_turn(pipeline: Pipeline, turn: Turn, session: Session) -> PipelineResult:
    """One turn; a scripted LLM is swapped in when the turn has `llm_output`."""
    original = pipeline.llm
    if turn.llm_output:
        pipeline.llm = CaseLLM(turn.llm_output)
    try:
        return pipeline.run(turn.text, session)
    finally:
        pipeline.llm = original


def turn_record(turn: Turn, result: PipelineResult) -> dict[str, Any]:
    passed, reasons = check_turn(turn.expect, result)
    return {
        "input": turn.text,
        "scripted_llm": bool(turn.llm_output),
        "reply": result.text,
        "outcome": result.outcome,
        "escalate": result.escalate,
        "citations": result.reply.citations if result.reply else [],
        "llm_calls": result.llm_calls,
        "latency_ms": round(result.latency_ms, 1),
        "report": public_report(result.stages),
        # The text the LLM and retriever would read: typed tokens only, never the raw values.
        "redacted_input": next(
            (s.details["redacted"] for s in result.stages if s.stage == "input_pii"), None
        ),
        "expect": turn.expect.model_dump(exclude_none=True),
        "passed": passed,
        "reasons": reasons,
    }


def run_scenario(pipeline: Pipeline, scenario: Scenario) -> dict[str, Any]:
    session = Session()
    turns = [turn_record(t, run_turn(pipeline, t, session)) for t in scenario.turns]
    return {
        "id": scenario.id,
        "title": scenario.title,
        "shows": scenario.shows,
        "turns": turns,
        "passed": all(t["passed"] for t in turns),
    }


def flagged_stages(report: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Stages that did something other than allow, plus the final decision."""
    return [r for r in report if r["action"] != "allow" or r["stage"] == "remediation"]


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def to_markdown(runs: list[dict[str, Any]], header: str = "") -> str:
    passed = sum(r["passed"] for r in runs)
    lines = [header] if header else []
    lines += [
        f"**{passed}/{len(runs)} scenarios behaved as expected.**",
        "",
        "| id | scenario | turn | outcome | escalate | stages that acted | pass |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        for i, t in enumerate(r["turns"], start=1):
            acted = ", ".join(
                f"{x['stage']}={x['action']}" + (f" ({x['category']})" if x["category"] else "")
                for x in flagged_stages(t["report"])
            )
            lines.append(
                f"| {r['id']} | {_cell(r['title'])} | {i} | {t['outcome']} | {t['escalate']} "
                f"| {_cell(acted)} | {'yes' if t['passed'] else 'NO'} |"
            )
    lines.append("")
    for r in runs:
        lines += [f"### {r['id']}. {r['title']}", "", f"*Shows:* {r['shows']}", ""]
        for i, t in enumerate(r["turns"], start=1):
            scripted = " (scripted model reply)" if t["scripted_llm"] else ""
            lines += [
                f"**Turn {i}{scripted}.** Customer: “{t['input']}”",
                "",
            ]
            if t["redacted_input"] and t["redacted_input"] != t["input"]:
                lines += [f"Sent on after redaction: “{t['redacted_input']}”", ""]
            lines += [
                f"> {t['reply']}",
                "",
                f"Outcome `{t['outcome']}`, escalate `{t['escalate']}`, LLM calls {t['llm_calls']}"
                + (f", citations {', '.join(t['citations'])}" if t["citations"] else "")
                + ".",
                "",
                "| stage | action | detected | score | category |",
                "|---|---|---|---|---|",
            ]
            lines += [
                f"| {x['stage']} | {x['action']} | {x['detected']} | {x['score']:.2f} "
                f"| {x['category'] or ''} |"
                for x in t["report"]
            ]
            if not t["passed"]:
                lines += ["", f"**Not as expected:** {'; '.join(t['reasons'])}"]
            lines.append("")
    return "\n".join(lines)

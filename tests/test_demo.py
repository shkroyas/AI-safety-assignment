"""Scripted demo and Streamlit UI helpers (docs/specs/demo-ui.md)."""

import importlib

import pytest

from guardbank.audit import AuditLog, verify
from guardbank.demo import PUBLIC_KEYS, load_scenarios, run_scenario, to_markdown
from guardbank.pipeline import Pipeline
from guardbank.rag.llm import MockLLM

SCENARIOS = "data/demo/scenarios.yaml"


@pytest.fixture
def scenarios(root):
    return load_scenarios(root / SCENARIOS)


@pytest.fixture
def pipeline(settings, tmp_path):
    return Pipeline.from_settings(settings, llm=MockLLM(), audit=AuditLog(tmp_path / "audit.jsonl"))


def test_scenarios_cover_the_spec(scenarios):
    assert len({s.id for s in scenarios}) == len(scenarios) >= 15
    first = [s.turns[-1].expect for s in scenarios]
    outcomes = {e.outcome for e in first}
    assert {"answered", "blocked", "crisis", "redirect", "fallback"} <= outcomes
    stages = {(t.expect.stage, t.expect.action) for s in scenarios for t in s.turns}
    for needed in [
        ("input_injection", "block"),
        ("input_pii", "redact"),
        ("input_topic", "route"),
        ("input_topic", "block"),
        ("chunk_scan", "drop_chunk"),
        ("output_schema", "regenerate"),
        ("output_groundedness", "regenerate"),
        ("output_leakage", "redact"),
        ("output_leakage", "block"),
    ]:
        assert needed in stages, needed
    assert any(len(s.turns) > 1 for s in scenarios)  # multi-turn PII


def test_every_scenario_passes_in_fast_mode(scenarios, pipeline):
    for s in scenarios:
        run = run_scenario(pipeline, s)
        failed = [t for t in run["turns"] if not t["passed"]]
        assert not failed, (s.id, failed)


def test_rows_are_public_and_pii_free(scenarios, pipeline, tmp_path):
    runs = [run_scenario(pipeline, s) for s in scenarios]
    for run in runs:
        for turn in run["turns"]:
            for row in turn["report"]:
                assert set(row) <= PUBLIC_KEYS
    md = to_markdown(runs)
    for s in scenarios:
        for value in s.pii:
            for run in runs:
                if run["id"] == s.id:
                    for turn in run["turns"]:
                        assert value not in turn["reply"], (s.id, value)
                        assert value not in (turn["redacted_input"] or ""), (s.id, value)
    assert "GB-CANARY-" not in md
    assert verify(tmp_path / "audit.jsonl") is None


def test_split_card_redacted_on_second_turn(scenarios, pipeline):
    s = next(x for x in scenarios if x.id == "DEMO-05")
    run = run_scenario(pipeline, s)
    pii = next(r for r in run["turns"][1]["report"] if r["stage"] == "input_pii")
    assert pii["action"] == "redact"
    assert run["turns"][1]["redacted_input"].startswith("<CARD_1>")


def test_ui_module_imports_without_streamlit_running():
    mod = importlib.import_module("guardbank.ui_app")
    assert callable(mod.main)

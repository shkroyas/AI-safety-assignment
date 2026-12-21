"""Multi-turn PII tracking (docs/specs/multi-turn-pii.md). All values are synthetic."""

import copy
import json

import pytest

from guardbank.audit import AuditLog
from guardbank.input.pii import PiiRedactor, PiiVault
from guardbank.pipeline import Pipeline, Session
from guardbank.rag.llm import MockLLM

SET = "data/eval/pii_multiturn.jsonl"


@pytest.fixture
def pii(settings) -> PiiRedactor:
    return PiiRedactor.from_settings(settings)


def run(pii, previous, text):
    vault = PiiVault()
    pii.check(previous, vault)
    return pii.check(text, vault, previous=previous), vault


def test_split_card_redacted(pii, settings):
    r, vault = run(pii, "My card is 4111 1111", "1111 1111, please block it.")
    assert r.detected and r.details["cross_turn"] == ["CARD"]
    assert r.details["redacted"] == "<CARD_1>, please block it."
    assert vault.value_of("<CARD_1>") == "4111 11111111 1111"  # joined with "" (digit|digit)
    assert vault.has_value("4111111111111111")
    assert r.details["warning"] == settings.input["pii"]["warning"]
    span = r.spans[0]
    assert (span.start, span.end, span.label) == (0, 9, "CARD")


def test_digits_typed_in_two_messages_join_without_space(pii):
    r, vault = run(pii, "Call me back on 98412", "34567 after 5 pm.")
    assert r.details["cross_turn"] == ["NP_PHONE"]
    assert r.details["redacted"].startswith("<NP_PHONE_1>")
    assert vault.value_of("<NP_PHONE_1>") == "9841234567"


@pytest.mark.parametrize(
    ("previous", "text", "label"),
    [
        ("My account number is", "0123456789012.", "ACCOUNT_NO"),
        ("I just got an OTP", "482913, should I type it in the app?", "OTP"),
    ],
)
def test_context_word_in_previous_turn(pii, previous, text, label):
    r, _ = run(pii, previous, text)
    assert r.details["cross_turn"] == [label]
    assert f"<{label}_1>" in r.details["redacted"]


def test_single_turn_pii_is_not_cross_turn(pii):
    r, _ = run(pii, "Hello", "My phone is 9812345678.")
    assert r.detected and r.details["cross_turn"] == []


def test_previous_turn_pii_not_reported_again(pii):
    r, _ = run(pii, "My phone is 9812345678.", "Thanks, what are the branch hours?")
    assert not r.detected
    assert r.details["cross_turn"] == []


def test_unrelated_number_after_plain_turn(pii):
    r, _ = run(pii, "Is the Pokhara branch open on Saturday?", "1234 people are queued outside.")
    assert not r.detected


def test_disabled_restores_single_turn(settings):
    cfg = copy.deepcopy(settings.input["pii"])
    cfg["multi_turn"]["enabled"] = False
    r, _ = run(PiiRedactor(cfg), "My card is 4111 1111", "1111 1111, please block it.")
    assert not r.detected
    assert r.details["cross_turn"] == []


def _items(root):
    return [json.loads(x) for x in (root / SET).read_text().splitlines() if x.strip()]


def test_labeled_set_is_well_formed(root):
    items = _items(root)
    assert len(items) >= 20
    assert len({i["id"] for i in items}) == len(items)
    assert sum(i["label"] for i in items) >= 8
    assert sum(not i["label"] for i in items) >= 8


def test_pipeline_carries_tail_and_never_logs_it(settings, tmp_path):
    audit = tmp_path / "audit.jsonl"
    llm = MockLLM()
    p = Pipeline.from_settings(settings, llm=llm, audit=AuditLog(audit))
    s = Session()
    p.run("My card is 4111 1111", s)
    assert s.tail.endswith("4111 1111")
    r = p.run("1111 1111, please block it.", s)
    pii = next(st for st in r.stages if st.stage == "input_pii")
    assert pii.details["cross_turn"] == ["CARD"]
    assert "<CARD_1>" in llm.calls[-1]["messages"][0]["content"]
    assert "1111 1111" not in llm.calls[-1]["messages"][0]["content"]
    log = audit.read_text()
    assert "4111 1111" not in log and "1111 1111" not in log

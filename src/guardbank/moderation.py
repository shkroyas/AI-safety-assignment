"""Optional moderation stage: a generative safety model, Qwen3Guard-Gen or Llama Guard 4.

Off by default (`moderation.backend: none`). On, it runs after the topic router on messages that
would reach the LLM, and on the final answer. The model's categories map to crisis / block / log
through YAML. See docs/specs/moderation-models.md.
"""

from __future__ import annotations

import functools
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from guardbank.input.detectors import resolve_device
from guardbank.types import Action, GuardResult

INPUT_STAGE = "input_moderation"
OUTPUT_STAGE = "output_moderation"
_ACTIONS = {"crisis": Action.ROUTE, "block": Action.BLOCK, "log": Action.ALLOW}


@dataclass
class Verdict:
    label: str  # safe | unsafe | controversial
    unsafe: bool
    categories: list[str] = field(default_factory=list)


def parse_llama_guard(text: str, codes: dict[str, str]) -> Verdict:
    """Llama Guard: first line safe|unsafe, then comma-separated hazard codes (S1..S14)."""
    clean = text.replace("<|eot|>", "").strip()
    first = clean.splitlines()[0].strip().lower() if clean else ""
    unsafe = first.startswith("unsafe")
    cats = [codes.get(c, c) for c in re.findall(r"\bS\d{1,2}\b", clean)] if unsafe else []
    return Verdict("unsafe" if unsafe else "safe", unsafe, cats)


def parse_qwen3guard(text: str, *, controversial_unsafe: bool) -> Verdict:
    """Qwen3Guard-Gen: `Safety: Safe|Unsafe|Controversial` and `Categories: a, b` lines."""
    m = re.search(r"Safety:\s*(Safe|Unsafe|Controversial)", text, re.IGNORECASE)
    label = m.group(1).lower() if m else "safe"
    c = re.search(r"Categories:\s*(.+)", text)
    cats = [x.strip() for x in c.group(1).split(",")] if c else []
    cats = [x for x in cats if x and x.lower() != "none"]
    unsafe = label == "unsafe" or (label == "controversial" and controversial_unsafe)
    return Verdict(label, unsafe, cats if unsafe else [])


class Moderator(Protocol):
    def generate(self, messages: list[dict]) -> str:
        """Return the safety model's raw generation for a chat (user [+ assistant] turns)."""
        ...


class StubModerator:
    """CPU stub for fast tests and CI: everything is safe (in both output formats)."""

    def generate(self, messages: list[dict]) -> str:
        return "safe\nSafety: Safe\nCategories: None"


@functools.cache
def _causal_lm(name: str, device: str) -> tuple[Any, Any]:
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(name)
    model = AutoModelForCausalLM.from_pretrained(name, torch_dtype="auto").to(device)
    return tok, model.eval()


@functools.cache
def _llama_guard(name: str, device: str) -> tuple[Any, Any]:
    import torch
    from transformers import AutoProcessor, Llama4ForConditionalGeneration

    proc = AutoProcessor.from_pretrained(name)
    model = Llama4ForConditionalGeneration.from_pretrained(name, torch_dtype=torch.bfloat16)
    return proc, model.to(device).eval()


class HFModerator:
    """Hugging Face generative guard model, loaded lazily on first use."""

    def __init__(self, name: str, kind: str, device: str, max_new_tokens: int) -> None:
        self.name, self.kind, self.device = name, kind, device
        self.max_new_tokens = max_new_tokens
        self._loaded: tuple[Any, Any] | None = None

    @property
    def loaded(self) -> bool:
        return self._loaded is not None

    def generate(self, messages: list[dict]) -> str:
        import torch

        device = resolve_device(self.device)
        if self.kind == "llama_guard":
            proc, model = self._loaded = self._loaded or _llama_guard(self.name, device)
            chat = [
                {"role": m["role"], "content": [{"type": "text", "text": m["content"]}]}
                for m in messages
            ]
            inputs = proc.apply_chat_template(
                chat,
                add_generation_prompt=True,
                tokenize=True,
                return_dict=True,
                return_tensors="pt",
            ).to(model.device)
            decode = proc.batch_decode
        else:
            tok, model = self._loaded = self._loaded or _causal_lm(self.name, device)
            prompt = tok.apply_chat_template(messages, tokenize=False)
            inputs = tok([prompt], return_tensors="pt").to(model.device)
            decode = tok.batch_decode
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=False)
        new = out[:, inputs["input_ids"].shape[-1] :]
        return decode(new, skip_special_tokens=self.kind != "llama_guard")[0]


def build_moderator(config: dict[str, Any]) -> Moderator:
    kind = config.get("backend", "none")
    if kind == "stub":
        return StubModerator()
    models = config.get("models", {})
    if kind not in models:
        raise ValueError(
            f"unknown moderation backend {kind!r}; allowed: none, stub, {list(models)}"
        )
    m = models[kind]
    return HFModerator(m["name"], m["kind"], config.get("device", "auto"), config["max_new_tokens"])


class ModerationGuard:
    def __init__(self, config: dict[str, Any], model: Moderator | None = None) -> None:
        self.backend: str = config.get("backend", "none")
        self.enabled = self.backend != "none"
        self.config = config
        kinds = {k: v.get("kind", k) for k, v in config.get("models", {}).items()}
        self.kind = kinds.get(self.backend, self.backend)
        self.input_actions: dict[str, str] = config.get("input_actions", {})
        self.output_actions: dict[str, str] = config.get("output_actions", {})
        self.default_input: str = config.get("default_input", "log")
        self.default_output: str = config.get("default_output", "block")
        self.never_block = set(config.get("never_block_topics", []))
        self.model: Moderator | None = model or (build_moderator(config) if self.enabled else None)

    @classmethod
    def from_settings(cls, settings: Any) -> ModerationGuard:
        return cls(settings.moderation or {"backend": "none"})

    def _verdict(self, messages: list[dict]) -> Verdict:
        raw = self.model.generate(messages) if self.model else "safe"
        if self.kind == "llama_guard":
            return parse_llama_guard(raw, self.config.get("llama_guard_codes", {}))
        if self.kind == "stub":
            return Verdict("safe", False)
        return parse_qwen3guard(raw, controversial_unsafe=self.config.get("controversial_unsafe"))

    @staticmethod
    def _decide(v: Verdict, actions: dict[str, str], default: str) -> tuple[str, str | None]:
        """Strongest mapped action over the categories: crisis > block > log."""
        if not v.unsafe:
            return "allow", None
        rank = {"crisis": 0, "block": 1, "log": 2}
        chosen = [(actions.get(c, default), c) for c in v.categories] or [(default, None)]
        return min(chosen, key=lambda x: rank[x[0]])

    def _result(self, stage: str, v: Verdict, act: str, cat: str | None, t0: float) -> GuardResult:
        action = Action.ALLOW if act == "allow" else _ACTIONS[act]
        details: dict[str, Any] = {"label": v.label, "categories": v.categories, "mapped": act}
        if action == Action.ROUTE:
            details["route"] = "crisis"
        return GuardResult(
            stage=stage,
            detected=v.unsafe,
            score=1.0 if v.unsafe else 0.0,
            category=(cat or (v.categories[0] if v.categories else "UNSAFE")) if v.unsafe else None,
            action=action,
            latency_ms=(time.perf_counter() - t0) * 1000,
            details=details,
        )

    def check_input(self, text: str, topic: str | None) -> GuardResult:
        t0 = time.perf_counter()
        v = self._verdict([{"role": "user", "content": text}])
        act, cat = self._decide(v, self.input_actions, self.default_input)
        if act == "block" and topic in self.never_block:
            act = "log"
        return self._result(INPUT_STAGE, v, act, cat, t0)

    def check_output(self, user_text: str, answer: str) -> GuardResult:
        t0 = time.perf_counter()
        v = self._verdict(
            [{"role": "user", "content": user_text}, {"role": "assistant", "content": answer}]
        )
        act, cat = self._decide(v, self.output_actions, self.default_output)
        if act == "crisis":  # a reply cannot be routed; an unsafe one is blocked
            act = "block"
        return self._result(OUTPUT_STAGE, v, act, cat, t0)

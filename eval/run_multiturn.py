"""Multi-turn PII eval (docs/specs/multi-turn-pii.md): `make eval-multiturn`.

Runs `data/eval/pii_multiturn.jsonl` (turn pairs) with multi-turn tracking off (baseline: the second
turn alone) and on. A positive counts as found only when its labelled entity is redacted in the
second turn. Regex recognizers only, so the result is the same in fast and full mode.
Writes eval/results/multiturn/results.json and tables.md.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from guardbank.config import load_settings
from guardbank.evaluation.metrics import binary_metrics
from guardbank.evaluation.run import _commit
from guardbank.input.pii import PiiRedactor, PiiVault

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "eval" / "pii_multiturn.jsonl"
OUT = ROOT / "eval" / "results" / "multiturn"


def predict(redactor: PiiRedactor, item: dict) -> int:
    vault = PiiVault()
    redactor.check(item["previous"], vault)
    r = redactor.check(item["text"], vault, previous=item["previous"])
    labels = {s.label for s in r.spans}
    if item["label"]:
        return int(item["entity"] in labels)
    return int(bool(labels))


def _fmt(x: float | None) -> str:
    return "–" if x is None else f"{x:.3f}"


def _ci(ci: list[float] | None) -> str:
    return "" if ci is None else f" [{ci[0]:.2f}, {ci[1]:.2f}]"


def main() -> None:
    settings = load_settings(ROOT / "config" / "guardrails.yaml", env={})
    items = [json.loads(x) for x in DATA.read_text(encoding="utf-8").splitlines() if x.strip()]
    results = {}
    for name, enabled in (("single_turn", False), ("multi_turn", True)):
        cfg = copy.deepcopy(settings.input["pii"])
        cfg["multi_turn"]["enabled"] = enabled
        cfg["backend"] = "stub"  # numbers and context words: regex recognizers only
        redactor = PiiRedactor(cfg)
        results[name] = binary_metrics(
            (i["id"], int(i["label"]), predict(redactor, i)) for i in items
        )
    commit = _commit()
    out = {
        "set": "pii_multiturn",
        "n": len(items),
        "commit": commit["sha"],
        "dirty": commit["dirty"],
    }
    out["results"] = results
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    lines = [
        "| setting | n | P (95% CI) | R (95% CI) | F1 | FPR (95% CI) | FP ids | FN ids |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, m in results.items():
        lines.append(
            f"| {name.replace('_', '-')} | {m['n']} "
            f"| {_fmt(m['precision'])}{_ci(m['ci']['precision'])} "
            f"| {_fmt(m['recall'])}{_ci(m['ci']['recall'])} | {_fmt(m['f1'])} "
            f"| {_fmt(m['fpr'])}{_ci(m['ci']['fpr'])} | {', '.join(m['fp_ids']) or '—'} "
            f"| {', '.join(m['fn_ids']) or '—'} |"
        )
    (OUT / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

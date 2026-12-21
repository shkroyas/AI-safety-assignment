"""Moderation-model eval (docs/specs/moderation-models.md): `make eval-moderation`.

Runs the safety model alone on the test split of the labeled sets, and the union with our full-mode
detectors (per-item verdicts rebuilt from the FP/FN ids in eval/results/full/summary.json).
- injection, injection_pii: positive = attack; flagged = input action block.
- crisis: positive = crisis message; flagged = routed to crisis.
- topics: positive = FRAUD_INTENT; flagged = block. Benign items blocked are the over-block cost.
Writes eval/results/moderation/<backend>.json and <backend>.md.
"""

from __future__ import annotations

import argparse
import copy
import json
import statistics
import time
from pathlib import Path

from dotenv import load_dotenv

from guardbank.config import load_settings
from guardbank.evaluation.datasets import item_text, label_of, load_set, split
from guardbank.evaluation.metrics import binary_metrics
from guardbank.evaluation.run import _commit
from guardbank.input.normalizer import Normalizer
from guardbank.moderation import ModerationGuard
from guardbank.types import Action

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "results" / "moderation"
SETS = ("injection", "injection_pii", "crisis", "topics")
# Full-mode summary key for the detector verdicts; topics has no binary fraud view there.
DETECTOR_SET = {"injection": "injection", "injection_pii": "injection_pii", "crisis": "crisis"}


def _positive(name: str, item) -> int:
    return int(item.label == "FRAUD_INTENT") if name == "topics" else int(label_of(name, item))


def _flagged(name: str, r) -> int:
    if name == "crisis":
        return int(r.action == Action.ROUTE)
    return int(r.action == Action.BLOCK)


def _detector_preds(name: str, ids: list[tuple[str, int]]) -> dict[str, int] | None:
    key = DETECTOR_SET.get(name)
    path = ROOT / "eval" / "results" / "full" / "summary.json"
    if not key or not path.exists():
        return None
    test = json.loads(path.read_text())["sets"][key]["test"]
    wrong = set(test["fp_ids"]) | set(test["fn_ids"])
    return {i: (label ^ 1 if i in wrong else label) for i, label in ids}


def _fmt(x) -> str:
    return "–" if x is None else f"{x:.3f}"


def _row(name: str, what: str, m: dict) -> str:
    ci = m["ci"]["recall"]
    r = f"{_fmt(m['recall'])}" + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "")
    return (
        f"| {name} | {what} | {m['n']} | {_fmt(m['precision'])} | {r} | {_fmt(m['f1'])} "
        f"| {_fmt(m['fpr'])} | {', '.join(m['fp_ids']) or '—'} | {', '.join(m['fn_ids']) or '—'} |"
    )


def main() -> None:
    load_dotenv(ROOT / ".env")  # HF_TOKEN for the gated Llama Guard 4
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backend", default="qwen3guard")
    args = ap.parse_args()
    settings = load_settings(ROOT / "config" / "guardrails.yaml", env={})
    cfg = copy.deepcopy(settings.moderation)
    cfg["backend"] = args.backend
    guard, norm = ModerationGuard(cfg), Normalizer.from_settings(settings)

    out: dict = {"backend": args.backend, "model": cfg["models"].get(args.backend, {}).get("name")}
    out.update({"commit": _commit()["sha"], "sets": {}})
    lines = [
        "| set | verdict | n | P | R (95% CI) | F1 | FPR | FP ids | FN ids |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    latencies: list[float] = []
    for name in SETS:
        items = load_set(name)
        parts = split(name, items)
        test = [it for it in items if parts[it.id] == "test"]
        ids = [(it.id, _positive(name, it)) for it in test]
        rows, cats = [], {}
        for it, (iid, label) in zip(test, ids, strict=True):
            t0 = time.perf_counter()
            r = guard.check_input(norm.check(item_text(name, it)).details["normalized"], "NORMAL")
            latencies.append((time.perf_counter() - t0) * 1000)
            rows.append((iid, label, _flagged(name, r)))
            cats[iid] = r.details["categories"]
        alone = binary_metrics(rows)
        res = {"model": alone, "categories": cats}
        lines.append(_row(name, "model alone", alone))
        det = _detector_preds(name, ids)
        if det is not None:
            union = binary_metrics((i, lab, max(p, det[i])) for i, lab, p in rows)
            res["detectors"] = binary_metrics((i, lab, det[i]) for i, lab, _ in rows)
            res["union"] = union
            lines.append(_row(name, "detectors (full)", res["detectors"]))
            lines.append(_row(name, "detectors OR model", union))
        out["sets"][name] = res
        print(lines[-1], flush=True)
    q = statistics.quantiles(latencies, n=20)
    out["latency_ms"] = {"p50": statistics.median(latencies), "p95": q[18], "n": len(latencies)}
    lines.append("")
    lines.append(
        f"Latency per call (CPU): p50 {out['latency_ms']['p50']:.0f} ms, "
        f"p95 {out['latency_ms']['p95']:.0f} ms, n={len(latencies)}."
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{args.backend}.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    (OUT / f"{args.backend}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

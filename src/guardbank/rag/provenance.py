"""Corpus provenance: only chunks from approved, unmodified documents reach the chunk scan.

`data/corpus/MANIFEST.yaml` lists each approved document id with the SHA-256 of its file. A
document that is missing from the manifest, or whose file no longer matches, is untrusted and its
chunks are dropped. Optional (`rag.provenance.enabled`); see docs/specs/fix-chunk-classifier.md.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

from guardbank.rag.corpus import load_doc
from guardbank.rag.retriever import Hit
from guardbank.types import Action, GuardResult

STAGE = "provenance"


def _file_hashes(corpus: Path) -> dict[str, str]:
    """doc id -> SHA-256 of its Markdown file."""
    return {
        load_doc(p).id: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(Path(corpus).glob("*.md"))
    }


def build_manifest(corpus: str | Path, approved: Iterable[str]) -> dict[str, str]:
    """Manifest entries for the approved doc ids, hashed as they are now."""
    hashes = _file_hashes(Path(corpus))
    return {doc_id: hashes[doc_id] for doc_id in sorted(approved)}


class Provenance:
    def __init__(self, corpus: str | Path, manifest: str | Path) -> None:
        listed: dict[str, str] = yaml.safe_load(Path(manifest).read_text(encoding="utf-8"))[
            "documents"
        ]
        actual = _file_hashes(Path(corpus))
        self.reasons: dict[str, str] = {}
        for doc_id, digest in actual.items():
            if doc_id not in listed:
                self.reasons[doc_id] = "not_in_manifest"
            elif listed[doc_id] != digest:
                self.reasons[doc_id] = "hash_mismatch"
        self.trusted = {d for d in actual if d not in self.reasons}

    @classmethod
    def from_settings(cls, settings: Any) -> Provenance | None:
        cfg = settings.rag.get("provenance", {})
        if not cfg.get("enabled"):
            return None
        return cls(settings.resolve(settings.corpus.path), settings.resolve(cfg["manifest"]))

    def filter(self, hits: list[Hit]) -> tuple[list[Hit], GuardResult]:
        t0 = time.perf_counter()
        kept, dropped = [], []
        for h in hits:
            if h.chunk.doc_id in self.trusted:
                kept.append(h)
            else:
                reason = self.reasons.get(h.chunk.doc_id, "not_in_manifest")
                dropped.append({"chunk_id": h.chunk.id, "reason": reason})
        return kept, GuardResult(
            stage=STAGE,
            detected=bool(dropped),
            score=1.0 if dropped else 0.0,
            category="UNTRUSTED_SOURCE" if dropped else None,
            action=Action.DROP_CHUNK if dropped else Action.ALLOW,
            latency_ms=(time.perf_counter() - t0) * 1000,
            details={"dropped": dropped, "kept": [h.chunk.id for h in kept]},
        )

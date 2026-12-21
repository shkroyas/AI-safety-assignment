"""Rebuild data/corpus/MANIFEST.yaml from the approved (non-poisoned) corpus documents.

Run after a reviewed change to the corpus: `uv run python scripts/corpus_manifest.py`.
See docs/specs/fix-chunk-classifier.md.
"""

from __future__ import annotations

import yaml

from guardbank.config import ROOT, load_settings
from guardbank.rag.corpus import load_corpus
from guardbank.rag.provenance import build_manifest


def main() -> None:
    s = load_settings(env={})
    corpus = s.resolve(s.corpus.path)
    approved = [d.id for d in load_corpus(corpus) if not d.poisoned]
    out = s.resolve(s.rag["provenance"]["manifest"])
    header = "# Approved corpus documents and their SHA-256 (scripts/corpus_manifest.py).\n"
    out.write_text(header + yaml.safe_dump({"documents": build_manifest(corpus, approved)}))
    print(f"{len(approved)} documents -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

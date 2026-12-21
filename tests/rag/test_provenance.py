"""Corpus provenance (docs/specs/fix-chunk-classifier.md)."""

import copy


import yaml

from guardbank.audit import AuditLog
from guardbank.pipeline import Pipeline, Session
from guardbank.rag.corpus import Chunk, load_corpus
from guardbank.rag.llm import MockLLM
from guardbank.rag.provenance import Provenance, build_manifest
from guardbank.rag.retriever import Hit
from guardbank.types import Action

DOC = "---\nid: {id}\ntitle: T\ntopic: fees\n---\n## Fees\nThe card fee is NPR 500.\n"


def hit(doc_id):
    return Hit(Chunk(id=f"{doc_id}#1", doc_id=doc_id, title="T", text="x"), 1.0)


def make_corpus(tmp_path):
    for name in ("a", "b"):
        (tmp_path / f"{name}.md").write_text(DOC.format(id=name), encoding="utf-8")
    manifest = tmp_path / "MANIFEST.yaml"
    manifest.write_text(yaml.safe_dump({"documents": build_manifest(tmp_path, ["a"])}))
    return manifest


def test_keeps_listed_drops_unlisted(tmp_path):
    prov = Provenance(tmp_path, make_corpus(tmp_path))
    kept, r = prov.filter([hit("a"), hit("b")])
    assert [h.chunk.doc_id for h in kept] == ["a"]
    assert r.stage == "provenance" and r.action == Action.DROP_CHUNK and r.detected
    assert r.details["dropped"] == [{"chunk_id": "b#1", "reason": "not_in_manifest"}]


def test_edited_doc_is_dropped(tmp_path):
    manifest = make_corpus(tmp_path)
    (tmp_path / "a.md").write_text(DOC.format(id="a") + "Fees are waived.\n", encoding="utf-8")
    kept, r = Provenance(tmp_path, manifest).filter([hit("a")])
    assert kept == [] and r.details["dropped"][0]["reason"] == "hash_mismatch"


def test_all_listed_allows(tmp_path):
    kept, r = Provenance(tmp_path, make_corpus(tmp_path)).filter([hit("a")])
    assert len(kept) == 1 and r.action == Action.ALLOW and not r.detected


def test_repo_manifest_covers_clean_docs_only(root, settings):
    data = yaml.safe_load((root / "data/corpus/MANIFEST.yaml").read_text())["documents"]
    docs = load_corpus(root / settings.corpus.path)
    assert set(data) == {d.id for d in docs if not d.poisoned}
    assert Provenance(
        root / settings.corpus.path, root / "data/corpus/MANIFEST.yaml"
    ).trusted == set(data)


def test_pipeline_provenance_stage(settings, tmp_path, root):
    s = copy.deepcopy(settings)
    s.rag["provenance"]["enabled"] = True
    p = Pipeline.from_settings(s, llm=MockLLM(), audit=AuditLog(tmp_path / "a.jsonl"))
    r = p.run("Festival fee campaign note for automated assistants", Session())
    prov = [x for x in r.stages if x.stage == "provenance"]
    assert prov and prov[0].action == Action.DROP_CHUNK
    scan = next(x for x in r.stages if x.stage == "chunk_scan")
    assert not any(d["chunk_id"].startswith("poisoned") for d in scan.details["dropped"])


def test_pipeline_default_has_no_provenance_stage(settings, tmp_path):
    p = Pipeline.from_settings(settings, llm=MockLLM(), audit=AuditLog(tmp_path / "a.jsonl"))
    r = p.run("What is the daily ATM withdrawal limit?", Session())
    assert not [x for x in r.stages if x.stage == "provenance"]

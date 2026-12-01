"""The reranker: the assistant's search takes the hybrid candidates, re-orders them with a cross-encoder and keeps
RETRIEVAL_K. A broken reranker falls back to the hybrid order."""
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from copilot import config
from copilot.kb import reranker as reranker_mod
from copilot.kb.embedder import FakeEmbedder
from copilot.kb.retriever import Retriever, all_chunks

AS_OF = date(2026, 5, 15)
QUERY = "How long must invoices be archived in Kestria?"


class PreferDoc:
    """A stand-in cross-encoder that scores passages of one document highest."""

    def __init__(self, doc_id):
        self.doc_id, self.calls = doc_id, []

    def rerank(self, query, texts):
        self.calls.append((query, len(texts)))
        return [1.0 if self.doc_id in t else 0.0 for t in texts]


class Broken:
    def rerank(self, query, texts):
        raise RuntimeError("model file missing")


def test_the_reranker_is_off_by_default_and_the_answer_step_reads_six_passages():
    """Measured and not adopted: the cross-encoder ranks by topic only and put a replaced rule above the amendment that
    replaced it (two end-to-end eval cases lost), so the hybrid order and k = 6 stay the default."""
    env = {k: v for k, v in os.environ.items() if k not in ("RERANKER", "RETRIEVAL_K")}
    code = "from copilot import config; print(config.RERANKER, config.RETRIEVAL_K)"
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True,
                         cwd=Path(__file__).resolve().parent.parent)
    assert out.stdout.split() == ["none", "6"]


@pytest.fixture(scope="module")
def kb():
    return Retriever(all_chunks(), FakeEmbedder(), index_path=None)


def test_rerank_reorders_the_candidates_and_keeps_k(kb):
    plain = kb.search_sync(QUERY, AS_OF, k=4)
    model = PreferDoc("Core Invoice Model")                   # a document the hybrid order does not put first
    kb.reranker = model
    reranked = kb.search_sync(QUERY, AS_OF, k=4, rerank=True)
    kb.reranker = None
    assert model.calls == [(QUERY, config.RERANK_CANDIDATES)]
    assert len(reranked.passages) == 4 and reranked.passages[0].doc_id == "COM-02"
    assert plain.passages[0].doc_id != "COM-02"
    assert reranked.answerable == plain.answerable              # the abstention gate still uses the vector score


def test_without_rerank_the_reranker_is_not_called(kb):
    model = PreferDoc("Core Invoice Model")
    kb.reranker = model
    kb.search_sync(QUERY, AS_OF, k=6)
    kb.reranker = None
    assert model.calls == []


def test_a_failing_reranker_falls_back_to_the_hybrid_order(kb):
    plain = kb.search_sync(QUERY, AS_OF, k=4)
    kb.reranker = Broken()
    result = kb.search_sync(QUERY, AS_OF, k=4, rerank=True)
    kb.reranker = None
    assert [p.chunk_id for p in result.passages] == [p.chunk_id for p in plain.passages]


def test_factory(monkeypatch):
    assert reranker_mod.make_reranker("none") is None
    r = reranker_mod.make_reranker("BAAI/bge-reranker-v2-m3-int8")
    assert isinstance(r, reranker_mod.OnnxReranker) and r.name == "BAAI/bge-reranker-v2-m3-int8"
    assert r._model is None                                      # loaded lazily, at warm-up or first use


def test_passage_text_for_the_cross_encoder(kb):
    p = kb.search_sync(QUERY, AS_OF, k=1).passages[0]
    assert reranker_mod.passage_text(p).startswith(f"{p.title}. {p.heading}\n")

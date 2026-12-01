"""An optional cross-encoder that re-orders the hybrid candidates for the assistant's questions (RERANKER).

Off by default. On the retrieval benchmark (evals/results/retrieval-rerank.md) bge-reranker-v2-m3 (int8, Apache-2.0)
raised hit@1 from 0.740 to 0.802, but it ranks by topic only: in the end-to-end evals it put a replaced rule above the
amendment that replaced it and lost two cases that pass with the hybrid order. About 0.5 s per search on a CPU.
"""
from .. import config


def passage_text(passage) -> str:
    """What the cross-encoder reads: the document title and section heading give it the country and the version."""
    return f"{passage.title}. {passage.heading}\n{passage.text}"


class OnnxReranker:
    def __init__(self, name: str, cache_dir=None):
        self.name = name
        self._cache_dir = str(cache_dir or config.EMBED_CACHE_DIR)
        self._model = None

    def _load(self):
        if self._model is None:  # lazy: loaded at warm-up, or by the first question
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            self._model = TextCrossEncoder(self.name, cache_dir=self._cache_dir)
        return self._model

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        return [float(score) for score in self._load().rerank(query, texts)]


def make_reranker(name: str | None = None) -> OnnxReranker | None:
    name = config.RERANKER if name is None else name
    return None if name in ("", "none") else OnnxReranker(name)

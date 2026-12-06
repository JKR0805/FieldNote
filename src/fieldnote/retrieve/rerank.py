"""Optional page reranker over a pair scorer (e.g. a cross-encoder)."""

from typing import Protocol

from fieldnote.schema import Candidate
from fieldnote.store import ParsedStore

MAX_CHARS = 2000


class PairScorer(Protocol):
    def score(self, pairs: list[tuple[str, str]]) -> list[float]: ...


class PageReranker:
    def __init__(self, scorer: PairScorer, store: ParsedStore, top_n: int = 20) -> None:
        self.scorer, self.store, self.top_n = scorer, store, top_n

    def rerank(self, query: str, fused: list[Candidate]) -> list[Candidate]:
        head, tail = fused[: self.top_n], fused[self.top_n :]
        texts = [
            "\n".join(c.text for c in self.store.chunks_for_page(h.doc_id, h.page_no))[:MAX_CHARS]
            for h in head
        ]
        scored = [(i, h) for i, (h, t) in enumerate(zip(head, texts, strict=True)) if t.strip()]
        unscored = [h for h, t in zip(head, texts, strict=True) if not t.strip()]
        scores = self.scorer.score([(query, texts[i]) for i, _ in scored]) if scored else []
        ranked = sorted(zip(scores, scored, strict=True), key=lambda x: (-x[0], x[1][0]))
        out = [h.model_copy(update={"source": "rerank", "score": float(s)}) for s, (_, h) in ranked]
        return out + unscored + tail


class CrossEncoderScorer:
    """Default PairScorer. Heavy import is lazy."""

    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2") -> None:
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(model_name)

    def score(self, pairs: list[tuple[str, str]]) -> list[float]:
        return [float(s) for s in self._model.predict(pairs)]

"""Dense text index over chunks, stored in Qdrant."""

from typing import Any, Protocol

import numpy as np
from qdrant_client import QdrantClient

from fieldnote.index import qdrant_store
from fieldnote.schema import BBox, Candidate, Chunk


class TextEncoder(Protocol):
    dim: int

    def encode(self, texts: list[str]) -> np.ndarray[Any, Any]: ...


class SentenceTransformerEncoder:
    """Default encoder: all-MiniLM-L6-v2 (dim 384). Heavy import is lazy."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)
        self.dim = 384

    def encode(self, texts: list[str]) -> np.ndarray[Any, Any]:
        return np.asarray(self._model.encode(texts, normalize_embeddings=True), dtype=np.float32)


class DenseIndex:
    source = "dense"

    def __init__(
        self, client: QdrantClient, encoder: TextEncoder, collection: str = "text_dense"
    ) -> None:
        self.client, self.encoder, self.collection = client, encoder, collection

    def build_items(self, ids: list[str], texts: list[str], payloads: list[dict[str, Any]]) -> None:
        qdrant_store.ensure_dense(self.client, self.collection, self.encoder.dim)
        if not ids:
            return
        vecs = self.encoder.encode(texts)
        qdrant_store.upsert(self.client, self.collection, ids, [v.tolist() for v in vecs], payloads)

    def build(self, chunks: list[Chunk]) -> None:
        self.build_items(
            [c.chunk_id for c in chunks],
            [c.text for c in chunks],
            [{"doc_id": c.doc_id, "page_no": c.pages[0]} for c in chunks],
        )

    def search(self, query: str, k: int) -> list[Candidate]:
        vec = self.encoder.encode([query])[0].tolist()
        hits = qdrant_store.query(self.client, self.collection, vec, k)
        hits.sort(key=lambda h: (-h[1], h[0]["item_id"]))
        return [
            Candidate(
                source=self.source,
                item_id=p["item_id"],
                doc_id=p["doc_id"],
                page_no=int(p["page_no"]),
                score=s,
                bbox=BBox.model_validate(p["bbox"]) if p.get("bbox") else None,
            )
            for p, s in hits
        ]

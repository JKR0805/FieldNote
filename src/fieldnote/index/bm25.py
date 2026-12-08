"""BM25 over chunks. Tokeniser matches EvalForge's: [a-z0-9]+ on lowercased text."""

import pickle
import re
from pathlib import Path
from typing import Literal

from rank_bm25 import BM25Okapi

from fieldnote.schema import Candidate, Chunk

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class BM25Index:
    source = "bm25"
    _cand_source: Literal["bm25", "table"] = "bm25"

    def __init__(self, chunks: list[Chunk], tokens: list[list[str]]) -> None:
        self.chunks = chunks
        self.tokens = tokens
        self._bm25 = BM25Okapi(tokens) if tokens else None

    @classmethod
    def build(cls, chunks: list[Chunk]) -> "BM25Index":
        return cls(chunks, [tokenize(c.text) for c in chunks])

    def save(self, path: str | Path) -> None:
        with open(path, "wb") as f:
            pickle.dump({"chunks": [c.model_dump() for c in self.chunks], "tokens": self.tokens}, f)

    @classmethod
    def load(cls, path: str | Path) -> "BM25Index":
        with open(path, "rb") as f:  # trusted local file written by save()
            data = pickle.load(f)
        return cls([Chunk.model_validate(c) for c in data["chunks"]], data["tokens"])

    def search(self, query: str, k: int) -> list[Candidate]:
        q = tokenize(query)
        if self._bm25 is None or not q:
            return []
        scores = self._bm25.get_scores(q)
        order = sorted(
            range(len(self.chunks)), key=lambda i: (-float(scores[i]), self.chunks[i].chunk_id)
        )
        return [
            Candidate(
                source=self._cand_source,
                item_id=self.chunks[i].chunk_id,
                doc_id=self.chunks[i].doc_id,
                page_no=self.chunks[i].pages[0],
                score=float(scores[i]),
            )
            for i in order[:k]
        ]


class TableIndex(BM25Index):
    """BM25 over table renderings only (``source="table"``); evaluable on its own."""

    source = "table"
    _cand_source: Literal["bm25", "table"] = "table"

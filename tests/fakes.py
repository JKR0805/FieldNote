"""Deterministic fakes shared by tests."""

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from fieldnote.answer.provider import Completion, Part
from fieldnote.schema import Candidate


def _vec(data: bytes, dim: int) -> np.ndarray[Any, Any]:
    raw = hashlib.sha256(data).digest()
    v = np.array([b - 127.5 for b in (raw * ((dim // 32) + 1))[:dim]], dtype=np.float32)
    return v / np.linalg.norm(v)


class HashTextEncoder:
    def __init__(self, dim: int = 16) -> None:
        self.dim = dim

    def encode(self, texts: list[str]) -> np.ndarray[Any, Any]:
        return np.stack([_vec(t.encode(), self.dim) for t in texts])


class StubSearcher:
    def __init__(self, source: str, results: list[Candidate]) -> None:
        self.source = source
        self.results = results

    def search(self, query: str, k: int) -> list[Candidate]:
        return self.results[:k]


class HashVisualEncoder:
    """Deterministic multi-vector encoder (dim 8); a file's vectors derive from its bytes."""

    def __init__(self, dim: int = 8, n_vectors: int = 3) -> None:
        self.dim, self.n = dim, n_vectors

    def encode_images(self, paths: list[str]) -> list[np.ndarray[Any, Any]]:
        out = []
        for p in paths:
            data = Path(p).read_bytes()
            out.append(np.stack([_vec(data + bytes([i]), self.dim) for i in range(self.n)]))
        return out

    def encode_query(self, text: str) -> np.ndarray[Any, Any]:
        return np.stack([_vec(t.encode(), self.dim) for t in text.split()])


class FakeProvider:
    model_id = "fake"

    def __init__(self, script: Callable[[str, list[Part]], str]) -> None:
        self.script = script
        self.calls = 0

    def complete(self, system: str, parts: list[Part], max_tokens: int) -> Completion:
        self.calls += 1
        return Completion(self.script(system, parts), 10, 5)

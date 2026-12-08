"""Run configured searchers, fuse at page level, optionally rerank."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

from fieldnote.retrieve.fusion import rrf, to_pages
from fieldnote.retrieve.rerank import PageReranker
from fieldnote.retrieve.types import Searcher
from fieldnote.schema import Candidate


class SearchConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    use: list[Literal["bm25", "dense", "visual", "caption", "table"]]
    per_source_k: int = 50
    rrf_k: int = 60
    final_k: int = 10
    rerank: bool = False
    weights: dict[str, float] | None = None  # per-source RRF weights; None means equal
    chunking: Literal["layout", "fixed"] = "layout"  # which text chunks bm25/dense/rerank use

    @classmethod
    def from_yaml(cls, path: str | Path) -> "SearchConfig":
        return cls.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


class SearchResult(BaseModel):
    per_source: dict[str, list[Candidate]]
    fused: list[Candidate]


def search(
    query: str,
    cfg: SearchConfig,
    searchers: dict[str, Searcher],
    reranker: PageReranker | None = None,
) -> SearchResult:
    per_source: dict[str, list[Candidate]] = {
        name: searchers[name].search(query, cfg.per_source_k) for name in cfg.use
    }
    if len(per_source) == 1:
        fused = to_pages(next(iter(per_source.values())))[: cfg.final_k]
    else:
        fused = rrf(per_source, cfg.rrf_k, cfg.final_k, cfg.weights)
    if cfg.rerank and reranker is not None:
        fused = reranker.rerank(query, fused)[: cfg.final_k]
    return SearchResult(per_source=per_source, fused=fused)

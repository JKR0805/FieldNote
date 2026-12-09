"""Assemble searchers and dependencies from on-disk indexes (shared by CLI and API)."""

from dataclasses import dataclass, field
from pathlib import Path

from qdrant_client import QdrantClient

from fieldnote import paths
from fieldnote.answer.pipeline import AnswerDeps
from fieldnote.answer.provider import LiteLLMProvider
from fieldnote.answer.sufficiency import SufficiencyConfig
from fieldnote.index import qdrant_store
from fieldnote.index.bm25 import BM25Index
from fieldnote.ingest.fetch import load_manifest
from fieldnote.retrieve.rerank import CrossEncoderScorer, PageReranker
from fieldnote.retrieve.search import SearchConfig
from fieldnote.retrieve.types import Searcher
from fieldnote.schema import ManifestRow
from fieldnote.settings import load_settings
from fieldnote.store import MemoryParsedStore, load_disk_store


@dataclass
class Runtime:
    deps: AnswerDeps
    search_cfg: SearchConfig
    suff_cfg: SufficiencyConfig
    manifest: list[ManifestRow] = field(default_factory=list)
    pages_root: Path = field(default_factory=paths.pages_dir)
    index_counts: dict[str, int] = field(default_factory=dict)


def local_qdrant() -> QdrantClient:
    s = load_settings()
    return qdrant_store.get_client(s.qdrant_url, str(paths.index_dir() / "qdrant"))


def build_runtime(
    search_cfg: SearchConfig, manifest_path: str = "CORPUS_MANIFEST.csv", chunking: str = "layout"
) -> Runtime:
    s = load_settings()
    chunking = search_cfg.chunking if chunking == "layout" else chunking
    suffix = "" if chunking == "layout" else f"_{chunking}"
    store: MemoryParsedStore = load_disk_store(paths.parsed_dir(), chunking)
    client = qdrant_store.get_client(s.qdrant_url, str(paths.index_dir() / "qdrant"))
    searchers: dict[str, Searcher] = {}
    counts: dict[str, int] = {}
    for name in search_cfg.use:
        if name == "bm25":
            idx = BM25Index.load(paths.index_dir() / f"bm25{suffix}.pkl")
            searchers[name] = idx
            counts[name] = len(idx.chunks)
        elif name == "dense":
            from fieldnote.index.dense import DenseIndex, SentenceTransformerEncoder

            coll = f"text_dense{suffix}"
            searchers[name] = DenseIndex(client, SentenceTransformerEncoder(), collection=coll)
            counts[name] = qdrant_store.count(client, coll)
        elif name == "visual":
            import torch

            from fieldnote.index.visual import ColQwenEncoder, VisualIndex

            device = "cuda" if torch.cuda.is_available() else "cpu"
            searchers[name] = VisualIndex(client, ColQwenEncoder(device=device))
            counts[name] = qdrant_store.count(client, "visual")
        elif name == "table":
            from fieldnote.index.bm25 import TableIndex

            tidx = TableIndex.load(paths.index_dir() / "table_bm25.pkl")
            searchers[name] = tidx
            counts[name] = len(tidx.chunks)
        elif name == "caption":
            from fieldnote.index.captions import CaptionIndex
            from fieldnote.index.dense import SentenceTransformerEncoder

            searchers[name] = CaptionIndex(client, SentenceTransformerEncoder())
            counts[name] = qdrant_store.count(client, "caption_dense")
    reranker = PageReranker(CrossEncoderScorer(), store) if search_cfg.rerank else None
    guard = None
    if s.injection_guard:
        from fieldnote.answer.guard import InjectionGuard, load_captions

        guard = InjectionGuard(load_captions(paths.index_dir() / "page_captions.jsonl"))
    deps = AnswerDeps(
        searchers,
        store,
        LiteLLMProvider(s.gen_model, num_ctx=s.gen_num_ctx),
        reranker,
        guard=guard,
        verify_answers=s.verify_answers,
    )
    manifest = load_manifest(manifest_path) if Path(manifest_path).exists() else []
    return Runtime(
        deps=deps,
        search_cfg=search_cfg,
        suff_cfg=SufficiencyConfig(s.sufficiency_mode, s.min_top_score),
        manifest=manifest,
        index_counts=counts,
    )

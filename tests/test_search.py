from pathlib import Path

from fakes import StubSearcher
from fieldnote.retrieve.rerank import PageReranker
from fieldnote.retrieve.search import SearchConfig, search
from fieldnote.schema import Candidate, Chunk
from fieldnote.store import MemoryParsedStore


def c(source: str, item: str, page: int) -> Candidate:
    return Candidate(source=source, item_id=item, doc_id="d", page_no=page, score=2.0)  # type: ignore[arg-type]


def test_single_source_and_per_source_preserved() -> None:
    bm = StubSearcher("bm25", [c("bm25", "a", 1), c("bm25", "b", 1), c("bm25", "c", 2)])
    ds = StubSearcher("dense", [c("dense", "x", 3)])
    cfg = SearchConfig(use=["bm25"])
    res = search("q", cfg, {"bm25": bm, "dense": ds})
    assert [x.page_no for x in res.fused] == [1, 2] and res.fused[0].source == "bm25"
    both = search("q", SearchConfig(use=["bm25", "dense"]), {"bm25": bm, "dense": ds})
    assert len(both.per_source["bm25"]) == 3 and both.per_source["dense"][0].item_id == "x"
    assert both.fused[0].source == "fused"


def test_rerank_orders_by_score_and_keeps_textless_last() -> None:
    chunks = [
        Chunk(chunk_id="d:c0", doc_id="d", pages=[1], block_ids=[], kind="text", text="alpha"),
        Chunk(
            chunk_id="d:c1", doc_id="d", pages=[2], block_ids=[], kind="text", text="beta pressure"
        ),
    ]
    store = MemoryParsedStore(chunks, [])

    class Scorer:
        def score(self, pairs: list[tuple[str, str]]) -> list[float]:
            return [float("pressure" in t) for _, t in pairs]

    bm = StubSearcher("bm25", [c("bm25", "a", 1), c("bm25", "n", 9), c("bm25", "b", 2)])
    cfg = SearchConfig(use=["bm25"], rerank=True)
    res = search("pressure", cfg, {"bm25": bm}, PageReranker(Scorer(), store))
    assert [x.page_no for x in res.fused] == [2, 1, 9]


def test_yaml_configs_load() -> None:
    for f in Path("configs").glob("search_*.yaml"):
        assert SearchConfig.from_yaml(f).use

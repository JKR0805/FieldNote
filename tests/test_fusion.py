import math

from fieldnote.retrieve.fusion import rrf, to_pages
from fieldnote.schema import Candidate


def c(source: str, item: str, page: int, doc: str = "d") -> Candidate:
    return Candidate(source=source, item_id=item, doc_id=doc, page_no=page, score=1.0)  # type: ignore[arg-type]


def test_rrf_ties_and_order() -> None:
    lists = {
        "bm25": [c("bm25", "a", 1), c("bm25", "b", 2), c("bm25", "c", 3)],
        "visual": [c("visual", "b2", 2), c("visual", "a2", 1), c("visual", "d", 4)],
    }
    out = rrf(lists, rrf_k=60)
    assert [x.page_no for x in out] == [1, 2, 3, 4]
    assert math.isclose(out[0].score, 1 / 61 + 1 / 62) and math.isclose(out[1].score, out[0].score)
    assert out[0].source == "fused"
    assert out[0].item_id == "a"  # best rank (1) was the bm25 candidate
    assert out[1].item_id == "b2"  # visual rank 1 beats bm25 rank 2


def test_rrf_weights_shift_the_ranking() -> None:
    lists = {
        "bm25": [c("bm25", "a", 1), c("bm25", "b", 2)],
        "visual": [c("visual", "b2", 2), c("visual", "a2", 1)],
    }
    assert [x.page_no for x in rrf(lists, rrf_k=60, weights={"visual": 3.0})][:2] == [2, 1]
    out = rrf(lists, rrf_k=60, weights={"visual": 3.0})
    assert math.isclose(out[0].score, 1 / 62 + 3 / 61)
    # None and an empty mapping both mean equal weights.
    assert rrf(lists, 60, 20, None) == rrf(lists, 60, 20, {})


def test_chunks_on_one_page_collapse() -> None:
    pages = to_pages([c("bm25", "x", 5), c("bm25", "y", 5), c("bm25", "z", 6)])
    assert [p.item_id for p in pages] == ["x", "z"]

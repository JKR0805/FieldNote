import pytest

from fieldnote.eval.answer_eval import evaluate_answers
from fieldnote.eval.latency import summarise
from fieldnote.schema import BBox, Citation, GoldQuestion, PageRef, QueryResponse, RegionRef


def gq(
    qid: str, modality: str, atype: str, ans: str, pages: list[int], regions: bool = False
) -> GoldQuestion:
    return GoldQuestion(
        qid=qid,
        question="q",
        answer=ans,
        answer_type=atype,
        modality=modality,  # type: ignore[arg-type]
        gold_pages=[PageRef(doc_id="d", page_no=p) for p in pages],
        gold_regions=[
            RegionRef(doc_id="d", page_no=pages[0], bbox=BBox(x0=0, y0=0, x1=100, y1=100))
        ]
        if regions
        else [],
        rationale="",
        author="",
        verified_by="",
        split="dev",
    )


def resp(
    answer: str,
    page: int | None,
    bbox: BBox | None = None,
    num: bool | None = None,
    abstain: bool = False,
) -> QueryResponse:
    cites = (
        [] if page is None else [Citation(evidence_id="E1", doc_id="d", page_no=page, bbox=bbox)]
    )
    return QueryResponse(
        answer="" if abstain else answer,
        abstained=abstain,
        abstain_reason="model_insufficient" if abstain else "",
        citations=[] if abstain else cites,
        retrieved={},
        timings_ms={},
        tokens={},
        model_id="m",
        numeric_supported=num,
    )


def test_hand_computed_metrics() -> None:
    qs = [
        gq("q1", "text", "numeric", "350", [1], regions=True),
        gq("q2", "table", "short", "A1", [2]),
        gq("q3", "text", "numeric", "10", [1]),
        gq("q4", "figure", "short", "valve", [3]),
        gq("q5", "unanswerable", "none", "", []),
        gq("q6", "unanswerable", "none", "", []),
    ]
    rs = {
        "q1": resp("350 kPa", 1, BBox(x0=50, y0=50, x1=150, y1=150), True),
        "q2": resp("B2", 2, num=False),
        "q3": resp("", None, abstain=True),
        "q4": resp("valve", 4),
        "q5": resp("", None, abstain=True),
        "q6": resp("something", 1),
    }
    m = evaluate_answers(qs, rs).overall
    assert m.answer_accuracy == 0.5  # q1, q4 of 4 answerable
    assert m.citation_page_precision == pytest.approx(2 / 3)
    assert m.citation_hit_rate == pytest.approx(2 / 3)
    assert m.region_hit_rate == 1.0
    assert m.abstention_precision == 0.5 and m.abstention_recall == 0.5
    assert m.false_abstention_rate == 0.25
    assert m.numeric_unsupported_rate == 0.5
    assert evaluate_answers(qs, rs).by_modality["unanswerable"].abstention_recall == 0.5


def test_no_abstentions_precision_none_and_missing_response() -> None:
    q = [gq("a", "text", "short", "x", [1])]
    assert evaluate_answers(q, {"a": resp("x", 1)}).overall.abstention_precision is None
    with pytest.raises(ValueError):
        evaluate_answers(q, {})


def test_latency_summary() -> None:
    s = summarise([{"search": float(i)} for i in range(1, 101)])
    assert s["search"]["p50"] == pytest.approx(50.5) and s["search"]["n"] == 100

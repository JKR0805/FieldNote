from fieldnote.answer.sufficiency import SufficiencyConfig, retrieval_sufficient
from fieldnote.schema import Candidate


def cand(score: float) -> Candidate:
    return Candidate(source="fused", item_id="i", doc_id="d", page_no=1, score=score)


def test_threshold_and_empty() -> None:
    cfg = SufficiencyConfig("score", 0.5)
    assert not retrieval_sufficient([cand(0.1)], cfg)
    assert retrieval_sufficient([cand(0.5)], cfg)
    assert not retrieval_sufficient([], cfg)

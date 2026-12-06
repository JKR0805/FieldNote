import pytest

pytest.importorskip("evalforge")

from fakes import StubSearcher  # noqa: E402

from fieldnote.eval.retrieval_eval import evaluate_retrieval  # noqa: E402
from fieldnote.retrieve.search import SearchConfig  # noqa: E402
from fieldnote.schema import Candidate, GoldQuestion, PageRef  # noqa: E402


def gq(qid: str, modality: str, pages: list[tuple[str, int]]) -> GoldQuestion:
    return GoldQuestion(
        qid=qid,
        question=f"question {qid}",
        answer="" if modality == "unanswerable" else "a",
        answer_type="none" if modality == "unanswerable" else "short",
        modality=modality,  # type: ignore[arg-type]
        gold_pages=[PageRef(doc_id=d, page_no=p) for d, p in pages],
        gold_regions=[],
        rationale="",
        author="t",
        verified_by="t",
        split="dev",
    )


def cand(doc: str, page: int, score: float) -> Candidate:
    return Candidate(source="bm25", item_id=f"{doc}:{page}", doc_id=doc, page_no=page, score=score)


class QueryAwareSearcher:
    source = "bm25"

    def __init__(self, by_query: dict[str, list[Candidate]]) -> None:
        self.by_query = by_query

    def search(self, query: str, k: int) -> list[Candidate]:
        return self.by_query[query][:k]


def test_page_level_recall_matches_hand_computation() -> None:
    qs = [
        gq("q1", "text", [("d", 1)]),  # gold ranked 1 -> recall@1 = 1
        gq("q2", "table", [("d", 2)]),  # gold ranked 3 -> recall@1 = 0, @5 = 1
        gq("q3", "figure", [("d", 9)]),  # gold absent -> 0
        gq("q4", "unanswerable", []),  # excluded
    ]
    s = QueryAwareSearcher(
        {
            "question q1": [cand("d", 1, 3), cand("d", 5, 2)],
            "question q2": [cand("d", 7, 3), cand("d", 8, 2), cand("d", 2, 1)],
            "question q3": [cand("d", 1, 3)],
        }
    )
    rec = evaluate_retrieval(qs, SearchConfig(use=["bm25"], final_k=10), {"bm25": s}, "t")
    assert [r.query_id for r in rec.per_query] == ["q1", "q2", "q3"]
    assert rec.aggregate["recall@1"] == pytest.approx(1 / 3)
    assert rec.aggregate["recall@5"] == pytest.approx(2 / 3)
    assert rec.aggregate_by_category["table"]["recall@5"] == 1.0
    assert rec.exclusions == [{"query_id": "q4", "reason": "unanswerable"}]


def test_same_inputs_same_run_id_and_config_changes_it() -> None:
    qs = [gq("q1", "text", [("d", 1)])]
    s = StubSearcher("bm25", [cand("d", 1, 1)])
    a = evaluate_retrieval(qs, SearchConfig(use=["bm25"]), {"bm25": s}, "t")
    b = evaluate_retrieval(qs, SearchConfig(use=["bm25"]), {"bm25": s}, "t")
    c = evaluate_retrieval(qs, SearchConfig(use=["bm25"], final_k=5), {"bm25": s}, "t")
    assert a.run_id == b.run_id
    assert a.run_id != c.run_id

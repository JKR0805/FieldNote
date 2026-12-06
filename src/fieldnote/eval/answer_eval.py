"""Answer, citation and abstention metrics (BUILD_SPEC 5.5)."""

from pydantic import BaseModel

from fieldnote.eval.normalize import answers_match
from fieldnote.schema import BBox, GoldQuestion, QueryResponse


class MetricSet(BaseModel):
    n: int
    answer_accuracy: float | None
    citation_page_precision: float | None
    citation_hit_rate: float | None
    region_hit_rate: float | None
    abstention_precision: float | None
    abstention_recall: float | None
    false_abstention_rate: float | None
    numeric_unsupported_rate: float | None


class AnswerMetrics(BaseModel):
    overall: MetricSet
    by_modality: dict[str, MetricSet]


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def _intersects(a: BBox, b: BBox) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def _metric_set(qs: list[GoldQuestion], responses: dict[str, QueryResponse]) -> MetricSet:
    answerable = [q for q in qs if q.modality != "unanswerable"]
    unanswerable = [q for q in qs if q.modality == "unanswerable"]
    abst_total = sum(responses[q.qid].abstained for q in qs)
    abst_unans = sum(responses[q.qid].abstained for q in unanswerable)
    abst_ans = sum(responses[q.qid].abstained for q in answerable)

    det = [q for q in answerable if q.answer_type in ("numeric", "short")]
    correct = sum(
        1
        for q in det
        if not responses[q.qid].abstained
        and answers_match(responses[q.qid].answer, q.answer, q.answer_type)
    )

    answered = [q for q in answerable if not responses[q.qid].abstained]
    cited = gold_cited = hits = 0
    region_total = region_hit = 0
    for q in answered:
        gold = {(p.doc_id, p.page_no) for p in q.gold_pages}
        cits = responses[q.qid].citations
        cited += len(cits)
        good = [c for c in cits if (c.doc_id, c.page_no) in gold]
        gold_cited += len(good)
        hits += bool(good)
        for c in good:
            regions = [
                r.bbox for r in q.gold_regions if (r.doc_id, r.page_no) == (c.doc_id, c.page_no)
            ]
            if c.bbox is not None and regions:
                region_total += 1
                region_hit += any(_intersects(c.bbox, r) for r in regions)

    num = [
        responses[q.qid].numeric_supported
        for q in qs
        if not responses[q.qid].abstained and responses[q.qid].numeric_supported is not None
    ]
    return MetricSet(
        n=len(qs),
        answer_accuracy=_ratio(correct, len(det)),
        citation_page_precision=_ratio(gold_cited, cited),
        citation_hit_rate=_ratio(hits, len(answered)),
        region_hit_rate=_ratio(region_hit, region_total),
        abstention_precision=_ratio(abst_unans, abst_total),
        abstention_recall=_ratio(abst_unans, len(unanswerable)),
        false_abstention_rate=_ratio(abst_ans, len(answerable)),
        numeric_unsupported_rate=_ratio(sum(1 for v in num if v is False), len(num)),
    )


def evaluate_answers(
    questions: list[GoldQuestion], responses: dict[str, QueryResponse]
) -> AnswerMetrics:
    missing = [q.qid for q in questions if q.qid not in responses]
    if missing:
        raise ValueError(f"no response for questions: {missing}")
    modalities = sorted({q.modality for q in questions})
    return AnswerMetrics(
        overall=_metric_set(questions, responses),
        by_modality={
            m: _metric_set([q for q in questions if q.modality == m], responses) for m in modalities
        },
    )

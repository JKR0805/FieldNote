"""End-to-end answering with abstention."""

import time
from dataclasses import dataclass
from typing import Literal

from fieldnote.answer.evidence import build_evidence
from fieldnote.answer.generate import generate
from fieldnote.answer.guard import InjectionGuard
from fieldnote.answer.provider import LLMProvider
from fieldnote.answer.sufficiency import SufficiencyConfig, retrieval_sufficient
from fieldnote.answer.validate import numeric_supported, validate_citations
from fieldnote.answer.verify import verify
from fieldnote.retrieve.rerank import PageReranker
from fieldnote.retrieve.search import SearchConfig, SearchResult, search
from fieldnote.retrieve.types import Searcher
from fieldnote.schema import Candidate, Citation, QueryResponse
from fieldnote.store import ParsedStore

AbstainReason = Literal[
    "low_retrieval_score",
    "model_insufficient",
    "no_valid_citation",
    "generation_error",
    "verifier_rejected",
]


@dataclass
class AnswerDeps:
    searchers: dict[str, Searcher]
    store: ParsedStore
    provider: LLMProvider
    reranker: PageReranker | None = None
    max_tokens: int = 800
    guard: InjectionGuard | None = None  # opt-in: FIELDNOTE_INJECTION_GUARD=1
    verify_answers: bool = False  # opt-in: FIELDNOTE_VERIFY_ANSWERS=1


def answer(
    question: str,
    search_cfg: SearchConfig,
    suff_cfg: SufficiencyConfig,
    mode: Literal["text", "multimodal"],
    deps: AnswerDeps,
    searched: tuple[SearchResult, float] | None = None,
) -> QueryResponse:
    """Answer one question. `searched` is a precomputed (search result, search ms), used when
    retrieval and generation must not hold the GPU at the same time."""
    timings: dict[str, float] = {}
    tokens: dict[str, int] = {"input": 0, "output": 0}

    if searched is None:
        t0 = time.perf_counter()
        res = search(question, search_cfg, deps.searchers, deps.reranker)
        timings["search"] = (time.perf_counter() - t0) * 1000
    else:
        res, timings["search"] = searched
    retrieved: dict[str, list[Candidate]] = {**res.per_source, "fused": res.fused}
    guard_log: list[str] = []
    verdict: dict[str, bool | None] | None = None

    def finish(
        reason: AbstainReason | None,
        text: str = "",
        citations: list[Citation] | None = None,
        num: bool | None = None,
    ) -> QueryResponse:
        abstained = reason is not None
        return QueryResponse(
            answer="" if abstained else text,
            abstained=abstained,
            abstain_reason=reason or "",
            citations=[] if abstained else (citations or []),
            retrieved=retrieved,
            timings_ms=timings,
            tokens=tokens,
            model_id=deps.provider.model_id,
            numeric_supported=None if abstained else num,
            guard_log=guard_log,
            verifier=verdict,
        )

    if suff_cfg.mode in ("score", "both") and not retrieval_sufficient(res.fused, suff_cfg):
        return finish("low_retrieval_score")

    evidence = build_evidence(res.fused, deps.store, mode)
    if deps.guard is not None:
        evidence, guard_log = deps.guard.filter(evidence, deps.store)
    t1 = time.perf_counter()
    gen = generate(question, evidence, deps.provider, deps.max_tokens)
    timings["generate"] = (time.perf_counter() - t1) * 1000
    tokens["input"], tokens["output"] = gen.input_tokens, gen.output_tokens
    if gen.error:
        return finish("generation_error")
    if gen.insufficient and suff_cfg.mode in ("model", "both"):
        return finish("model_insufficient")
    citations, _dropped = validate_citations(gen, evidence)
    if not citations:
        return finish("no_valid_citation")
    cited = [e for e in evidence if e.evidence_id in {c.evidence_id for c in citations}]
    if deps.verify_answers:
        t2 = time.perf_counter()
        v = verify(question, gen.answer, cited, deps.provider)
        timings["verify"] = (time.perf_counter() - t2) * 1000
        tokens["input"] += v.input_tokens
        tokens["output"] += v.output_tokens
        verdict = {
            "relies_on_instruction": v.relies_on_instruction,
            "supported": v.supported,
            "error": v.error,
        }
        if not v.ok:
            return finish("verifier_rejected")
    return finish(None, gen.answer, citations, numeric_supported(gen.answer, cited))

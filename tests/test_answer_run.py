import json
from pathlib import Path

import pytest

from fieldnote.eval.answer_run import GitState, run_answers, run_name
from fieldnote.schema import Candidate, Citation, GoldQuestion, PageRef, QueryResponse


def gq(qid: str, modality: str, atype: str, ans: str) -> GoldQuestion:
    return GoldQuestion(
        qid=qid,
        question=f"question {qid}",
        answer=ans,
        answer_type=atype,  # type: ignore[arg-type]
        modality=modality,  # type: ignore[arg-type]
        gold_pages=[] if modality == "unanswerable" else [PageRef(doc_id="d", page_no=1)],
        gold_regions=[],
        rationale="",
        author="",
        verified_by="x",
        split="dev",
    )


def resp(answer: str, abstain: bool = False) -> QueryResponse:
    cand = Candidate(source="fused", item_id="d#1", doc_id="d", page_no=1, score=1.0)
    other = Candidate(source="bm25", item_id="d:c1", doc_id="d", page_no=1, score=3.0)
    return QueryResponse(
        answer="" if abstain else answer,
        abstained=abstain,
        abstain_reason="model_insufficient" if abstain else "",
        citations=[] if abstain else [Citation(evidence_id="E1", doc_id="d", page_no=1)],
        retrieved={"fused": [cand], "bm25": [other]},
        timings_ms={"search": 1.0},
        tokens={"input": 10, "output": 2},
        model_id="m",
    )


QS = [
    gq("a", "text", "numeric", "42"),
    gq("b", "figure", "free", "a long answer"),
    gq("c", "unanswerable", "none", ""),
]
REPLIES = {"question a": resp("42"), "question b": resp("x"), "question c": resp("", True)}


def _run(tmp_path: Path, fn: object) -> Path:
    return run_answers(
        QS,
        fn,  # type: ignore[arg-type]
        out_dir=tmp_path,
        config_name="cfg",
        mode="text",
        split="dev",
        code=GitState("abc", False),
        meta={"generator": {"model_id": "m", "num_ctx": 8192}},
        gold_sha256="g",
    )


def test_record_has_provenance_responses_and_metrics(tmp_path: Path) -> None:
    out = _run(tmp_path, lambda q: REPLIES[q])
    rec = json.loads(out.read_text("utf-8"))
    assert rec["code"] == {"commit": "abc", "dirty": False}
    assert rec["generator"]["num_ctx"] == 8192 and rec["gold_sha256"] == "g"
    assert rec["answer_prompt"]["version"] == "answer-v1"
    by = {r["qid"]: r for r in rec["per_question"]}
    assert by["a"]["correct"] is True  # numeric answer matched
    assert by["b"]["correct"] is None  # free text is judged by hand
    assert by["c"]["correct"] is True  # abstained on an unanswerable question
    assert set(by["a"]["response"]["retrieved"]) == {"fused"}  # per-source lists dropped
    assert rec["metrics"]["overall"]["abstention_recall"] == 1.0
    assert not (tmp_path / f"{run_name('cfg', 'text', 'dev')}.partial.jsonl").exists()


def test_resume_skips_questions_already_answered(tmp_path: Path) -> None:
    calls: list[str] = []

    def crashing(q: str) -> QueryResponse:
        calls.append(q)
        if q == "question b":
            raise RuntimeError("GPU fell over")
        return REPLIES[q]

    with pytest.raises(RuntimeError):
        _run(tmp_path, crashing)
    partial = tmp_path / f"{run_name('cfg', 'text', 'dev')}.partial.jsonl"
    assert len(partial.read_text("utf-8").splitlines()) == 1  # question a was saved

    calls.clear()
    out = _run(tmp_path, lambda q: calls.append(q) or REPLIES[q])
    assert calls == ["question b", "question c"]
    assert len(json.loads(out.read_text("utf-8"))["per_question"]) == 3


def test_pending_lists_only_unanswered(tmp_path: Path) -> None:
    from fieldnote.eval.answer_run import pending

    name = run_name("cfg", "text", "dev")
    assert [q.qid for q in pending(QS, tmp_path, name)] == ["a", "b", "c"]
    (tmp_path / f"{name}.partial.jsonl").write_text('{"qid": "b", "response": {}}\n', "utf-8")
    assert [q.qid for q in pending(QS, tmp_path, name)] == ["a", "c"]

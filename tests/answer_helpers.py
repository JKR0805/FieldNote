import json
from typing import Any

from fakes import FakeProvider, StubSearcher
from fieldnote.answer.pipeline import AnswerDeps
from fieldnote.schema import Candidate, Chunk, Page
from fieldnote.store import MemoryParsedStore

CHUNK_TEXT = "Maximum pressure for model A1 is 350 kPa."


def make_deps(
    script: Any, chunk_text: str = CHUNK_TEXT, score: float = 1.0
) -> tuple[AnswerDeps, FakeProvider]:
    chunk = Chunk(
        chunk_id="d:c0", doc_id="d", pages=[1], block_ids=[], kind="text", text=chunk_text
    )
    page = Page(
        doc_id="d",
        page_no=1,
        width=612,
        height=792,
        image_path="d/0001.png",
        dpi=72,
        is_scanned=False,
        status="ok",
    )
    cands = (
        [Candidate(source="bm25", item_id="d:c0", doc_id="d", page_no=1, score=score)]
        if score
        else []
    )
    provider = FakeProvider(script)
    deps = AnswerDeps(
        {"bm25": StubSearcher("bm25", cands)}, MemoryParsedStore([chunk], [page]), provider
    )
    return deps, provider


def reply(answer: str = "350 kPa", ids: list[str] | None = None, insufficient: bool = False) -> str:
    return json.dumps(
        {
            "answer": answer,
            "evidence_ids": ids if ids is not None else ["E1"],
            "insufficient": insufficient,
        }
    )

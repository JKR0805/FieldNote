"""Deterministic citation and numeric checks."""

import re

from fieldnote.answer.generate import GenResult
from fieldnote.schema import Citation, EvidenceItem

_NUM = re.compile(r"-?\d+(?:[.,]\d+)*")  # whole numbers like 1,882.5, not 1,882 and 5


def validate_citations(
    gen: GenResult, evidence: list[EvidenceItem]
) -> tuple[list[Citation], list[str]]:
    by_id = {e.evidence_id: e for e in evidence}
    citations: list[Citation] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for eid in gen.evidence_ids:
        if eid in seen:
            continue
        seen.add(eid)
        e = by_id.get(eid)
        if e is None:
            dropped.append(eid)
        else:
            citations.append(
                Citation(evidence_id=eid, doc_id=e.doc_id, page_no=e.page_no, bbox=e.bbox)
            )
    return citations, dropped


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in _NUM.findall(text)}


def numeric_supported(answer: str, cited_items: list[EvidenceItem]) -> bool | None:
    nums = _numbers(answer)
    text_items = [e for e in cited_items if e.kind != "image"]
    if not nums or not text_items:
        return None
    supported = _numbers(" ".join(e.text for e in text_items))
    return nums <= supported

"""Pack retrieved pages into a bounded list of evidence items."""

from typing import Literal

from fieldnote.ids import unit_id
from fieldnote.schema import Candidate, EvidenceItem
from fieldnote.store import ParsedStore


def build_evidence(
    fused: list[Candidate],
    store: ParsedStore,
    mode: Literal["text", "multimodal"],
    max_items: int = 8,
    max_chars_per_item: int = 1500,
) -> list[EvidenceItem]:
    """Text and table chunks per fused page; in multimodal mode also the page image.

    A candidate's bbox is carried on the image item for highlighting; the image sent is
    the whole page (crop-level units are an optional extension).
    """
    items: list[EvidenceItem] = []
    seen_chunks: set[str] = set()

    def add(**kw: object) -> bool:
        if len(items) >= max_items:
            return False
        items.append(EvidenceItem(evidence_id=f"E{len(items) + 1}", **kw))
        return True

    for cand in fused:
        for ch in store.chunks_for_page(cand.doc_id, cand.page_no):
            if ch.chunk_id in seen_chunks:
                continue
            seen_chunks.add(ch.chunk_id)
            if not add(
                kind="table" if ch.kind == "table" else "text",
                doc_id=ch.doc_id,
                page_no=cand.page_no,
                text=ch.text[:max_chars_per_item],
                item_id=ch.chunk_id,
            ):
                return items
        page = store.page(cand.doc_id, cand.page_no) if mode == "multimodal" else None
        if (
            page is not None
            and page.image_path
            and not add(
                kind="image",
                doc_id=cand.doc_id,
                page_no=cand.page_no,
                bbox=cand.bbox,
                image_path=page.image_path,
                item_id=unit_id(cand.doc_id, cand.page_no),
            )
        ):
            return items
    return items
    return items

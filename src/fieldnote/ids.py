"""Deterministic identifiers. All retrieval evaluation is at page level via page_key."""


def block_id(doc_id: str, page_no: int, ordinal: int) -> str:
    return f"{doc_id}:{page_no}:{ordinal}"


def chunk_id(doc_id: str, n: int) -> str:
    return f"{doc_id}:c{n}"


def unit_id(doc_id: str, page_no: int, crop: int | None = None) -> str:
    base = f"{doc_id}:p{page_no}"
    return base if crop is None else f"{base}:r{crop}"


def caption_id(doc_id: str, page_no: int, n: int) -> str:
    return f"{doc_id}:p{page_no}:cap{n}"


def page_key(doc_id: str, page_no: int) -> str:
    return f"{doc_id}#{page_no}"


def parse_page_key(key: str) -> tuple[str, int]:
    doc_id, _, page = key.rpartition("#")
    if not doc_id or not page.isdigit():
        raise ValueError(f"invalid page key: {key!r}")
    return doc_id, int(page)

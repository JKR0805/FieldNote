"""Read access to parsed output (pages and chunks) for reranking and evidence building."""

from pathlib import Path
from typing import Protocol

from fieldnote.schema import Chunk, Page


class ParsedStore(Protocol):
    def chunks_for_page(self, doc_id: str, page_no: int) -> list[Chunk]: ...

    def page(self, doc_id: str, page_no: int) -> Page | None: ...

    def all_pages(self) -> list[Page]: ...


class MemoryParsedStore:
    def __init__(self, chunks: list[Chunk], pages: list[Page]) -> None:
        self._chunks = chunks
        self._pages = {(p.doc_id, p.page_no): p for p in pages}

    def chunks_for_page(self, doc_id: str, page_no: int) -> list[Chunk]:
        return sorted(
            (c for c in self._chunks if c.doc_id == doc_id and page_no in c.pages),
            key=lambda c: c.chunk_id,
        )

    def page(self, doc_id: str, page_no: int) -> Page | None:
        return self._pages.get((doc_id, page_no))

    def all_chunks(self) -> list[Chunk]:
        return list(self._chunks)

    def all_pages(self) -> list[Page]:
        return list(self._pages.values())


def load_disk_store(parsed_root: str | Path, chunking: str = "layout") -> MemoryParsedStore:
    chunks: list[Chunk] = []
    pages: list[Page] = []
    for d in sorted(Path(parsed_root).iterdir()) if Path(parsed_root).exists() else []:
        cf, pf = d / f"chunks_{chunking}.jsonl", d / "pages.jsonl"
        if cf.exists():
            chunks += [
                Chunk.model_validate_json(x)
                for x in cf.read_text("utf-8").splitlines()
                if x.strip()
            ]
        if pf.exists():
            pages += [
                Page.model_validate_json(x) for x in pf.read_text("utf-8").splitlines() if x.strip()
            ]
    return MemoryParsedStore(chunks, pages)

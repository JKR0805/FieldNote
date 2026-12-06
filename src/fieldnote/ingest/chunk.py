"""Layout-aware and fixed-size chunking."""

from collections import defaultdict
from typing import Literal

from fieldnote.ids import chunk_id
from fieldnote.schema import Block, Chunk, Table

_TEXT_TYPES = ("paragraph", "list", "caption")


def _by_doc(blocks: list[Block]) -> dict[str, list[Block]]:
    docs: dict[str, list[Block]] = defaultdict(list)
    for b in sorted(blocks, key=lambda b: (b.doc_id, b.page_no, b.ordinal)):
        docs[b.doc_id].append(b)
    return docs


class _Builder:
    """Accumulates one document's text chunks."""

    def __init__(self, doc_id: str) -> None:
        self.doc_id = doc_id
        self.n = 0
        self.out: list[Chunk] = []
        self.start([])

    def start(self, section: list[str]) -> None:
        self.lines = [" > ".join(section)] if section else []
        self.body = 0
        self.ids: list[str] = []
        self.pages: list[int] = []

    def add(self, b: Block, *, body: bool = True) -> None:
        if body:
            self.lines.append(b.text)
            self.body += 1
        self.ids.append(b.block_id)
        self.pages.append(b.page_no)

    def length(self) -> int:
        return len("\n".join(self.lines))

    def _emit(
        self, pages: list[int], ids: list[str], kind: Literal["text", "table"], text: str
    ) -> None:
        self.out.append(
            Chunk(
                chunk_id=chunk_id(self.doc_id, self.n),
                doc_id=self.doc_id,
                pages=sorted(set(pages)),
                block_ids=list(ids),
                kind=kind,
                text=text,
            )
        )
        self.n += 1

    def flush(self) -> None:
        if self.body:
            self._emit(self.pages, self.ids, "text", "\n".join(self.lines))

    def table(self, b: Block, rendering: str) -> None:
        section = " > ".join(b.section_path)
        text = f"{section}\n{rendering}" if section else rendering
        self._emit([b.page_no], [b.block_id], "table", text)


def chunk_layout(blocks: list[Block], tables: list[Table], max_chars: int = 1200) -> list[Chunk]:
    by_block = {t.block_id: t for t in tables}
    out: list[Chunk] = []
    for doc_id, doc_blocks in _by_doc(blocks).items():
        cb = _Builder(doc_id)
        for b in doc_blocks:
            if b.type == "figure":
                continue
            if b.type == "heading":
                cb.flush()
                cb.start(b.section_path)
                cb.add(b, body=False)
            elif b.type == "table":
                cb.flush()
                t = by_block.get(b.block_id)
                cb.table(b, t.text_rendering if t else b.text)
                cb.start(b.section_path)
            elif b.type in _TEXT_TYPES:
                if cb.body and cb.length() + 1 + len(b.text) > max_chars:
                    cb.flush()
                    cb.start(b.section_path)
                cb.add(b)
        cb.flush()
        out.extend(cb.out)
    return out


def chunk_fixed(blocks: list[Block], size: int = 800, overlap: int = 150) -> list[Chunk]:
    if not 0 <= overlap < size:
        raise ValueError("require 0 <= overlap < size")
    out: list[Chunk] = []
    for doc_id, doc_blocks in _by_doc(blocks).items():
        text = ""
        spans: list[tuple[int, int, Block]] = []
        for b in doc_blocks:
            if b.type == "figure" or not b.text:
                continue
            if text:
                text += "\n"
            spans.append((len(text), len(text) + len(b.text), b))
            text += b.text
        step = size - overlap
        n, start = 0, 0
        while start < len(text):
            end = min(start + size, len(text))
            members = [b for s, e, b in spans if s < end and e > start]
            out.append(
                Chunk(
                    chunk_id=chunk_id(doc_id, n),
                    doc_id=doc_id,
                    pages=sorted({b.page_no for b in members}),
                    block_ids=[b.block_id for b in members],
                    kind="text",
                    text=text[start:end],
                )
            )
            n += 1
            if end == len(text):
                break
            start += step
    return out

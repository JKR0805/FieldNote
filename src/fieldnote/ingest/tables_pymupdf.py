"""Table extraction with PyMuPDF ``page.find_tables()`` for the table-only index.

Deviation from the plan (which assumed Docling tables): the PyMuPDF text parser emits no table
blocks, and Docling over 4,739 pages was not run. Tables are written to a separate file,
``tables_pymupdf.jsonl``, so the text chunks (and the BM25/dense indexes built from them, which
were already evaluated on the sealed holdout) are not changed.

Table ``block_id`` = ``{doc_id}:{page_no}:t{n}`` (n counts tables on the page from 0).
"""

from pathlib import Path

import pymupdf

from fieldnote.ingest.tables import table_from_grid
from fieldnote.schema import Chunk, Table

MIN_ROWS = 2
MIN_COLS = 2


def _clean(cell: str | None) -> str:
    return " ".join((cell or "").split())


def extract_tables(pdf_path: str | Path, doc_id: str) -> list[Table]:
    out: list[Table] = []
    with pymupdf.open(str(pdf_path)) as doc:
        for i, page in enumerate(doc):
            found = page.find_tables()
            n = 0
            for t in found.tables:
                grid = [[_clean(c) for c in row] for row in t.extract()]
                grid = [row for row in grid if any(row)]
                if len(grid) < MIN_ROWS or max((len(r) for r in grid), default=0) < MIN_COLS:
                    continue
                width = max(len(r) for r in grid)
                grid = [r + [""] * (width - len(r)) for r in grid]
                keep = [j for j in range(width) if any(r[j] for r in grid)]
                grid = [[r[j] for j in keep] for r in grid]
                if len(keep) < MIN_COLS:
                    continue
                out.append(table_from_grid(f"{doc_id}:{i + 1}:t{n}", grid))
                n += 1
    return out


def table_page(table: Table) -> tuple[str, int]:
    doc_id, page_no, _ = table.block_id.rsplit(":", 2)
    return doc_id, int(page_no)


def table_chunks(
    tables: list[Table], titles: dict[tuple[str, int], str] | None = None
) -> list[Chunk]:
    """One retrieval unit per table. ``titles`` optionally maps a page to a caption line
    (e.g. "Table 3 - ...") that is prepended, since table grids rarely contain their title."""
    chunks = []
    for t in tables:
        doc_id, page_no = table_page(t)
        title = (titles or {}).get((doc_id, page_no), "")
        text = f"{title}\n{t.text_rendering}" if title else t.text_rendering
        chunks.append(
            Chunk(
                chunk_id=f"{doc_id}:p{page_no}:{t.block_id.rsplit(':', 1)[1]}",
                doc_id=doc_id,
                pages=[page_no],
                block_ids=[t.block_id],
                kind="table",
                text=text,
            )
        )
    return chunks

"""Docling parser. Everything Docling-specific lives here; heavy imports are lazy."""

from pathlib import Path
from typing import Any

from fieldnote.ids import block_id
from fieldnote.ingest.tables import table_from_grid
from fieldnote.schema import BBox, Block, Table

_LABEL_MAP = {
    "title": "heading",
    "section_header": "heading",
    "list_item": "list",
    "table": "table",
    "picture": "figure",
    "chart": "figure",
    "caption": "caption",
}


def map_label(label: str) -> str:
    """Map a Docling item label to one of the six block types; unknown -> paragraph."""
    return _LABEL_MAP.get(label.lower(), "paragraph")


def to_top_left(
    l: float,
    t: float,
    r: float,
    b: float,
    page_height: float,
    bottom_left_origin: bool,
) -> BBox | None:
    """Convert a Docling box to top-left origin (y_top = page_height - y); None if degenerate."""
    if bottom_left_origin:
        t, b = page_height - t, page_height - b
    x0, x1 = sorted((l, r))
    y0, y1 = sorted((t, b))
    if x0 < x1 and y0 < y1:
        return BBox(x0=x0, y0=y0, x1=x1, y1=y1)
    return None


def update_section_stack(stack: list[tuple[int, str]], level: int, text: str) -> None:
    """Pop headings at the same or a deeper level, then push this one."""
    while stack and stack[-1][0] >= level:
        stack.pop()
    stack.append((level, text))


def parse(pdf_path: str | Path, doc_id: str) -> tuple[list[Block], list[Table]]:
    from docling.document_converter import DocumentConverter  # heavy, lazy

    doc: Any = DocumentConverter().convert(str(pdf_path)).document
    blocks: list[Block] = []
    tables: list[Table] = []
    stack: list[tuple[int, str]] = []
    ordinals: dict[int, int] = {}
    for item, _ in doc.iterate_items():
        prov = getattr(item, "prov", None)
        if not prov:
            continue
        page_no = int(prov[0].page_no)
        height = float(doc.pages[page_no].size.height)
        bb = prov[0].bbox
        origin = str(getattr(bb, "coord_origin", "")).upper()
        box = to_top_left(bb.l, bb.t, bb.r, bb.b, height, "BOTTOMLEFT" in origin)
        if box is None:
            continue
        label = str(getattr(item.label, "value", item.label))
        btype = map_label(label)
        text = str(getattr(item, "text", "") or "")
        if btype == "heading":
            update_section_stack(stack, int(getattr(item, "level", 1) or 0), text)
        ordinal = ordinals.get(page_no, 0)
        ordinals[page_no] = ordinal + 1
        bid = block_id(doc_id, page_no, ordinal)
        if btype == "table":
            grid = [[str(c.text) for c in row] for row in item.data.grid]
            has_header = bool(grid) and any(
                getattr(c, "column_header", False) for c in item.data.grid[0]
            )
            table = table_from_grid(bid, grid, header_rows=1 if has_header else 0)
            tables.append(table)
            text = table.text_rendering
        blocks.append(
            Block(
                block_id=bid,
                doc_id=doc_id,
                page_no=page_no,
                ordinal=ordinal,
                type=btype,
                bbox=box,
                text=text,
                section_path=[t for _, t in stack],
                parser="docling",
            )
        )
    return blocks, tables

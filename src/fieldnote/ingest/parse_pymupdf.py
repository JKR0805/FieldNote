"""Fast text-layer parser. Emits no table blocks."""

import re
import statistics
from pathlib import Path
from typing import Any

import pymupdf

from fieldnote.ids import block_id
from fieldnote.schema import BBox, Block

_CAPTION = re.compile(r"^(Figure|Fig\.|Table)\s*\d+")
HEADING_RATIO = 1.2
HEADING_MAX_CHARS = 120


def _bbox(raw: Any, matrix: Any) -> BBox | None:
    """Map a block box into the rendered (rotated) frame, then validate."""
    r = pymupdf.Rect(raw) * matrix
    r.normalize()
    x0, y0, x1, y1 = float(r.x0), float(r.y0), float(r.x1), float(r.y1)
    if x0 < x1 and y0 < y1:
        return BBox(x0=x0, y0=y0, x1=x1, y1=y1)
    return None


def parse(pdf_path: str | Path, doc_id: str) -> list[Block]:
    blocks: list[Block] = []
    stack: list[tuple[float, str]] = []  # (font size, heading text)
    with pymupdf.open(str(pdf_path)) as doc:
        for pno in range(doc.page_count):
            page = doc[pno]
            data = page.get_text("dict")
            sizes = [
                float(s["size"])
                for b in data["blocks"]
                if b["type"] == 0
                for ln in b["lines"]
                for s in ln["spans"]
                if s["text"].strip()
            ]
            median = statistics.median(sizes) if sizes else 0.0
            ordinal = 0
            for b in data["blocks"]:
                box = _bbox(b["bbox"], page.rotation_matrix)
                if box is None:
                    continue
                if b["type"] == 1:
                    btype, text, max_size = "figure", "", 0.0
                elif b["type"] == 0:
                    lines = [" ".join(s["text"] for s in ln["spans"]).strip() for ln in b["lines"]]
                    text = "\n".join(ln for ln in lines if ln)
                    if not text:
                        continue
                    max_size = max(
                        (float(s["size"]) for ln in b["lines"] for s in ln["spans"]), default=0.0
                    )
                    if max_size >= HEADING_RATIO * median and len(text) < HEADING_MAX_CHARS:
                        btype = "heading"
                    elif _CAPTION.match(text):
                        btype = "caption"
                    else:
                        btype = "paragraph"
                else:
                    continue
                if btype == "heading":
                    # Deviation from BUILD_SPEC 5.1 (its rule is inverted: it would nest a
                    # chapter under a smaller section): pop headings of size <= this one, push.
                    while stack and stack[-1][0] <= max_size:
                        stack.pop()
                    stack.append((max_size, text))
                blocks.append(
                    Block(
                        block_id=block_id(doc_id, pno + 1, ordinal),
                        doc_id=doc_id,
                        page_no=pno + 1,
                        ordinal=ordinal,
                        type=btype,
                        bbox=box,
                        text=text,
                        section_path=[t for _, t in stack],
                        parser="pymupdf",
                    )
                )
                ordinal += 1
    return blocks

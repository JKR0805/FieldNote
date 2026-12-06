"""Render PDF pages to PNG at a fixed DPI."""

from pathlib import Path

import pymupdf

from fieldnote.errors import IngestError
from fieldnote.schema import BBox, Page

SCANNED_CHAR_THRESHOLD = 20


def points_to_pixels(bbox: BBox, dpi: int) -> tuple[int, int, int, int]:
    s = dpi / 72
    return (round(bbox.x0 * s), round(bbox.y0 * s), round(bbox.x1 * s), round(bbox.y1 * s))


def render_pages(
    pdf_path: str | Path, doc_id: str, out_dir: str | Path, dpi: int = 150
) -> list[Page]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as e:  # corrupt or unreadable file
        raise IngestError(f"cannot open {pdf_path}: {e}") from e
    pages: list[Page] = []
    with doc:
        for i in range(doc.page_count):
            page_no = i + 1
            png = out / f"{page_no:04d}.png"
            try:
                page = doc[i]
                scanned = len(page.get_text("text").strip()) < SCANNED_CHAR_THRESHOLD
                page.get_pixmap(dpi=dpi).save(str(png))
                pages.append(
                    Page(
                        doc_id=doc_id,
                        page_no=page_no,
                        width=float(page.rect.width),
                        height=float(page.rect.height),
                        image_path=f"{doc_id}/{page_no:04d}.png",
                        dpi=dpi,
                        is_scanned=scanned,
                        status="ok",
                    )
                )
            except Exception as e:  # noqa: BLE001
                pages.append(
                    Page(
                        doc_id=doc_id,
                        page_no=page_no,
                        width=0.0,
                        height=0.0,
                        image_path="",
                        dpi=dpi,
                        is_scanned=False,
                        status="failed",
                        error=f"{type(e).__name__}: {e}",
                    )
                )
    return pages

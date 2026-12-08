"""Caption baseline: a VLM describes figures and tables; descriptions are indexed as text."""

from pathlib import Path

from PIL import Image
from qdrant_client import QdrantClient

from fieldnote.answer.prompt import CAPTION_PROMPT, PAGE_CAPTION_PROMPT
from fieldnote.answer.provider import ImagePart, LLMProvider, TextPart
from fieldnote.errors import ProviderQuotaExhausted
from fieldnote.ids import caption_id
from fieldnote.index.dense import DenseIndex, TextEncoder
from fieldnote.ingest.render import points_to_pixels
from fieldnote.schema import BBox, Block, Caption, Page

MARGIN_PT = 10.0


def _read(out_path: Path) -> list[Caption]:
    if not out_path.exists():
        return []
    lines = out_path.read_text(encoding="utf-8").splitlines()
    return [Caption.model_validate_json(ln) for ln in lines if ln.strip()]


def generate_captions(
    pages: list[Page],
    blocks: list[Block],
    provider: LLMProvider,
    out_path: str | Path,
    pages_root: str | Path,
    max_tokens: int = 700,
) -> list[Caption]:
    """Caption every figure and table block. Resumable: finished blocks are skipped."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    crops = out.parent / "crops"
    crops.mkdir(exist_ok=True)
    existing = _read(out)
    done = {c.block_id for c in existing}
    per_page: dict[tuple[str, int], int] = {}
    for c in existing:
        per_page[(c.doc_id, c.page_no)] = per_page.get((c.doc_id, c.page_no), 0) + 1
    page_by_key = {(p.doc_id, p.page_no): p for p in pages if p.status != "failed"}
    with open(out, "a", encoding="utf-8") as f:
        for b in blocks:
            if b.type not in ("figure", "table") or b.block_id in done:
                continue
            page = page_by_key.get((b.doc_id, b.page_no))
            if page is None:
                continue
            box = BBox(
                x0=max(0.0, b.bbox.x0 - MARGIN_PT),
                y0=max(0.0, b.bbox.y0 - MARGIN_PT),
                x1=min(page.width, b.bbox.x1 + MARGIN_PT),
                y1=min(page.height, b.bbox.y1 + MARGIN_PT),
            )
            src = Path(pages_root).joinpath(*page.image_path.split("/"))
            crop_path = crops / f"{b.doc_id}_{b.page_no:04d}_{b.ordinal}.png"
            with Image.open(src) as img:
                img.crop(points_to_pixels(box, page.dpi)).save(crop_path)
            comp = provider.complete(
                "", [TextPart(CAPTION_PROMPT), ImagePart(str(crop_path))], max_tokens
            )
            n = per_page.get((b.doc_id, b.page_no), 0)
            per_page[(b.doc_id, b.page_no)] = n + 1
            cap = Caption(
                caption_id=caption_id(b.doc_id, b.page_no, n),
                doc_id=b.doc_id,
                page_no=b.page_no,
                block_id=b.block_id,
                text=comp.text.strip(),
                model_id=provider.model_id,
            )
            f.write(cap.model_dump_json() + "\n")
            f.flush()
            existing.append(cap)
    return existing


def generate_page_captions(
    pages: list[Page],
    page_keys: list[tuple[str, int]],
    provider: LLMProvider,
    out_path: str | Path,
    pages_root: str | Path,
    max_tokens: int = 600,
    failed: list[str] | None = None,
    max_failures: int = 25,
) -> list[Caption]:
    """Caption whole page images, one caption per selected page (``block_id`` None).

    Used instead of per-block crops when the parser's figure blocks are unusable as caption
    units (PyMuPDF reports vector drawings as nothing and decorative fragments as images).
    Resumable: pages already captioned are skipped. A provider error on one page is recorded
    in ``failed`` and the run continues (nothing is written for that page, so a rerun retries
    it); after ``max_failures`` errors, or on ProviderQuotaExhausted, the run stops.
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    failed = failed if failed is not None else []
    existing = _read(out)
    done = {(c.doc_id, c.page_no) for c in existing}
    page_by_key = {(p.doc_id, p.page_no): p for p in pages if p.status != "failed"}
    with open(out, "a", encoding="utf-8") as f:
        for key in page_keys:
            page = page_by_key.get(key)
            if key in done or page is None:
                continue
            src = Path(pages_root).joinpath(*page.image_path.split("/"))
            try:
                comp = provider.complete(
                    "", [TextPart(PAGE_CAPTION_PROMPT), ImagePart(str(src))], max_tokens
                )
            except ProviderQuotaExhausted:
                raise
            except Exception as e:  # one bad page must not end an overnight run
                failed.append(f"{key[0]}#{key[1]}: {type(e).__name__}: {str(e)[:200]}")
                if len(failed) >= max_failures:
                    raise
                continue
            text = comp.text.strip()
            if not text:
                continue
            cap = Caption(
                caption_id=caption_id(key[0], key[1], 0),
                doc_id=key[0],
                page_no=key[1],
                block_id=None,
                text=text,
                model_id=provider.model_id,
            )
            f.write(cap.model_dump_json() + "\n")
            f.flush()
            existing.append(cap)
            done.add(key)
    return existing


class CaptionIndex(DenseIndex):
    source = "caption"

    def __init__(self, client: QdrantClient, encoder: TextEncoder) -> None:
        super().__init__(client, encoder, collection="caption_dense")

    def build_captions(self, captions: list[Caption], blocks: list[Block]) -> None:
        bbox = {b.block_id: b.bbox.model_dump() for b in blocks}
        self.build_items(
            [c.caption_id for c in captions],
            [c.text for c in captions],
            [
                {"doc_id": c.doc_id, "page_no": c.page_no, "bbox": bbox.get(c.block_id or "")}
                for c in captions
            ],
        )

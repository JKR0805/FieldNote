from pathlib import Path

from fakes import FakeProvider, HashTextEncoder
from fieldnote.index import qdrant_store
from fieldnote.index.captions import CaptionIndex, generate_captions
from fieldnote.ingest.parse_pymupdf import parse
from fieldnote.ingest.render import render_pages


def test_resumable_and_indexed(tmp_path: Path, scanned_pdf: Path) -> None:
    pages = render_pages(scanned_pdf, "s", tmp_path / "pages" / "s", dpi=72)
    blocks = parse(scanned_pdf, "s")
    prov = FakeProvider(lambda system, parts: "A grey square. Axis: none. 350 kPa.")
    out = tmp_path / "captions.jsonl"
    caps = generate_captions(pages, blocks, prov, out, tmp_path / "pages")
    assert len(caps) == 1 and prov.calls == 1 and caps[0].caption_id == "s:p1:cap0"
    again = generate_captions(pages, blocks, prov, out, tmp_path / "pages")
    assert prov.calls == 1 and len(again) == 1  # second call made no provider calls

    idx = CaptionIndex(qdrant_store.get_client(None), HashTextEncoder(16))
    idx.build_captions(caps, blocks)
    hit = idx.search(caps[0].text, 1)[0]
    assert hit.source == "caption" and hit.item_id == "s:p1:cap0" and hit.bbox is not None

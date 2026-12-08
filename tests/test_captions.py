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


def test_page_captions_resumable(tmp_path: Path, scanned_pdf: Path) -> None:
    from fieldnote.index.captions import generate_page_captions

    pages = render_pages(scanned_pdf, "s", tmp_path / "pages" / "s", dpi=72)
    prov = FakeProvider(lambda system, parts: "A page with a grey square.")
    out = tmp_path / "page_captions.jsonl"
    keys = [("s", 1), ("s", 99)]  # unknown pages are skipped
    caps = generate_page_captions(pages, keys, prov, out, tmp_path / "pages")
    assert [c.caption_id for c in caps] == ["s:p1:cap0"] and caps[0].block_id is None
    again = generate_page_captions(pages, keys, prov, out, tmp_path / "pages")
    assert prov.calls == 1 and len(again) == 1


def test_page_captions_skip_failed_page(tmp_path: Path, scanned_pdf: Path) -> None:
    from fieldnote.index.captions import generate_page_captions

    pages = render_pages(scanned_pdf, "s", tmp_path / "pages" / "s", dpi=72)

    def boom(system: str, parts: list[object]) -> str:
        raise RuntimeError("CUDA error: out of memory")

    failed: list[str] = []
    out = tmp_path / "page_captions.jsonl"
    caps = generate_page_captions(
        pages, [("s", 1)], FakeProvider(boom), out, tmp_path / "pages", failed=failed
    )
    assert caps == [] and len(failed) == 1 and "out of memory" in failed[0]
    ok = FakeProvider(lambda system, parts: "A grey square.")
    assert len(generate_page_captions(pages, [("s", 1)], ok, out, tmp_path / "pages")) == 1

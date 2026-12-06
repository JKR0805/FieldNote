from pathlib import Path

import pymupdf

from fieldnote.ingest.parse_pymupdf import parse


def test_heading_and_section_path(digital_pdf: Path) -> None:
    blocks = parse(digital_pdf, "d")
    heading = [b for b in blocks if b.type == "heading"]
    assert [h.text for h in heading] == ["Pressure Limits"]
    paras = [b for b in blocks if b.type == "paragraph"]
    assert paras and all(p.section_path == ["Pressure Limits"] for p in paras)
    assert any(b.type == "caption" and b.text.startswith("Table 1") for b in blocks)


def test_boxes_within_page(digital_pdf: Path) -> None:
    with pymupdf.open(str(digital_pdf)) as doc:
        dims = {i + 1: (doc[i].rect.width, doc[i].rect.height) for i in range(doc.page_count)}
    for b in parse(digital_pdf, "d"):
        w, h = dims[b.page_no]
        assert 0 <= b.bbox.x0 and b.bbox.x1 <= w and 0 <= b.bbox.y0 and b.bbox.y1 <= h


def test_ids_stable(digital_pdf: Path) -> None:
    a = [b.block_id for b in parse(digital_pdf, "d")]
    assert a == [b.block_id for b in parse(digital_pdf, "d")]
    assert len(a) == len(set(a))


def test_image_becomes_figure(scanned_pdf: Path) -> None:
    blocks = parse(scanned_pdf, "s")
    assert [b.type for b in blocks] == ["figure"] and blocks[0].text == ""


def test_heading_stack_nesting(tmp_path: Path) -> None:
    from fixtures.make_pdfs import make_nested

    blocks = parse(make_nested(tmp_path / "n.pdf"), "n")
    paths = {b.text: b.section_path for b in blocks if b.type == "heading"}
    assert paths["Chapter One"] == ["Chapter One"]
    assert paths["Section A"] == ["Chapter One", "Section A"]
    assert paths["Section B"] == ["Chapter One", "Section B"]
    assert paths["Chapter Two"] == ["Chapter Two"]
    body = next(b for b in blocks if b.text.startswith("Body text under Section B"))
    assert body.section_path == ["Chapter One", "Section B"]


def test_rotated_page_boxes_in_rendered_frame(tmp_path: Path) -> None:
    from fixtures.make_pdfs import make_rotated

    pdf = make_rotated(tmp_path / "r.pdf")
    with pymupdf.open(str(pdf)) as doc:
        w, h = doc[0].rect.width, doc[0].rect.height  # rotated frame (landscape)
    assert w > h
    for b in parse(pdf, "r"):
        assert 0 <= b.bbox.x0 and b.bbox.x1 <= w and 0 <= b.bbox.y0 and b.bbox.y1 <= h

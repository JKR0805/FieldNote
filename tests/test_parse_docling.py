import importlib.util

import pytest

from fieldnote.ingest.parse_docling import map_label, to_top_left, update_section_stack


def test_label_mapping() -> None:
    assert map_label("section_header") == "heading"
    assert map_label("table") == "table"
    assert map_label("picture") == "figure"
    assert map_label("list_item") == "list"
    assert map_label("footnote") == "paragraph"


def test_bottom_left_flip() -> None:
    box = to_top_left(10, 700, 100, 650, 800, bottom_left_origin=True)
    assert box is not None
    assert (box.y0, box.y1) == (100, 150)
    top = to_top_left(10, 100, 100, 150, 800, bottom_left_origin=False)
    assert top is not None and (top.y0, top.y1) == (100, 150)
    assert to_top_left(5, 5, 5, 9, 800, False) is None


def test_section_stack() -> None:
    s: list[tuple[int, str]] = []
    for lvl, t in [(1, "A"), (2, "B"), (2, "C"), (1, "D")]:
        update_section_stack(s, lvl, t)
    assert [t for _, t in s] == ["D"]


@pytest.mark.skipif(importlib.util.find_spec("docling") is None, reason="docling not installed")
def test_docling_importable() -> None:
    from fieldnote.ingest import parse_docling

    assert callable(parse_docling.parse)

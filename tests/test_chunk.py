import itertools

from fieldnote.ids import block_id
from fieldnote.ingest.chunk import chunk_fixed, chunk_layout
from fieldnote.ingest.tables import table_from_grid
from fieldnote.schema import BBox, Block

BOX = BBox(x0=0, y0=0, x1=1, y1=1)


def blk(page: int, ordinal: int, typ: str, text: str, path: list[str]) -> Block:
    return Block(
        block_id=block_id("d", page, ordinal),
        doc_id="d",
        page_no=page,
        ordinal=ordinal,
        type=typ,
        bbox=BOX,
        text=text,
        section_path=path,
        parser="pymupdf",  # type: ignore[arg-type]
    )


def test_layout_table_alone_and_section_line() -> None:
    blocks = [
        blk(1, 0, "heading", "Limits", ["Limits"]),
        blk(1, 1, "paragraph", "Intro text.", ["Limits"]),
        blk(1, 2, "table", "raw", ["Limits"]),
        blk(1, 3, "paragraph", "After table.", ["Limits"]),
        blk(2, 0, "figure", "", ["Limits"]),
    ]
    table = table_from_grid("d:1:2", [["Model", "P"], ["A1", "350"]])
    chunks = chunk_layout(blocks, [table])
    kinds = [c.kind for c in chunks]
    assert kinds == ["text", "table", "text"]
    assert chunks[1].block_ids == ["d:1:2"]
    assert chunks[1].text == "Limits\nModel: A1; P: 350"
    assert all(c.text.startswith("Limits\n") for c in chunks)
    assert not any("d:2:0" in c.block_ids for c in chunks)


def test_layout_respects_max_chars_and_crosses_pages() -> None:
    blocks = [blk(1, 0, "heading", "H", ["H"])] + [
        blk(1 + i // 3, i % 3 + 1, "paragraph", "x" * 40, ["H"]) for i in range(6)
    ]
    chunks = chunk_layout(blocks, [], max_chars=100)
    assert all(len(c.text) <= 100 for c in chunks)
    assert len(chunks) > 1
    assert any(len(c.pages) > 1 for c in chunks) or len(chunks) >= 3


def test_fixed_overlap_exact() -> None:
    blocks = [blk(1, 0, "paragraph", "".join(chr(97 + i % 26) for i in range(500)), [])]
    chunks = chunk_fixed(blocks, size=100, overlap=20)
    for a, b in itertools.pairwise(chunks):
        assert a.text[-20:] == b.text[:20]
    assert "".join([chunks[0].text] + [c.text[20:] for c in chunks[1:]]) == blocks[0].text

from pathlib import Path

import pymupdf

from fieldnote.index.bm25 import TableIndex
from fieldnote.ingest.tables_pymupdf import extract_tables, table_chunks


def _ruled_table_pdf(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    rows = [["Fluid", "Max pressure (kPa)"], ["Water", "350"], ["Oil", "420"]]
    x = [50, 170, 330]
    y = [50, 80, 110, 140]
    for yy in y:
        page.draw_line((x[0], yy), (x[-1], yy))
    for xx in x:
        page.draw_line((xx, y[0]), (xx, y[-1]))
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            page.insert_text((x[c] + 4, y[r] + 20), text, fontsize=10)
    page.insert_text((50, 40), "Table 1 Limits", fontsize=10)
    doc.save(str(path))


def test_extract_and_index(tmp_path: Path) -> None:
    pdf = tmp_path / "t.pdf"
    _ruled_table_pdf(pdf)
    tables = extract_tables(pdf, "t")
    assert len(tables) == 1
    t = tables[0]
    assert t.block_id == "t:1:t0" and t.n_rows == 3 and t.n_cols == 2
    assert "Max pressure (kPa): 420" in t.text_rendering
    chunks = table_chunks(tables, {("t", 1): "Table 1 Limits"})
    assert chunks[0].chunk_id == "t:p1:t0" and chunks[0].text.startswith("Table 1 Limits\n")
    hit = TableIndex.build(chunks).search("oil pressure", 1)[0]
    assert hit.source == "table" and hit.page_no == 1

from fieldnote.ingest.tables import table_from_grid


def test_header_rendering() -> None:
    t = table_from_grid("b", [["Model", "Max pressure"], ["A1", "350 kPa"]])
    assert t.text_rendering == "Model: A1; Max pressure: 350 kPa"


def test_empty_values_skipped() -> None:
    t = table_from_grid("b", [["Model", "Max"], ["A1", ""]])
    assert t.text_rendering == "Model: A1"


def test_no_header_uses_pipes() -> None:
    t = table_from_grid("b", [["A1", "350"], ["B2", "400"]], header_rows=0)
    assert t.text_rendering == "A1 | 350\nB2 | 400"

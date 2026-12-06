import pytest

from fieldnote import ids


def test_page_key_round_trip() -> None:
    assert ids.parse_page_key(ids.page_key("faa-hb:1", 7)) == ("faa-hb:1", 7)


def test_invalid_page_key() -> None:
    with pytest.raises(ValueError):
        ids.parse_page_key("nohash")


def test_ids_stable_and_formatted() -> None:
    assert ids.block_id("d", 2, 5) == ids.block_id("d", 2, 5) == "d:2:5"
    assert ids.chunk_id("d", 3) == "d:c3"
    assert ids.unit_id("d", 4) == "d:p4"
    assert ids.unit_id("d", 4, 1) == "d:p4:r1"
    assert ids.caption_id("d", 4, 0) == "d:p4:cap0"

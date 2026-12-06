from pathlib import Path

from fakes import HashTextEncoder
from fieldnote.index import qdrant_store
from fieldnote.index.bm25 import BM25Index
from fieldnote.index.dense import DenseIndex
from fieldnote.schema import Chunk


def _chunk(n: int, text: str, page: int = 1) -> Chunk:
    return Chunk(chunk_id=f"d:c{n}", doc_id="d", pages=[page], block_ids=[], kind="text", text=text)


CHUNKS = [
    _chunk(0, "pump maintenance schedule every six months", 1),
    _chunk(1, "maximum pressure rating is 350 kPa for model A1", 2),
    _chunk(2, "valve seal replacement procedure", 3),
    _chunk(3, "electrical wiring diagram overview", 4),
]


def test_bm25_exact_term_first_and_roundtrip(tmp_path: Path) -> None:
    idx = BM25Index.build(CHUNKS)
    hits = idx.search("350 kPa pressure", 3)
    assert hits[0].item_id == "d:c1" and hits[0].page_no == 2 and hits[0].source == "bm25"
    idx.save(tmp_path / "bm25.pkl")
    again = BM25Index.load(tmp_path / "bm25.pkl")
    assert [h.item_id for h in again.search("350 kPa pressure", 3)] == [h.item_id for h in hits]


def test_bm25_empty_query() -> None:
    assert BM25Index.build(CHUNKS).search("!!!", 3) == []


def test_dense_identical_text_first() -> None:
    client = qdrant_store.get_client(None)
    idx = DenseIndex(client, HashTextEncoder(16))
    idx.build(CHUNKS)
    hits = idx.search(CHUNKS[2].text, 3)
    assert hits[0].item_id == "d:c2" and hits[0].page_no == 3 and hits[0].source == "dense"
    assert qdrant_store.count(client, "text_dense") == 4

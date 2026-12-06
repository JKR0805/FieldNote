from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from fakes import HashVisualEncoder
from fieldnote.index import qdrant_store
from fieldnote.index.visual import VisualIndex, export_vectors, maxsim
from fieldnote.schema import Page


def test_maxsim_hand_computed() -> None:
    q = np.array([[1, 0], [0, 1]], dtype=np.float32)
    d = np.array([[1, 0], [0.5, 0.5]], dtype=np.float32)
    assert maxsim(q, d) == 1.5


def _pages(tmp_path: Path) -> list[Page]:
    pages = []
    for n, shade in [(1, 40), (2, 200)]:
        rel = f"d/{n:04d}.png"
        (tmp_path / "pages" / "d").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (20 + n, 20), (shade, shade, shade)).save(tmp_path / "pages" / rel)
        pages.append(
            Page(
                doc_id="d",
                page_no=n,
                width=100,
                height=100,
                image_path=rel,
                dpi=72,
                is_scanned=False,
                status="ok",
            )
        )
    pages.append(
        Page(
            doc_id="d",
            page_no=3,
            width=0,
            height=0,
            image_path="",
            dpi=72,
            is_scanned=False,
            status="failed",
            error="x",
        )
    )
    return pages


def test_export_load_and_search(tmp_path: Path) -> None:
    enc = HashVisualEncoder(dim=8, n_vectors=3)
    units = export_vectors(
        _pages(tmp_path), enc, tmp_path / "vec", tmp_path / "pages", batch_size=1
    )
    assert [u.unit_id for u in units] == ["d:p1", "d:p2"]  # failed page skipped
    client = qdrant_store.get_client(None)

    class QueryAsDoc2(HashVisualEncoder):
        def encode_query(self, text: str) -> np.ndarray[Any, Any]:
            return np.load(tmp_path / "vec" / "d" / "p0002.npy")

    idx = VisualIndex(client, QueryAsDoc2(dim=8))
    assert idx.load_exported(tmp_path / "vec") == 2
    hits = idx.search("anything", 2)
    assert [h.item_id for h in hits] == ["d:p2", "d:p1"]
    assert hits[0].page_no == 2 and hits[0].source == "visual"

import hashlib
from pathlib import Path

import httpx

from conftest import manifest_row, write_manifest
from fieldnote.ingest.fetch import fetch_all, load_manifest

DATA = b"%PDF-fake"
GOOD = hashlib.sha256(DATA).hexdigest()


def _client(calls: list[str], body: bytes = DATA) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        return httpx.Response(200, content=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_correct_hash_saved(tmp_path: Path) -> None:
    rows = load_manifest(write_manifest(tmp_path / "m.csv", [manifest_row("a", GOOD)]))
    res = fetch_all(rows, tmp_path / "out", _client([]))
    assert res[0].status == "downloaded"
    assert (tmp_path / "out" / "a.pdf").read_bytes() == DATA


def test_wrong_hash_removed(tmp_path: Path) -> None:
    rows = load_manifest(write_manifest(tmp_path / "m.csv", [manifest_row("a", "0" * 64)]))
    res = fetch_all(rows, tmp_path / "out", _client([]))
    assert res[0].status == "hash_mismatch"
    assert not (tmp_path / "out" / "a.pdf").exists()


def test_existing_valid_not_redownloaded(tmp_path: Path) -> None:
    rows = load_manifest(write_manifest(tmp_path / "m.csv", [manifest_row("a", GOOD)]))
    calls: list[str] = []
    fetch_all(rows, tmp_path / "out", _client(calls))
    res = fetch_all(rows, tmp_path / "out", _client(calls))
    assert res[0].status == "cached"
    assert len(calls) == 1


def test_manifest_with_bom(tmp_path: Path) -> None:
    p = write_manifest(tmp_path / "m.csv", [manifest_row("a", GOOD)])
    p.write_bytes(bytes([0xEF, 0xBB, 0xBF]) + p.read_bytes())
    assert load_manifest(p)[0].doc_id == "a"

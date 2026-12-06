"""Download manifest PDFs and verify SHA-256. PDFs are never committed."""

import csv
import hashlib
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from fieldnote.errors import ManifestError
from fieldnote.schema import ManifestRow

FetchStatus = Literal["downloaded", "cached", "verified", "missing", "hash_mismatch", "error"]


class FetchResult(BaseModel):
    doc_id: str
    status: FetchStatus
    path: str = ""
    error: str = ""


def load_manifest(path: str | Path) -> list[ManifestRow]:
    rows: list[ManifestRow] = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for i, raw in enumerate(csv.DictReader(f), start=2):
            try:
                rows.append(ManifestRow.model_validate(raw))
            except ValidationError as e:
                raise ManifestError(f"{path} line {i}: {e}") from e
    return rows


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pdf_path(out_dir: str | Path, doc_id: str) -> Path:
    return Path(out_dir) / f"{doc_id}.pdf"


def fetch_all(
    rows: list[ManifestRow], out_dir: str | Path, client: httpx.Client | None = None
) -> list[FetchResult]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    own = client is None
    http = client or httpx.Client(follow_redirects=True, timeout=60.0)
    results: list[FetchResult] = []
    try:
        for row in rows:
            target = pdf_path(out, row.doc_id)
            if target.exists() and sha256_file(target) == row.sha256:
                results.append(FetchResult(doc_id=row.doc_id, status="cached", path=str(target)))
                continue
            try:
                resp = http.get(row.url)
                resp.raise_for_status()
            except httpx.HTTPError as e:
                results.append(FetchResult(doc_id=row.doc_id, status="error", error=str(e)))
                continue
            target.write_bytes(resp.content)
            if sha256_file(target) != row.sha256:
                target.unlink()
                results.append(FetchResult(doc_id=row.doc_id, status="hash_mismatch"))
            else:
                results.append(
                    FetchResult(doc_id=row.doc_id, status="downloaded", path=str(target))
                )
    finally:
        if own:
            http.close()
    return results


def verify(rows: list[ManifestRow], out_dir: str | Path) -> list[FetchResult]:
    results: list[FetchResult] = []
    for row in rows:
        target = pdf_path(out_dir, row.doc_id)
        if not target.exists():
            results.append(FetchResult(doc_id=row.doc_id, status="missing"))
        elif sha256_file(target) != row.sha256:
            results.append(FetchResult(doc_id=row.doc_id, status="hash_mismatch"))
        else:
            results.append(FetchResult(doc_id=row.doc_id, status="verified", path=str(target)))
    return results

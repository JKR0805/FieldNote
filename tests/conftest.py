import csv
import hashlib
from pathlib import Path

import pytest

from fixtures.make_pdfs import make_digital, make_scanned

FIELDS = [
    "doc_id",
    "title",
    "publisher",
    "version_date",
    "url",
    "retrieved_on",
    "sha256",
    "pages",
    "rights_basis",
    "rights_evidence",
    "third_party_content",
    "redistributable",
]


def manifest_row(
    doc_id: str, sha: str, pages: int = 1, url: str = "http://x/a.pdf"
) -> dict[str, str]:
    return {
        "doc_id": doc_id,
        "title": doc_id,
        "publisher": "test",
        "version_date": "2026",
        "url": url,
        "retrieved_on": "2026-01-01",
        "sha256": sha,
        "pages": str(pages),
        "rights_basis": "test",
        "rights_evidence": "test",
        "third_party_content": "none",
        "redistributable": "no",
    }


def write_manifest(path: Path, rows: list[dict[str, str]]) -> Path:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def digital_pdf(tmp_path: Path) -> Path:
    return make_digital(tmp_path / "digital.pdf")


@pytest.fixture
def scanned_pdf(tmp_path: Path) -> Path:
    return make_scanned(tmp_path / "scanned.pdf")

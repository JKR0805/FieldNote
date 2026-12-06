import shutil
from pathlib import Path

from conftest import manifest_row, sha, write_manifest
from fieldnote.ingest.pipeline import ingest


def _setup(tmp_path: Path, digital: Path, scanned: Path) -> tuple[Path, Path]:
    pdfs = tmp_path / "pdfs"
    pdfs.mkdir()
    shutil.copy(digital, pdfs / "dig.pdf")
    shutil.copy(scanned, pdfs / "scan.pdf")
    (pdfs / "bad.pdf").write_bytes(b"this is not a pdf")
    rows = [
        manifest_row("dig", sha(digital), 2),
        manifest_row("scan", sha(scanned), 1),
        manifest_row("bad", "0" * 64),
    ]
    return write_manifest(tmp_path / "m.csv", rows), pdfs


def _run(tmp_path: Path, m: Path, pdfs: Path):  # type: ignore[no-untyped-def]
    return ingest(
        m,
        "pymupdf",
        72,
        "layout",
        pdf_dir=pdfs,
        parsed_root=tmp_path / "parsed",
        pages_root=tmp_path / "pages",
    )


def test_scanned_flag_failure_and_idempotence(
    tmp_path: Path, digital_pdf: Path, scanned_pdf: Path
) -> None:
    m, pdfs = _setup(tmp_path, digital_pdf, scanned_pdf)
    first = {d.doc_id: d for d in _run(tmp_path, m, pdfs).docs}
    assert first["scan"].scanned == 1 and first["scan"].status == "ok"
    assert (
        first["dig"].status == "ok" and first["dig"].pages_total == 2 and first["dig"].chunks >= 1
    )
    assert first["bad"].status == "failed" and first["bad"].error
    second = {d.doc_id: d for d in _run(tmp_path, m, pdfs).docs}
    assert second["dig"].status == "skipped" and second["scan"].status == "skipped"
    assert second["bad"].status == "failed"
    assert second["dig"].chunks == first["dig"].chunks


def test_image_path_is_portable(tmp_path: Path, digital_pdf: Path, scanned_pdf: Path) -> None:
    m, pdfs = _setup(tmp_path, digital_pdf, scanned_pdf)
    _run(tmp_path, m, pdfs)
    first = (tmp_path / "parsed" / "dig" / "pages.jsonl").read_text().splitlines()[0]
    assert '"image_path":"dig/0001.png"' in first

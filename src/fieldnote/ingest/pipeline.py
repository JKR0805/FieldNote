"""Ingestion: parse, render, chunk. Idempotent on (sha256, parser, dpi)."""

import json
from pathlib import Path
from typing import Literal, TypeVar

from pydantic import BaseModel

from fieldnote import paths
from fieldnote.errors import IngestError
from fieldnote.ingest import chunk as chunking_mod
from fieldnote.ingest.fetch import load_manifest, pdf_path, sha256_file
from fieldnote.ingest.render import render_pages
from fieldnote.schema import Block, Chunk, Page, Table

_T = TypeVar("_T", bound=BaseModel)


class DocReport(BaseModel):
    doc_id: str
    status: Literal["ok", "skipped", "failed"]
    error: str = ""
    pages_total: int = 0
    pages_ok: int = 0
    pages_partial: int = 0
    pages_failed: int = 0
    scanned: int = 0
    blocks: int = 0
    tables: int = 0
    chunks: int = 0


class IngestReport(BaseModel):
    docs: list[DocReport]


def _write_jsonl(path: Path, items: list[BaseModel]) -> None:
    path.write_text("".join(i.model_dump_json() + "\n" for i in items), encoding="utf-8")


def _read_jsonl(path: Path, model: type[_T]) -> list[_T]:
    if not path.exists():
        return []
    return [
        model.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _make_chunks(blocks: list[Block], tables: list[Table], chunking: str) -> list[Chunk]:
    if chunking == "layout":
        return chunking_mod.chunk_layout(blocks, tables)
    return chunking_mod.chunk_fixed(blocks)


def _report(doc_id: str, status: Literal["ok", "skipped"], d: Path, chunking: str) -> DocReport:
    pages = _read_jsonl(d / "pages.jsonl", Page)
    return DocReport(
        doc_id=doc_id,
        status=status,
        pages_total=len(pages),
        pages_ok=sum(p.status == "ok" for p in pages),
        pages_partial=sum(p.status == "partial" for p in pages),
        pages_failed=sum(p.status == "failed" for p in pages),
        scanned=sum(p.is_scanned for p in pages),
        blocks=len(_read_jsonl(d / "blocks.jsonl", Block)),
        tables=len(_read_jsonl(d / "tables.jsonl", Table)),
        chunks=len(_read_jsonl(d / f"chunks_{chunking}.jsonl", Chunk)),
    )


def _parse(parser: str, pdf: Path, doc_id: str) -> tuple[list[Block], list[Table]]:
    if parser == "pymupdf":
        from fieldnote.ingest import parse_pymupdf

        return parse_pymupdf.parse(pdf, doc_id), []
    from fieldnote.ingest import parse_docling  # type: ignore[attr-defined,unused-ignore]

    result: tuple[list[Block], list[Table]] = parse_docling.parse(pdf, doc_id)
    return result


def ingest(
    manifest_path: str | Path,
    parser: Literal["pymupdf", "docling"] = "pymupdf",
    dpi: int = 150,
    chunking: Literal["layout", "fixed"] = "layout",
    pdf_dir: str | Path | None = None,
    parsed_root: str | Path | None = None,
    pages_root: str | Path | None = None,
) -> IngestReport:
    pdfs = Path(pdf_dir) if pdf_dir else paths.pdfs_dir()
    parsed = Path(parsed_root) if parsed_root else paths.parsed_dir()
    pages_out = Path(pages_root) if pages_root else paths.pages_dir()
    reports: list[DocReport] = []
    for row in load_manifest(manifest_path):
        doc_id = row.doc_id
        d = parsed / doc_id
        try:
            pdf = pdf_path(pdfs, doc_id)
            if not pdf.exists():
                raise IngestError(f"missing file {pdf}")
            sha = sha256_file(pdf)
            meta_path = d / "_meta.json"
            meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
            same = (
                meta.get("sha256") == sha
                and meta.get("parser") == parser
                and meta.get("dpi") == dpi
            )
            chunks_file = d / f"chunks_{chunking}.jsonl"
            if same and chunking in meta.get("chunkings", []) and chunks_file.exists():
                reports.append(_report(doc_id, "skipped", d, chunking))
                continue
            d.mkdir(parents=True, exist_ok=True)
            if same:
                blocks = _read_jsonl(d / "blocks.jsonl", Block)
                tables = _read_jsonl(d / "tables.jsonl", Table)
                chunkings = [*meta.get("chunkings", []), chunking]
            else:
                pages = render_pages(pdf, doc_id, pages_out / doc_id, dpi)
                blocks, tables = _parse(parser, pdf, doc_id)
                _write_jsonl(d / "pages.jsonl", list(pages))
                _write_jsonl(d / "blocks.jsonl", list(blocks))
                _write_jsonl(d / "tables.jsonl", list(tables))
                chunkings = [chunking]
            _write_jsonl(chunks_file, list(_make_chunks(blocks, tables, chunking)))
            meta_path.write_text(
                json.dumps({"sha256": sha, "parser": parser, "dpi": dpi, "chunkings": chunkings})
            )
            reports.append(_report(doc_id, "ok", d, chunking))
        except Exception as e:  # noqa: BLE001 - one bad document must not stop the run
            reports.append(
                DocReport(doc_id=doc_id, status="failed", error=f"{type(e).__name__}: {e}")
            )
    return IngestReport(docs=reports)

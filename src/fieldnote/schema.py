"""Data model. All models are frozen and reject unknown fields."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator


class _M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ManifestRow(_M):
    doc_id: str
    title: str
    publisher: str
    version_date: str
    url: str
    retrieved_on: str
    sha256: str
    pages: int
    rights_basis: str
    rights_evidence: str
    third_party_content: str
    redistributable: Literal["yes", "no", "unknown"]


class BBox(_M):
    """PDF points, origin top-left."""

    x0: float
    y0: float
    x1: float
    y1: float

    @model_validator(mode="after")
    def _ordered(self) -> "BBox":
        if not (self.x0 < self.x1 and self.y0 < self.y1):
            raise ValueError("BBox requires x0 < x1 and y0 < y1")
        return self


class Page(_M):
    doc_id: str
    page_no: int
    width: float
    height: float
    image_path: str
    dpi: int
    is_scanned: bool
    status: Literal["ok", "partial", "failed"]
    error: str = ""


class Block(_M):
    block_id: str
    doc_id: str
    page_no: int
    ordinal: int
    type: Literal["heading", "paragraph", "list", "table", "figure", "caption"]
    bbox: BBox
    text: str
    section_path: list[str]
    parser: Literal["pymupdf", "docling"]


class Cell(_M):
    row: int
    col: int
    text: str
    is_header: bool = False
    row_span: int = 1
    col_span: int = 1


class Table(_M):
    block_id: str
    n_rows: int
    n_cols: int
    cells: list[Cell]
    text_rendering: str


class Chunk(_M):
    chunk_id: str
    doc_id: str
    pages: list[int]
    block_ids: list[str]
    kind: Literal["text", "table"]
    text: str


class VisualUnit(_M):
    unit_id: str
    doc_id: str
    page_no: int
    bbox: BBox | None
    n_vectors: int
    vector_file: str


class Caption(_M):
    caption_id: str
    doc_id: str
    page_no: int
    block_id: str | None
    text: str
    model_id: str


class PageRef(_M):
    doc_id: str
    page_no: int


class RegionRef(_M):
    doc_id: str
    page_no: int
    bbox: BBox


class GoldQuestion(_M):
    qid: str
    question: str
    answer: str
    answer_type: Literal["numeric", "short", "free", "none"]
    modality: Literal["text", "table", "figure", "multi_page", "unanswerable"]
    gold_pages: list[PageRef]
    gold_regions: list[RegionRef]
    rationale: str
    author: str
    verified_by: str
    split: Literal["dev", "holdout"]


class Candidate(_M):
    source: Literal["bm25", "dense", "visual", "caption", "table", "fused", "rerank"]
    item_id: str
    doc_id: str
    page_no: int
    score: float
    bbox: BBox | None = None


class EvidenceItem(_M):
    evidence_id: str
    kind: Literal["text", "table", "image"]
    doc_id: str
    page_no: int
    bbox: BBox | None = None
    text: str = ""
    image_path: str = ""
    item_id: str


class Citation(_M):
    evidence_id: str
    doc_id: str
    page_no: int
    bbox: BBox | None = None


class QueryResponse(_M):
    answer: str
    abstained: bool
    abstain_reason: Literal[
        "",
        "low_retrieval_score",
        "model_insufficient",
        "no_valid_citation",
        "generation_error",
        "verifier_rejected",
    ]
    citations: list[Citation]
    retrieved: dict[str, list[Candidate]]
    timings_ms: dict[str, float]
    tokens: dict[str, int]
    model_id: str
    numeric_supported: bool | None = None
    guard_log: list[str] = []  # what the opt-in injection guard removed, if it ran
    verifier: dict[str, bool | None] | None = None  # the opt-in verifier's flags, if it ran

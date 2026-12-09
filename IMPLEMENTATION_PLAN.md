# Fieldnote — Implementation Plan

Companion to [PLAN.md](PLAN.md), which holds the rationale, audit and sources. This document says how I'll build it. It contains no code and nothing here has been executed. **VERIFY** marks facts to check at build time; **DECIDE** marks choices made at a named point.

Assumes EvalForge exists: Fieldnote writes its retrieval results as EvalForge run records and uses its comparator.

---

## 1. Outcome

1. An ingestion pipeline that turns audited PDFs into text blocks, structured tables and page images with stable IDs and page coordinates.
2. Four indexes queryable separately: BM25, dense text, page-image multi-vector, and a caption-text baseline.
3. A query service that fuses candidates, generates an answer restricted to cited evidence, validates the citations, and abstains when evidence is insufficient.
4. A 150-question gold set with page and region labels.
5. A benchmark report comparing configurations per modality, with intervals and a failure gallery.
6. A minimal viewer that shows the answer next to the highlighted page region.

## 2. Environment and prerequisites

| Item | Choice | Note |
|---|---|---|
| OS | Windows 11 with Docker Desktop (WSL2 backend) for Qdrant | Everything else runs natively |
| Python | 3.11 | |
| GPU | None locally. One-off indexing job on a hosted notebook GPU or a rented GPU | Embeddings are exported as files and loaded locally |
| Disk | ~10 GB (PDFs, page images, 1–2 GB of vectors) | Estimate |
| Accounts | Hugging Face; one generation provider with a free or low-cost tier | Keys in environment variables only |

Dependencies to pin: `docling`, `pymupdf`, a BM25 library, `sentence-transformers`, `colpali-engine` (**VERIFY**: the ColQwen2 checkpoint needs a version above 0.3.4, and 0.3.13+ changes the query prefix; choose one and record it), `transformers`, `torch`, `qdrant-client`, `fastapi`, `pydantic`, `pillow`, `pytest`, plus EvalForge as a local dependency.

**VERIFY before starting:** Qdrant's current multi-vector (late-interaction) support and its storage options; the licence on each ViDoRe V3 dataset card I intend to use; whether a smaller visual retriever is available if the 2B model is too heavy.

## 3. Repository layout

```
fieldnote/
  pyproject.toml  docker-compose.yml  README.md  LICENSE
  CORPUS_MANIFEST.csv            # one row per document with rights evidence
  src/fieldnote/
    schema.py
    ingest/
      fetch.py                   # download by manifest URL, verify SHA-256
      parse_docling.py
      parse_pymupdf.py
      render.py                  # page -> image at a fixed DPI
      normalize.py               # stable IDs, coordinate system, block typing
      tables.py                  # cell grid + text rendering
      status.py                  # per-page ingestion status
    index/
      bm25.py  dense.py  visual.py  captions.py
      store.py                   # Qdrant collections + local metadata
    retrieve/
      fusion.py  rerank.py  router.py
    answer/
      evidence.py                # select and pack evidence
      sufficiency.py             # abstention decision
      generate.py                # provider adapter, structured output
      validate.py                # citation validator
    api.py
    eval/
      goldset.py                 # schema + validation for the gold set
      retrieval_eval.py          # emits EvalForge run records
      answer_eval.py
      latency.py
  notebooks/
    visual_index_job.ipynb       # the one GPU job; produces embedding files
  viewer/                        # single static page
  data/
    gold/  questions_dev.jsonl  holdout.sha256
    pdfs/  pages/  parsed/       # git-ignored
  configs/
  tests/
  docs/  parser_comparison.md  visual_poc.md  report.md  threat_model.md
```

## 4. Data contracts

**Manifest row:** `doc_id`, `title`, `publisher`, `version_date`, `url`, `retrieved_on`, `sha256`, `pages`, `rights_basis` (for example "US federal work, 17 U.S.C. §105"), `rights_evidence` (where on the document or site this is stated), `third_party_content` (none | flagged pages), `redistributable` (yes | no | unknown).

**Page:** `doc_id`, `page_no` (1-based), `width`, `height`, `image_path`, `is_scanned`, `ingest_status` (ok | partial | failed), `error`.

**Block:** `block_id` = `{doc_id}:{page_no}:{ordinal}`, `type` (heading | paragraph | list | table | figure | caption), `bbox` (x0, y0, x1, y1 in page points, origin top-left), `text`, `section_path`, `parser`.

**Table:** `block_id`, `n_rows`, `n_cols`, `cells` (row, column, text, spans, header flag), `text_rendering` (row-wise "header: value" lines used for retrieval).

**Chunk (text index unit):** `chunk_id`, `block_ids`, `doc_id`, `pages`, `text`, `kind` (text | table).

**Visual unit:** `unit_id`, `doc_id`, `page_no`, `bbox` (whole page, or crop), `vector_file`, `n_vectors`.

**Gold question:** `qid`, `question`, `answer`, `answer_type` (numeric | short | free | none), `modality` (text | table | figure | multi_page | unanswerable), `gold_pages` (list of doc + page), `gold_regions` (boxes), `rationale`, `author`, `verified_by`, `split`.

**Query response:** `answer`, `abstained`, `abstain_reason`, `citations` (list of `block_id` or `unit_id` with doc, page, bbox), `retrieved` (per retriever, for debugging), `timings`, `tokens`, `model_id`.

## 5. Component specifications

**Fetch** — downloads each manifest URL, checks the hash, refuses on mismatch. PDFs are never committed.

**Parsers** — both produce the same block schema so they are interchangeable. Docling is the default for layout and tables; PyMuPDF is the fast text baseline. Scanned pages are detected (little or no extractable text) and routed to Docling's OCR path. Every page gets a status row; nothing fails silently.

**Normaliser** — assigns IDs deterministically from document hash, page and reading order, so re-ingestion gives identical IDs. Converts all coordinates to one system.

**Chunker** — two strategies for the ablation: (a) layout-aware: chunks follow section and block boundaries, tables kept whole; (b) fixed-size windows over concatenated text.

**Text indexes** — BM25 and a small dense model over chunks. Table chunks use the text rendering but keep a pointer to the cell grid.

**Visual index** — page images encoded on a GPU in one batch job; vectors saved per page; loaded into a Qdrant multi-vector collection. Query encoding runs locally on CPU. Record index size and build time.

**Caption baseline** — a vision-language model describes each figure, chart and table image; the descriptions are embedded as text. This is the baseline my plan requires, built with the same generation provider used for answering so the comparison is about indexing, not model quality. Store the captions; they are part of the experiment record.

**Fusion** — reciprocal-rank fusion across retrievers, mapping every candidate to a page so text and visual results are comparable. Weights, if any, tuned on dev only.

**Evidence selection** — top pages after fusion; for each, pass the relevant text blocks, the table text rendering, and (for the multimodal pipeline) the page image or crop. A fixed budget of evidence items.

**Sufficiency check** — DECIDE after first dev results. Candidates, in order of preference: a fused-score threshold tuned on dev; then the generator's own structured "insufficient evidence" output; then both. Report which was used.

**Generator** — one provider adapter. Evidence is passed as delimited data with IDs. The output schema is: answer text, list of evidence IDs used, and an insufficiency flag. One retry on schema failure, then an error.

**Citation validator** — deterministic. Every cited ID must be in the evidence set that was sent. Unknown IDs are removed; if none remain, the response becomes an abstention. For numeric answers, an additional check that the number string appears in the cited text or table cells (skipped for figure evidence, and reported as such).

**API** — `POST /query`, `GET /documents`, `GET /page/{doc_id}/{page_no}` (image), `GET /health`. Local single user, no authentication, bound to localhost; documented as such.

**Viewer** — one static page: question box, answer, citation list, page image with a rectangle overlay. No history, no accounts.

## 6. Work breakdown

Effort: S ≈ a few sessions, M ≈ about a week part-time, L ≈ several weeks.

### Phase 0 — Corpus (S–M)

| # | Task | Output | Check |
|---|---|---|---|
| 0.1 | Extend the EvalForge manifest to 30–40 documents; audit each for rights | `CORPUS_MANIFEST.csv` | Every row has evidence; rejected documents listed with reasons |
| 0.2 | Aim for coverage: documents rich in tables, schematics, charts, and at least five scanned ones | manifest notes | Modality mix recorded |
| 0.3 | Fetch and hash | local PDFs | Hashes match |

### Phase 1 — Ingestion (M)

| # | Task | Output | Check |
|---|---|---|---|
| 1.1 | Block schema and normaliser | modules | Re-ingest gives identical IDs |
| 1.2 | Both parsers to the common schema | modules | Same document through both yields valid blocks |
| 1.3 | Page rendering at a fixed DPI; DECIDE the DPI in the visual proof of concept | images | Coordinates map correctly onto images (overlay test on 10 pages) |
| 1.4 | Table extraction to cell grids | tables | 20 tables checked by hand; error types counted |
| 1.5 | Parser comparison on 30 sampled pages: reading order, table fidelity, scanned pages, time per page | `parser_comparison.md` | Default parser chosen with evidence |
| 1.6 | Ingestion status report | manifest of failures | Failures visible, not hidden |

### Phase 2 — Visual proof of concept (S) — gate before investing further

| # | Task | Output | Check |
|---|---|---|---|
| 2.1 | Pick 20 hard pages (dense tables, small labels on schematics) and write 2 questions each | mini set | |
| 2.2 | Encode pages on a hosted GPU; record memory, time per page, vector count | notes | |
| 2.3 | Compare whole-page against crop-level units, and two DPIs | `visual_poc.md` | **Go** if the right page is in the top 5 for a clear majority; otherwise switch model or make crops the default; if still poor, the visual arm continues as a reported negative result |

### Phase 3 — Gold set (L)

| # | Task | Output | Check |
|---|---|---|---|
| 3.1 | Annotation guideline, including how to write questions that are answerable *only* from the figure or table | guideline | Trial of 10 |
| 3.2 | Author 150 questions with pages and region boxes (a simple box-drawing step in the viewer is acceptable tooling) | gold file | I verify every row against the page myself |
| 3.3 | For each visual question, record whether the answer is also recoverable from extracted text; exclude or relabel if so | flag | Keeps the visual subset honest |
| 3.4 | Unanswerable subset: topic present, answer absent | 25 rows | Checked by searching the corpus |
| 3.5 | Stratified 90/60 split; seal holdout | split, hash, access log | |

### Phase 4 — Indexes and retrieval experiments (M)

| # | Task | Output | Check |
|---|---|---|---|
| 4.1 | BM25 and dense indexes over both chunking strategies | indexes | |
| 4.2 | Full visual indexing job; export and load vectors | Qdrant collection | Index size and build time recorded |
| 4.3 | Caption baseline: generate, store and index captions | caption index | Captions spot-checked on 30 items |
| 4.4 | Fusion and optional reranker | modules | Unit tests on ordering |
| 4.5 | Retrieval evaluation emitting EvalForge run records, with page-level relevance | runs | At least these configurations on dev: BM25, dense, hybrid, hybrid+rerank, visual only, caption only, hybrid+visual, hybrid+caption |
| 4.6 | Per-modality tables and paired comparisons | tables | Intervals reported |

### Phase 5 — Answering (M)

| # | Task | Output | Check |
|---|---|---|---|
| 5.1 | Provider adapter with structured output | module | Schema failures counted |
| 5.2 | Evidence packing for text-only and multimodal pipelines | module | Token counts logged |
| 5.3 | Citation validator | module | Tests: unknown ID removed; all-unknown becomes abstention |
| 5.4 | Sufficiency check tuned on dev | threshold + curve | Abstention precision and recall across thresholds |
| 5.5 | Answer evaluation: normalised exact match for numeric and short answers; human reading of a sample for free text; citation correctness against gold pages and regions | results | Judge, if used, calibrated on 50 human labels |
| 5.6 | Injection check: plant instruction-like text in a test PDF and confirm it is treated as data | test + note in `threat_model.md` | |

### Phase 6 — Service, viewer, operations (S–M)

| # | Task | Output | Check |
|---|---|---|---|
| 6.1 | API and Docker Compose | running stack | Cold start documented |
| 6.2 | Viewer with region highlight | page | Works for text, table and figure citations |
| 6.3 | Latency per stage at concurrency 1, with hardware stated; storage footprint; cost per query from token counts and a dated price | table | No throughput claims |

### Phase 7 — Holdout and report (S)

| # | Task | Output | Check |
|---|---|---|---|
| 7.1 | One holdout pass per reported configuration | results | Access log entries |
| 7.2 | Failure gallery: 20–30 cases with page crops, classified by the taxonomy | section | |
| 7.3 | Optional: ViDoRe V3 subset as an external check on the retrieval stack | table, labelled as a subset | Licence recorded |
| 7.4 | Report | `docs/report.md` | States where visual retrieval lost |

## 7. Test plan

| Layer | What |
|---|---|
| Unit | ID stability, coordinate conversion, table rendering, fusion, validator, schema parsing |
| Integration | A three-document fixture corpus (one born-digital, one scanned, one table-heavy) through ingest → index → query |
| Regression | The dev-split retrieval run gated by EvalForge in CI on a small cached index |
| Manual | Overlay check of boxes on images; caption spot-check |

## 8. Reproducibility record

Manifest hash · parser and version · DPI · chunking config · model IDs and revisions for dense, visual, caption and generation models · `colpali-engine` version · fusion parameters · prompt version · gold-set hash and split · seed · code commit · hardware for each stage · price snapshot date.

## 9. Decision points

| When | Decision | Default |
|---|---|---|
| After 1.5 | Default parser | Docling |
| After 2.3 | Visual model, page versus crop, DPI | ColQwen2-class, whole page |
| After 4.6 | Whether a reranker earns its latency | Off unless dev shows a clear gain |
| After 5.4 | Sufficiency mechanism | Score threshold |
| Before publishing | Which source PDFs may be redistributed | None; link and hash only |

## 10. Definition of done

State as of 2026-12-09:

- [ ] Manifest with rights evidence for every document. Partly met: every document has
  text-scan evidence and a rights basis; 22 of 32 (DOE, NASA, NIST) also quote the publisher's
  reuse policy. The FAA and USGS policy pages refused automated fetching, so their 10 documents
  have no policy quote yet (`docs/corpus_audit.md`).
- [x] Ingestion handles born-digital and scanned PDFs and reports failures (per-page and
  per-document status in the ingest report; the scanned path is unit-tested only, because the
  corpus has no scanned documents: report section 8)
- [x] Text, table, visual and caption retrieval each evaluable alone (`configs/search_*.yaml`)
- [x] 150 human-verified questions, holdout sealed (2026-12-06, `data/gold/holdout.sha256`)
- [x] Caption-only versus page-image comparison on visual questions, with intervals (report 4.4)
- [x] Citations validated in code; abstention measured on unanswerable questions (report 5)
- [x] Latency, storage and cost reported with hardware (report 6)
- [x] Report with failure gallery and limitations (report 7 and 9)

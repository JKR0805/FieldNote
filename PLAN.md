# Fieldnote — Multimodal Technical Knowledge Assistant (Plan)

**Skill category:** RAG and retrieval · **Status:** planning only, nothing built or run · **Facts verified:** 2026-11-16 unless stated

Labels: **[F]** sourced fact · **[R]** recommendation · **[A]** assumption or estimate to be measured · **UNVERIFIED** not confirmed from a primary source.

---

## A. Executive definition

| | |
|---|---|
| Problem | Technical answers often live in a table, schematic or chart. Text-only RAG either misses them or answers from a lossy caption. |
| User | A technician or engineer querying a fixed library of manuals and handbooks. |
| Why it matters | A wrong operating limit read from the wrong table row is a safety and cost problem; the answer must point at the page region it came from, or abstain. |
| What it proves | Layout-aware ingestion, hybrid and late-interaction visual retrieval, fusion, citation validation, abstention, and a per-modality evaluation. |
| Differentiator | A controlled comparison of **caption-only indexing versus direct page-image retrieval** on human-written visual-evidence questions, with region-level citations checked programmatically. |
| **Verdict** | **GO WITH SCOPE REDUCTION** — 30–40 public-domain documents, one visual retriever, a thin evidence viewer, and ViDoRe V3 replacing DocVQA as the secondary benchmark. |

## B. Market and competitor assessment

| Existing work | What it does | Consequence |
|---|---|---|
| ColPali / ColQwen family (`colpali-engine`) | Late-interaction retrieval directly over page images. ColQwen2-v1.0 sits on Qwen2-VL-2B (Apache 2.0 base, MIT adapters), emits 128-dim multi-vectors, up to 768 image patches per page [F]. | **Reuse.** Training a visual retriever is out of scope. |
| ViDoRe V3 | Benchmark of ~26,000 pages across 10 professional domains with 3,099 human-verified queries in 6 languages; two datasets held out privately [F]. | Visual document retrieval is an established, benchmarked field. Claiming novelty for "retrieval over page images" would be false. |
| Docling | MIT document parser with layout, tables and a VLM pipeline; 2.95.0 was the newest release seen (21 May 2026) [F, secondary listing — check for newer]. Granite-Docling-258M is Apache 2.0 [F]. | Reuse for parsing; compare against PyMuPDF text extraction. |
| MinerU, marker | Capable parsers; reported as AGPL-3.0 and GPL-3.0 respectively — **UNVERIFIED**. | Avoid unless the licence is confirmed compatible with the repository's licence. |
| Hosted "chat with PDF" products and vendor RAG stacks | Upload-and-ask with citations. | The chat UI is a commodity. Do not spend time on it. |

**Portfolio gap:** not a new method. The defensible contribution is an honest, reproducible measurement on a self-curated technical corpus of *when* visual retrieval beats OCR/caption pipelines, at what storage and latency cost, with abstention and citation correctness measured rather than asserted.

## C. Dataset and benchmark audit

**Primary corpus — self-curated US federal technical documents [R].**
Works prepared by US federal employees as part of their duties are not subject to US copyright (17 U.S.C. §105) [F]. This is not blanket: NASA material co-produced with contractors or partners, DTIC holdings, and service-academy faculty works can be copyrighted [F]. So:

- Candidate publishers [R, each document individually audited]: FAA handbooks, NIST technical publications, USGS reports, US Army Corps of Engineers manuals, DOE handbooks, OSHA technical manual.
- Per document record: URL, publisher, title, version/date, rights note with the evidence for it, retrieval date, SHA-256.
- Exclude anything with a contractor copyright notice, third-party figures marked "used with permission", or an unclear author.
- A distribution statement ("approved for public release") is about release, not copyright [F]; it is not sufficient on its own.
- Size: 30–40 documents, roughly 2,000–4,000 pages [A].

**Secondary benchmark — ViDoRe V3 public English subset [R].** The authors state the public datasets are released under a commercially permissive licence and host them at `huggingface.co/vidore` [F]. The exact licence per dataset is **UNVERIFIED**: read each dataset card and pin its revision before use. It is suitable only as an external sanity check on the retrieval stack; a subset run is not a leaderboard result.

**DocVQA — demoted to optional [R].** The official page confirms 50K questions over 12K images, sourced from the UCSF Industry Documents Library, downloadable through the RRC portal, and **states no licence** [F]. Community mirrors disagree (MIT on one, Apache 2.0 cited elsewhere) and one warns that UCSF access conditions apply separately [F]. It is also single-page QA over industry documents, a poor match for multi-page technical retrieval. Use only if the portal terms are read and recorded.

**Custom gold set [R]:** 150 questions — 45 text, 30 table, 35 figure/diagram/chart, 15 multi-page, 25 unanswerable (including near-miss questions whose answer is absent but whose topic is present). Split 90 dev / 60 sealed holdout, stratified. Each row: question, answer, document, page(s), region box, modality, rationale, author. LLM drafts may be used as candidates only; every kept row is verified by a human against the page. With ~35 visual questions, a 95% interval on a proportion is roughly ±17 points [calculation: 1.96·√(0.25/35)], so only large differences will be claimable.

## D. Feasibility and resources

| Item | Low-cost path | Higher-resource path |
|---|---|---|
| Parsing, BM25, text embeddings | Laptop CPU [A] | — |
| Visual indexing (ColQwen2, 2B) | Free hosted notebook GPU, one-off batch job [A — quotas UNVERIFIED] | Rented GPU; RTX 4090 reported at $0.34–$0.89/hr on RunPod depending on tier [F, secondary and conflicting — check live] |
| Visual query encoding | CPU, slow but workable for an offline evaluation [A] | Small GPU |
| Answer generation | Gemini free tier (note: free-tier data is used to improve Google products [F], acceptable only because the corpus is public-domain) or a local VLM | Claude Haiku 5.5 at $0.10/$0.50 per MTok [F, list cached 2026-11-03]; Gemini 2.5 Flash-Lite at $0.10/$0.40 [F] |

**Index size estimate [calculation]:** one page ≈ 755 vectors × 128 dims × 4 bytes ≈ 0.39 MB at float32, so 3,000 pages ≈ 1.2 GB. Keeping only image-token vectors roughly halves this [F]. Quantisation is a later ablation.

**Generation cost estimate [A]:** 150 questions × 6 configurations × ~8K input tokens (including page images) ≈ 7M tokens — about $1 on the cheapest paid models, zero on a free tier.

**Riskiest unknown:** whether a 2B late-interaction model resolves small numbers in dense tables and fine labels on schematics. Proof of concept: 20 hand-picked hard pages, compare page-level against crop-level indexing before committing to the full index.

**Compatibility:** the ColQwen2 checkpoint requires `colpali-engine` newer than 0.3.4, and 0.3.13+ drops a query prefix the checkpoint was trained with [F]; pin the version and record it.

## E. Architecture

```
PDF ─> parser (Docling | PyMuPDF) ─> normaliser: stable doc/page/block IDs + page-space boxes
        ├─> text blocks ─> BM25 index + dense index
        ├─> tables ─> structured rows (kept as cells) + text rendering for retrieval
        └─> page images ─> visual multi-vector index        (baseline: VLM captions ─> text index)

query ─> [BM25 ‖ dense ‖ visual] ─> fusion (RRF) ─> rerank (optional) ─> evidence selector
      ─> sufficiency check ─> generator (structured output: answer + evidence IDs) ─> citation validator ─> answer + page crop
                          └─> abstain
```

| Component | Responsibility | Failure handling |
|---|---|---|
| Ingestion job | Parse, hash, record per-page status | Per-page failures surfaced in a manifest, never silent |
| Normaliser | IDs and coordinates stable across re-ingestion | Re-ingest is idempotent on the document hash |
| Indexes | Text (BM25 + dense), visual (multi-vector), caption baseline | Each queryable alone for per-modality evaluation |
| Fusion | Reciprocal-rank fusion; weights tuned on dev only | |
| Generator | Sees only selected evidence; must return evidence IDs | Schema-validated; one bounded retry |
| Citation validator | Every cited ID must exist in the retrieved set; else the claim is dropped or the answer abstains | Deterministic |
| Evidence viewer | Page image with highlighted box | Static page; no chat history |

**Entities:** Document, Page, Block (type, box, text), Table, Question, Run.
**Storage [R]:** Qdrant for multi-vector search (it supports late-interaction scoring — prior knowledge, re-verify version) plus files for metadata. PostgreSQL/pgvector **rejected for the MVP**: it does not natively do MaxSim multi-vector scoring, and there is no multi-user state to justify it.
**API:** `POST /query` → answer, citations (doc, page, box), abstained flag, timings; errors for empty index and model timeout. Single local user, no auth; say so in the README.
**Threat and data note:** documents are untrusted input — text inside a PDF can contain instructions aimed at the generator. Evidence is passed as delimited data, output is schema-constrained, and there are no tools to hijack. No user uploads in the public demo. Source PDFs are referenced by URL and hash rather than committed unless redistribution is confirmed.
**Observability:** per-stage latency, candidates per retriever, token counts, run ID.
**Deployment:** Docker Compose (API, Qdrant) on a laptop; the visual index is built offline and loaded.

## F. Scope and roadmap

**MVP:** ingestion of born-digital and scanned PDFs, three indexes plus caption baseline, fusion, cited generation with abstention, 150-question evaluation, minimal viewer.
**Non-goals:** chat memory, multi-tenant uploads, training retrievers, handwriting, video, agentic multi-hop planning.
**Optional:** reranker, crop-level visual index, index quantisation, ViDoRe V3 run.

| # | Milestone | Deliverable | Depends on | Acceptance | Effort |
|---|---|---|---|---|---|
| 1 | Corpus audit | Manifest with rights evidence | — | Every document has a recorded rights basis; rejects listed | S–M |
| 2 | Parser comparison | Docling vs PyMuPDF on 30 sampled pages | 1 | Table and reading-order error counts; scanned pages handled or flagged | M |
| 3 | Visual PoC | 20 hard pages, page vs crop | 1 | Go/no-go on the visual model; memory and time recorded | S |
| 4 | Gold set | 150 verified questions, holdout sealed | 1 | Guideline, provenance, modality labels | L |
| 5 | Retrieval experiments | Per-modality and fused runs (EvalForge run records) | 2–4 | ≥5 configurations compared on dev | M |
| 6 | Answering and abstention | Generator, validator, sufficiency check | 5 | Citation validity enforced in code; abstention measured | M |
| 7 | Holdout run and report | Results tables, error analysis | 6 | One holdout pass per reported configuration | S |

## G. Experimental plan

**Hypothesis:** on visual-evidence questions, direct page-image retrieval gives higher evidence-page recall than caption-only indexing; on text questions it gives no gain and costs more.

| Comparison | Metric |
|---|---|
| BM25 vs dense vs hybrid | Recall@k, MRR, nDCG@10 by modality |
| Hybrid vs hybrid + reranker | Same, plus latency |
| Caption-only vs page-image visual index | Evidence-page recall on visual questions |
| Text-only pipeline vs multimodal pipeline | Answer correctness on visual questions |
| Layout-aware chunks vs fixed-size chunks | Recall on table questions |
| Page-level vs crop-level visual index | Recall on small-detail questions |

- **Answer metrics:** exact/normalised match for numeric and short answers (deterministic); citation correctness (cited page is a gold page; region overlap where boxes exist); unsupported-claim rate on a human-read sample; abstention precision and recall on the unanswerable subset.
- **Judge policy:** deterministic metrics first. If an LLM judge is used for free-text correctness, calibrate on 50 human-labelled answers and report agreement.
- **Statistics:** paired bootstrap on per-question outcomes; report intervals; no claims on differences inside the interval.
- **Operations:** p50/p95 latency per stage with hardware and concurrency stated, index build time, storage, cost per query. No latency target is set until the baseline is measured.
- **Failure taxonomy:** parse loss, retrieval miss, wrong region of right page, fusion demotion, misread value, unsupported synthesis, false abstention, missed abstention.

## H. Risks and fallbacks

| Risk | Mitigation | Fallback |
|---|---|---|
| Rights mistakes in the corpus | Per-document audit with evidence | Shrink the corpus; publish only metadata and hashes |
| Visual model misses fine detail | PoC, crop-level index | Report the negative result; keep OCR + table path as primary |
| No free GPU for indexing | Batch once, cache embeddings | A few dollars of rented GPU [A] |
| Small gold set | Sealed holdout, intervals | Grow the visual subset first |
| Hallucinated citations | Validator rejects unknown IDs | Abstain |
| Scope creep into a product | Non-goals | — |

## I. Hiring-manager assessment

- **Demonstrates:** retrieval engineering across modalities, evaluation design, grounded generation.
- **Unimpressive if:** images are captioned and embedded as text with no visual baseline; ten hand-tried questions; citations that are not validated.
- **Hard questions:** Why late interaction rather than a single image vector? What does MaxSim cost in storage and how did you reduce it? Where did visual retrieval lose to BM25 and why? How do you decide to abstain, and what is the false-abstention cost? How do you know the holdout was not tuned on?
- **Evidence:** corpus manifest, gold set with regions, per-modality tables, failure gallery with page crops.
- **Claims needing experiments first:** any statement that multimodal retrieval "improves" anything.

## J. Recommendation

- **MVP:** 30–40 audited federal documents, text + table + page-image retrieval, caption baseline, cited answers with abstention.
- **Deferred:** reranker tuning, quantisation, DocVQA, UI polish.
- **Data:** self-curated corpus + 150-question gold set; ViDoRe V3 subset as an external check.
- **Architecture:** Docling + BM25 + small dense model + ColQwen2-class visual index in Qdrant, RRF fusion; rejected pgvector-only storage and caption-only "multimodal".
- **Primary metric:** evidence-page recall@5 on visual-evidence questions, page-image versus caption-only.
- **Main blocker:** gold-set annotation time, then GPU access for one indexing pass.
- **Why worth it:** it is the most demonstrable of the six and the comparison it makes is one most RAG portfolios skip.

## Sources

- [ColQwen2-v1.0 model card](https://huggingface.co/vidore/colqwen2-v1.0)
- [ViDoRe V3 paper](https://arxiv.org/html/2601.08620v2) · [HF paper page](https://huggingface.co/papers/2601.08620)
- [DocVQA official dataset page](https://site.docvqa.org/datasets/docvqa) · [pixparse DocVQA mirror card](https://huggingface.co/datasets/pixparse/docvqa-wds/blob/main/README.md)
- [Docling release listing](https://simple-repository.app.cern.ch/project/docling) · [Granite-Docling coverage](https://www.infoq.com/news/2025/10/granite-docling-ibm)
- [17 U.S.C. §105](https://www.law.cornell.edu/uscode/text/17/105) · [Wikimedia Commons: US copyright rules](https://commons.wikimedia.org/wiki/Commons:Copyright_rules_by_territory/United_States)
- [Gemini API pricing](https://aistudio.google.com/docs/pricing) · [RunPod pricing](https://www.runpod.io/gpu-cloud/pricing)

# Fieldnote: benchmark report

**Status: outline (2026-12-08).** Sections marked *pending* depend on runs not yet done. Results
already measured are recorded here so they are not lost. All dev and holdout numbers are from
EvalForge run records in `runs/` (not committed); run IDs are given for each.

## 1. Question and answer in brief

- Does retrieving page images directly beat indexing VLM captions of those pages, on questions
  whose answer lives in a figure or table? Yes at rank 1: on the holdout, page images beat
  captions on figure and table questions by 0.35 recall@1 [0.12, 0.54]; within the top 10 the
  two are close.
- Short answer so far: page-image retrieval (ColQwen2) is ahead of every text configuration on
  every question type, on dev and on the sealed holdout.

## 2. Corpus and gold set

- 32 public-domain technical documents (DOE, FAA, NASA, NIST, USGS), 4,739 pages; rights
  evidence per document in `docs/corpus_audit.md` and `CORPUS_MANIFEST.csv`.
- 150 questions drafted by the assistant from page images, each verified against the page by
  one person (Janaki Ram). Dev 90 (75 answerable), holdout 60 (50 answerable), stratified by
  type; holdout sealed 2026-12-06 (hash and access log in `data/gold/`).
- Per-type counts and how unanswerable questions were checked (regex over parsed text only, so
  figure-only content was not checked).

## 3. System

- Ingestion: PyMuPDF text blocks at 100 dpi; layout chunking (12,492 chunks).
- Indexes, each evaluable alone: BM25, dense (all-MiniLM-L6-v2), page image (ColQwen2,
  3.58 M vectors, local Qdrant), page captions (qwen2.5vl:7b), tables (PyMuPDF `find_tables`).
- Fusion: weighted RRF; optional cross-encoder rerank.
- Answering: evidence selection, one local generator, deterministic citation validator,
  abstention (section 5).
- One diagram and a table of model IDs, revisions and versions (reproducibility record).

## 4. Retrieval results

### 4.1 Text configurations (done)

Dev n=75 / holdout n=50, recall@1 / recall@5 / mrr@10:

| Config | Dev | Holdout |
|---|---|---|
| BM25 | .547 / .740 / .660 | .580 / .810 / .712 |
| Dense | .453 / .720 / .593 | .350 / .700 / .549 |
| Hybrid | .493 / .727 / .636 | .490 / .730 / .640 |
| Hybrid + rerank | .547 / .740 / .665 | .540 / .810 / .691 |

To add: per-type breakdown and paired intervals (plan 4.6).

### 4.2 Page-image retrieval (done)

Visual only: dev .807 / .973 / .919, holdout .840 / .980 / .950 (holdout recall@10 .99).
Equal-weight fusion with text retrievers lowers it (dev hybrid+visual .600 / .820 / .716).
Weakest type: multi-page (holdout recall@1 .50).

### 4.3 Table-only retrieval (done)

Table questions, recall@1: dev (n=18) table .72, BM25 .50, page image .83; holdout (n=12) table
.58, BM25 .67, page image .92. Table vs BM25: dev +0.22 [0.00, +0.44], holdout −0.08
[−0.42, +0.25], no reliable difference. Table vs page image, holdout: −0.33 [−0.58, −0.08].
Extraction covers 15 of 18 dev table pages. Runs 8fdf453a (dev), 7e6fe034 (holdout).

**Hand-check (plan 1.4):** 20 of the 471 extracted tables, seeded sample, checked against the
page by Janaki Ram (`data/tables/table_check.json`). Verdicts: 6 correct, 13 minor errors, 1
wrong. Error types ticked: header row wrong 8, cells merged 6, columns split 2, text garbled 2.
**9 of the 20 are front or back matter** (tables of contents, lists of figures, an acronym list,
a reference list) that `find_tables` reads as tables because of dot leaders and column layout.
Of the 11 data tables, 5 were correct, 5 had minor errors and 1 was wrong. Multi-level headers
and spanning cells are the usual failure: the grid flattens them.

### 4.4 Caption-only vs page image on visual questions (done)

One caption per page (qwen2.5vl:7b, prompt `page-v1`, max 600 tokens), embedded with the same
dense model as the text. Dev recall@1 / recall@10 by type (n: text 27, table 18, figure 21,
multi-page 9):

| Config | Text | Table | Figure | Multi-page | All (n=75) |
|---|---|---|---|---|---|
| Caption only | .19 / .52 | .78 / .89 | .48 / .81 | .33 / .56 | .43 / .69 |
| Hybrid (BM25 + dense) | .81 / .96 | .33 / .78 | .24 / .52 | .44 / .94 | .49 / .79 |
| Hybrid + caption | .52 / .96 | .50 / .89 | .38 / .67 | .39 / 1.00 | .46 / .87 |
| Page image | .89 / 1.00 | .83 / 1.00 | .81 / 1.00 | .50 / 1.00 | .81 / 1.00 |

Paired differences on visual questions (figure + table, n=39), 95% bootstrap CI:

| Comparison | recall@1 | recall@10 |
|---|---|---|
| Caption − page image | −0.21 [−0.41, 0.00] | −0.15 [−0.28, −0.05] |
| Caption − hybrid text | +0.33 [+0.13, +0.51] | +0.21 [+0.03, +0.38] |
| Hybrid + caption − hybrid | +0.15 [+0.03, +0.28] | +0.13 [+0.03, +0.23] |

- **Captions help text retrieval on visual questions** clearly, alone or fused.
- **Page images are still ahead of captions.** The gap is clear for recall@10. For recall@1 the
  interval reaches zero. Most of the gap is on figures (.48 vs .81 recall@1); on tables they are
  close (.78 vs .83).
- **Fusing captions with text costs on text questions** (recall@1 .81 → .52), so on all 75
  questions hybrid + caption is no better at rank 1 (−0.03 [−0.14, +0.07]) but better at rank 10
  (+0.07 [+0.01, +0.15]).

Runs ebfd123f (caption), 1e405b23 (hybrid + caption), commit 5b468bd, clean.

**Holdout, one pass each** (n: text 18, table 12, figure 14, multi-page 6), recall@1 / recall@10:

| Config | Text | Table | Figure | Multi-page | All (n=50) |
|---|---|---|---|---|---|
| Caption only | .50 / .83 | .58 / 1.00 | .57 / .93 | .17 / .67 | .50 / .88 |
| Hybrid (BM25 + dense) | .67 / 1.00 | .50 / .83 | .29 / .57 | .42 / 1.00 | .49 / .84 |
| Hybrid + caption | .72 / 1.00 | .58 / .92 | .36 / .71 | .25 / .83 | .53 / .88 |
| Page image | .83 / 1.00 | .92 / 1.00 | .93 / 1.00 | .50 / .92 | .84 / .99 |

Visual questions (figure + table, n=26), 95% bootstrap CI:

| Comparison | recall@1 | recall@10 |
|---|---|---|
| Caption − page image | −0.35 [−0.54, −0.12] | −0.04 [−0.12, 0.00] |
| Caption − hybrid text | +0.19 [−0.08, +0.46] | +0.27 [+0.12, +0.46] |
| Hybrid + caption − hybrid | +0.08 [−0.08, +0.23] | +0.12 [0.00, +0.23] |

- **The holdout confirms the main answer, more strongly at rank 1:** page images beat captions
  on visual questions (−0.35 recall@1, interval excludes zero). Within the top 10 captions
  nearly catch up (.96 vs 1.00), so captions find the right page but rank it lower.
- **Captions still help text retrieval** on visual questions within the top 10 (+0.27). At rank
  1 the holdout gain is smaller than on dev and the interval includes zero.
- The dev finding that fusing captions hurts text questions did not repeat (holdout text
  recall@1 .67 → .72 with captions); with 18 text questions, neither is reliable.

Runs fc051936 (caption), 1c435a49 (hybrid + caption), commit 6e276ac (marked dirty because of
the access log, see section 9).

### 4.5 Chunking strategy (done, dev only)

Layout chunking (headings start chunks, section path prepended, at most 1,200 characters;
12,492 chunks) against fixed windows (800 characters, 150 overlap; 16,197 chunks), same blocks.
Dev n=75, recall@1 / recall@5 / mrr@10, with the paired fixed − layout difference in mrr@10:

| Retriever | Layout | Fixed | Fixed − layout, mrr@10 [95% CI] |
|---|---|---|---|
| BM25 | .547 / .740 / .660 | .427 / .693 / .573 | −0.087 [−0.162, −0.014] |
| Dense | .453 / .720 / .593 | .353 / .633 / .518 | −0.075 [−0.156, +0.004] |
| Hybrid | .493 / .727 / .636 | .440 / .687 / .582 | −0.054 [−0.124, +0.018] |

Layout chunking is ahead on every retriever and metric; the difference is clear for BM25 and
borderline for the other two. The loss with fixed windows is mostly in ranking (recall@1 falls
more than recall@5) and on figure questions (recall@5 for dense .333 → .190), where a window
can separate a figure's caption from the text that names it. Fixed-chunk runs 004d8832,
a24b071d, 844eebc9 (commit 79bf2ec, clean). Not evaluated on the holdout: the choice of
chunking was made before the holdout was sealed, and this is a comparison, not a tuning step.

## 5. Answer quality (dev done; holdout pending)

**Setup:**
- Retrieval: page images (ColQwen2), top 10 pages.
- Generator: qwen2.5vl:7b (Ollama digest 5ced39dfa4ba), temperature 0, 8,192-token context,
  prompt `answer-v1`. The digest is missing from these two run records because of a trailing
  space in the model name; it was the only model installed.
- Two modes, same retrieved pages:
  - text: text and table chunks from those pages
  - multimodal: the same chunks plus the page images
- Abstention: the model's own "insufficient" flag. The retrieval-score threshold is off
  (`FIELDNOTE_MIN_TOP_SCORE` = 0), because it was never tuned.
- Citations are validated deterministically (section 3).

**Judging:** the automatic matcher is reliable only for bare numbers; it marked many correct
sentence answers wrong ("The total weight is 3,027 lb and the total moment/1,000 is 131.8"
against "3,027 lb and 131.8"). Every non-declined answer to the 75 answerable dev questions
(142 answers) was therefore judged by one reviewer (Janaki Ram) against the gold answer and
page: correct, partly correct or wrong. Blind: the two modes' answers were shown as A and B
in a seeded random order (`scripts/answer_review.py`; decisions and the A/B mapping in
`data/answers_review/answer_judgements.json`).

**Correctness** (share of answerable questions judged correct; a declined answer counts as
not correct), with the paired multimodal − text difference and 95% bootstrap CI:

| Questions | n | Text | Multimodal | Difference |
|---|---|---|---|---|
| All answerable | 75 | .67 | .85 | +0.19 [+0.08, +0.29] |
| Text | 27 | .93 | .93 | 0.00 [−0.11, +0.11] |
| Table | 18 | .67 | .94 | +0.28 [+0.11, +0.50] |
| Figure | 21 | .33 | .76 | +0.43 [+0.24, +0.62] |
| Multi-page | 9 | .67 | .67 | 0.00 [−0.44, +0.44] |
| Figure + table | 39 | .49 | .85 | +0.36 [+0.21, +0.51] |

Judgement counts: text 50 correct, 9 partly, 10 wrong, 6 declined; multimodal 64 correct,
5 partly, 4 wrong, 2 declined. Counting "partly" as half or as correct does not change the
conclusion (figure + table difference +0.32 and +0.28, both intervals above zero).

- **Seeing the page images is what answers visual questions.** On figure questions the
  text-only pipeline is right a third of the time; with the images, three quarters.
- **On text questions the images add nothing and cost nothing.**
- **Text-only failures (10 wrong):** the answer is in the figure or a table the text layer
  garbles, so the model declines, guesses from nearby text, or reads a broken formula or value
  (g012, g017, g019, g022, g026, g043, g045, g086).
- **Multimodal failures (4 wrong):** a misread exponent in an image (g014: 10^5 for 10^13), a
  wrong count of numbered steps (g047, wrong in both modes), the wrong instrument named
  (g053, wrong in both modes), and g029.

**Citations and abstention** (automatic):

| | Text | Multimodal |
|---|---|---|
| Answers citing at least one gold page | .87 | .90 |
| Share of cited pages that are gold pages | .67 | .74 |
| Unanswerable questions declined (recall, n=15) | .67 | .73 |
| Declines that were on unanswerable questions (precision) | .63 | .85 |
| Answerable questions declined | .08 | .03 |

- **The model invents answers to about a quarter of the unanswerable questions in both modes**
  (for example a best-rate-of-climb speed for a helicopter not in the corpus, g036; an
  O-360 power rating, g090). Citation validation does not catch these: the cited pages exist,
  they just do not contain the answer.
- **The numeric-support check flags 20% (text) and 27% (multimodal) of answers with numbers.**
  In multimodal mode many of these are numbers read from the image, which the text-only check
  cannot confirm; the check is a warning, not a verdict.

**Speed** (RTX 3070 Laptop, after the model is loaded): generation median 2.1 s (text) and
35 s (multimodal; 4k-token prompts with up to 3 page images). Retrieval and generation were
run in two phases so the retrieval model and the generator never share the GPU; in the
multimodal run the evaluation process still held some GPU memory, which slowed image
processing (about 160 tokens/s against 770 measured alone).

Runs `answers_search_visual_text_dev_20261208T165552`,
`answers_search_visual_multimodal_dev_20261208T175154` (commit b63f396, clean).

## 6. Cost, latency and storage

- Hardware: Windows 11 laptop, RTX 3070 Laptop (8 GB). Visual search about 2.1–4.5 s per
  query (local Qdrant brute force on CPU; GPU encoding).
- Captioning: 3–4 s per page on the 3070 with the vision encoder on the GPU, 4,739 pages; $0
  (local model). When Ollama loads the model with too little free VRAM it runs the vision
  encoder on the CPU, and image processing goes from about 1.2 s to about 21 s per page.
- Storage per index. *(pending)* Per-query token counts and a dated price comparison. *(pending)*

## 7. Failure gallery *(pending)*

Worked examples with page images: retrieval misses (multi-page, tables never extracted),
wrong citations, wrong abstentions.

## 8. Deviations from the plan

- **Generator:** a local open model (qwen2.5vl:7b, Ollama digest 5ced39dfa4ba) for captions and
  answers. Free hosted tiers were not usable in December 2026 (Mistral's free API ended; Gemini's
  free tier allows tens to hundreds of requests a day).
- **Captions are per page, not per figure crop.** PyMuPDF reports vector drawings as nothing and
  page fragments as about 185k "figures"; 30 of 57 dev figure, table and multi-page evidence
  pages had no detected figure. Whole-page prompt `page-v1` (`answer/prompt.py`); with the crop
  prompt the model copied the page text. All 4,739 pages captioned, so coverage is complete.
- **PyMuPDF, not Docling, is the parser** (`docs/parser_comparison.md`): on 30 judged pages
  Docling had the better reading order on all 8 table pages and read scans better, but dropped
  the text inside figures on all 8 figure pages and ran about 26 times slower (7.1 s vs 0.27 s
  per page on CPU).
- **Tables come from PyMuPDF `find_tables`, not Docling,** written to a separate file so the
  text indexes (already evaluated on the holdout) are unchanged; a rerun of dev BM25 matched
  every ranking.
- **No OCR step.** 195 pages have almost no text layer (183 blank, 5 covers, 7 image-only
  charts such as the DOE Mollier diagram); only page-image retrieval and captions can find
  those 7. One document, USGS TWRI 3-A13 (1983), is a scan that arrived with its own OCR text
  layer, and that layer is noisy ("TEC14NIQUF9 OF WATFR-REF¬)URCES"); the text indexes use it
  as is. Scanned input is therefore handled by flagging and by the image-based indexes, not by
  re-running OCR.

## 9. Limitations

- One author drafted every question and one person verified them.
- The table index includes front-matter lists that look like tables (9 of 20 sampled).
- Small type subsets: 18 dev and 12 holdout table questions; intervals are wide.
- Caption quality: a 30-page seeded sample was marked accurate by one reviewer; in the
  benchmark, table values were summarised rather than transcribed and long charts were cut at
  600 tokens.
- Holdout retrieval records up to commit 8ac6471 are marked dirty: the runner wrote the access
  log before recording the git state (fixed in later code: the state is captured first).
  Earlier records have commit "unknown".
- The hash proves the holdout was not edited, not that nobody read it; the holdout file and
  its drafts are committed in plain text (see `docs/threat_model.md`, T5).

## 10. Still to produce (plan checklist)

| Item | State |
|---|---|
| Caption index, caption-only and hybrid+caption runs | done on dev (section 4.4) |
| Caption vs page-image comparison with intervals | done (section 4.4) |
| Answer generation, citation validation, abstention evaluation | dev done (section 5); holdout pending |
| Chunking comparison | done (section 4.5) |
| `parser_comparison.md` (plan 1.5; Docling vs PyMuPDF on 30 pages) | done: PyMuPDF kept |
| 20 extracted tables checked by hand (plan 1.4) | done (section 4.3) |
| `threat_model.md` | done; end-to-end injection test with the real model pending |
| Storage footprint, per-stage latency, cost table | partial |
| Failure gallery | not started |
| `notebooks/visual_index_job.ipynb` | not started |
| README status | out of date |

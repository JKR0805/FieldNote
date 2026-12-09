# Fieldnote: benchmark report

**Status: draft (2026-12-09).** Sections marked *pending* depend on runs I haven't done yet. I
record each result here as soon as I measure it so it isn't lost. All dev and holdout numbers are from EvalForge run records in `runs/` (not
committed); I give the run ID for each.

## 1. Question and answer in brief

- Does retrieving page images directly beat indexing VLM captions of those pages, on questions
  whose answer lives in a figure or table? Yes at rank 1: on the holdout, page images beat
  captions on figure and table questions by 0.35 recall@1 [0.12, 0.54]; within the top 10 the
  two are close.
- Page-image retrieval (ColQwen2) is ahead of every text configuration on every question type,
  on dev and on the sealed holdout.
- Giving the generator the page images, not just the pages' text, raises answer correctness (as I
  judged it) on the holdout from .68 to .86 (+0.18 [+0.04, +0.32]); on figure questions from
  .64 to 1.00. The weakness that remains is answering unanswerable questions instead of
  declining (4 to 6 of 10 on the holdout).

## 2. Corpus and gold set

- 32 public-domain technical documents (DOE, FAA, NASA, NIST, USGS), 4,739 pages; rights
  evidence per document in `docs/corpus_audit.md` and `CORPUS_MANIFEST.csv`.
- 150 questions that an AI assistant (Claude) drafted from page images and that I checked
  against the page myself. Dev 90 (75 answerable), holdout 60 (50 answerable), stratified by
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

**Hand-check (plan 1.4):** I checked 20 of the 471 extracted tables (seeded sample) against the
page (`data/tables/table_check.json`). Results: 6 correct, 13 minor errors, 1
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
a24b071d, 844eebc9 (commit 79bf2ec, clean). I did not evaluate this on the holdout: I chose
the chunking before sealing the holdout, and this is a comparison, not a tuning step.

## 5. Answer quality

**Setup:**
- Retrieval: page images (ColQwen2), top 10 pages.
- Generator: qwen2.5vl:7b (Ollama digest 5ced39dfa4ba), temperature 0, 8,192-token context,
  prompt `answer-v1`. The digest is missing from these two run records because of a trailing
  space in the model name; it was the only model installed.
- Two modes, same retrieved pages:
  - text: text and table chunks from those pages
  - multimodal: the same chunks plus the page images
- Abstention: the model's own "insufficient" flag. The retrieval-score threshold is off
  (`FIELDNOTE_MIN_TOP_SCORE` = 0), because I never tuned it.
- Citations are validated deterministically (section 3).

**Judging:** the automatic matcher is reliable only for bare numbers; it marked many correct
sentence answers wrong ("The total weight is 3,027 lb and the total moment/1,000 is 131.8"
against "3,027 lb and 131.8"). So I judged every non-declined answer to the 75 answerable dev
questions (142 answers) myself against the gold answer and page: correct, partly correct
or wrong. Blind: I saw the two modes' answers as A and B in a seeded random
order (`scripts/answer_review.py`; decisions and the A/B mapping in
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
- **The numeric-support check flags 20% (text) and 27% (multimodal) of answers with numbers**
  (rates from the matcher before b4d4937, which split numbers like 1,882.5 in two).
  In multimodal mode many of these are numbers read from the image, which the text-only check
  cannot confirm; the check is a warning, not a judgement.

**Speed** (RTX 3070 Laptop, after the model is loaded): generation median 2.1 s (text) and
35 s (multimodal; 4k-token prompts with up to 3 page images). I ran retrieval and generation
in two phases so the retrieval model and the generator never share the GPU; in the
multimodal run the evaluation process still held some GPU memory, which slowed image
processing (about 160 tokens/s against 770 measured alone).

Runs `answers_search_visual_text_dev_20261208T165552`,
`answers_search_visual_multimodal_dev_20261208T175154` (commit b63f396, clean).

### 5.1 Holdout

One pass per mode on the sealed holdout (60 questions, 50 answerable), same setup as dev, run
2026-12-09 at commit 30f314b. I judged the 97 non-declined answers blind, as on dev
(`data/answers_review/holdout_answer_judgements.json`); scores from
`scripts/score_judgements.py`, which reproduces the dev table above exactly.

| Questions | n | Text | Multimodal | Difference |
|---|---|---|---|---|
| All answerable | 50 | .68 | .86 | +0.18 [+0.04, +0.32] |
| Text | 18 | .83 | .89 | +0.06 [−0.11, +0.22] |
| Table | 12 | .58 | .75 | +0.17 [−0.25, +0.58] |
| Figure | 14 | .64 | 1.00 | +0.36 [+0.14, +0.64] |
| Multi-page | 6 | .50 | .67 | +0.17 [0.00, +0.50] |
| Figure + table | 26 | .62 | .88 | +0.27 [+0.04, +0.50] |

Judgement counts: text 34 correct, 7 partly, 6 wrong, 3 declined; multimodal 43 correct, 5
partly, 2 wrong, 0 declined. Counting "partly" as half or as correct: overall difference +0.16
and +0.14, figure + table +0.27 both times; all intervals above zero.

- **The dev result holds on the holdout.** The overall gain (+0.18 against +0.19 on dev) and the
  figure gain are both clearly above zero. The table gain alone is not (n=12); multimodal got
  two table questions wrong that text got right (h007, h028), both by reading the wrong row or
  the neighbouring page.
- **Text-only failures (6 wrong):** values read from a garbled table (h006 9.4 for 9.0 kV,
  h025, h048 with density and resistivity swapped) and figure labels the text layer lacks
  (h012, h034), plus a non-answer (h008).

| | Text | Multimodal |
|---|---|---|
| Answers citing at least one gold page | .91 | .92 |
| Share of cited pages that are gold pages | .71 | .69 |
| Unanswerable questions declined (recall, n=10) | .40 | .60 |
| Declines that were on unanswerable questions (precision) | .57 | 1.00 |
| Answerable questions declined | .06 | .00 |

- **Unanswerable questions are the weak point, worse than on dev.** Text mode answered 6 of 10,
  multimodal 4 of 10: a Bell 206 gross weight and a Curie temperature that the corpus does not
  give, a Challenger "root cause" taken from an icing accident on the cited page, and in both
  modes a Beechcraft Bonanza empty weight of 14,729 lb (the loaded weight of a commuter-category
  aircraft in a worked example in the weight and balance handbook). All ten holdout
  unanswerable questions ask for a real-world fact next to a corpus topic (aircraft types,
  materials, reactor and spaceflight accidents), the hardest case for a model that is shown a
  related page.

Runs `answers_search_visual_text_holdout_20261209T122912` (clean),
`answers_search_visual_multimodal_holdout_20261209T130634` (marked dirty: the only uncommitted
change at start was the text pass's new line in `data/gold/holdout_access.log`). Holdout
access log entries `answers/search_visual/text` and `answers/search_visual/multimodal`.

## 6. Cost, latency and storage

- Hardware: Windows 11 laptop, RTX 3070 Laptop (8 GB). Visual search about 2.1–4.5 s per
  query (local Qdrant brute force on CPU; GPU encoding).
- Captioning: 3–4 s per page on the 3070 with the vision encoder on the GPU, 4,739 pages; $0
  (local model). When Ollama loads the model with too little free VRAM it runs the vision
  encoder on the CPU, and image processing goes from about 1.2 s to about 21 s per page.

**Storage** (measured 2026-12-09, on disk):

| Item | Size |
|---|---|
| Source PDFs (32) | 721 MB |
| Page images, 100 dpi PNG (4,739) | 883 MB |
| Parsed text, tables (`data/parsed`) | 133 MB |
| BM25, layout chunks / fixed chunks | 27 MB / 31 MB |
| Dense text vectors (Qdrant), layout / fixed | 50 MB / 65 MB |
| Table BM25 | 1.6 MB |
| Page captions, text / dense vectors | 3 MB / 19 MB |
| Page-image vectors (ColQwen2, 3.58 M x 128, Qdrant) | 3.9 GB |
| Exported ColQwen2 vectors before loading (`data/vectors`) | 1.8 GB |

The page-image index is about 20 times the size of all text, table and caption indexes together
(about 200 MB), or about 0.8 MB per page. Captions give a page-level index of 19 MB but lose 0.35 recall@1 on figure and table
questions (section 4.4).

**Latency per query** (median / 90th percentile, from the answer run records; search config
`search_visual`, page-image retrieval):

| Run | Search | Generate | Input tokens (median / max) | Output tokens (median) |
|---|---|---|---|---|
| Dev, text evidence | 3.9 / 5.0 s | 2.1 / 3.3 s | 2,410 / 5,156 | 40 |
| Dev, page images | 3.1 / 4.2 s | 35.3 / 40.5 s | 3,993 / 6,639 | 44 |
| Holdout, text evidence | 2.2 / 3.6 s | 2.2 / 3.1 s | 2,487 / 3,418 | 45 |

Search time is ColQwen2 query encoding on the GPU plus brute-force MaxSim in local Qdrant on the
CPU. The 35 s for page-image generation is an artefact of this eval on an 8 GB GPU: the
retrieval process keeps about 350 MB of GPU memory after freeing ColQwen2, so Ollama puts part
of the model on the CPU. Measured on its own (context test, 2026-12-08), a three-image prompt
takes about 6 s. The local model costs $0 per query beyond electricity.

**Hosted price comparison** (list prices I read on 2026-12-09 from the providers' pricing pages;
Claude prices from Anthropic's model table of 2026-11-03; standard tier, no batch or cache
discounts). Token assumptions, rounded up from the measurements above:
- text-mode answer: 2,500 input, 50 output tokens
- page-image answer: 6,000 input (about 2,500 text plus three page images at about 1,200
  tokens each; image token counts differ by provider, and qwen2.5vl counted fewer), 50 output
- page caption: 1,300 input (one page image plus the prompt), 100 output (median caption
  380 characters)

| Model | $ per 1M in / out | 1,000 text answers | 1,000 page-image answers | Caption 4,739 pages | This project's answer evals (150 questions x 2 modes) |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | 0.10 / 0.50 | $0.28 | $0.62 | $0.85 | $0.14 |
| GPT-6 Luna | 0.10 / 0.50 | $0.28 | $0.62 | $0.85 | $0.14 |
| Mistral Small 4 | 0.15 / 0.60 | $0.41 | $0.93 | $1.21 | $0.20 |
| Gemini 3.5 Flash-Lite | 0.30 / 2.50 | $0.88 | $1.93 | $3.03 | $0.42 |
| Gemini 3.8 Flash (price from 2027-01-01) | 1.50 / 7.50 | $4.12 | $9.38 | $12.80 | $2.02 |
| Claude Sonnet 5.5 | 2.00 / 10.00 | $5.50 | $12.50 | $17.06 | $2.70 |
| GPT-6.2 Sol | 2.00 / 10.00 | $5.50 | $12.50 | $17.06 | $2.70 |

- **At small-model prices the whole project costs under $2 in API fees** (captions plus all
  answer evals); at mid-tier prices about $20. I chose the local generator because free
  tiers had ended or were too small (section 8), not because hosted inference is expensive
  at this scale.
- These are costs only. I did not run any of these hosted models on the gold set, so the
  table says nothing about their answer quality; I could not confirm on their pricing pages
  whether GPT-6 Luna and Mistral Small 4 accept images.
- Gemini 3.8 Flash is at an introductory $0.75 / $3.75 until 2026-12-31 (half the prices
  shown).

## 7. Failure gallery

Worked examples from the dev answer runs, page-image retrieval. Pages are cited as
`doc_id p.N`; the page images are in `data/pages/<doc_id>/<NNNN>.png` (not committed). "Rank"
is the gold page's position in the fused retrieval list.

**Where failures come from.** Of the 75 answerable dev questions, the gold page was in the top 3
retrieved pages for 71. Every wrong multimodal answer had its gold page in the top 3, so in
this system the remaining errors are reading and grounding errors, not retrieval misses.

**A. The answer is in a figure; the text layer has nothing to read (text mode).**

| | |
|---|---|
| g017, `doe-hdbk-1014-v1` p.196, rank 1 | Q: equation next to the parabola on the left-hand graph. Gold: y = x^2 - 4. Text mode: "a quadratic equation ... s = at^2 + bt + c". The equation is drawn, not in the text layer; the model generalises from nearby text. Multimodal: correct. |
| g045, `faa-h-8083-21` p.61, rank 1 | Q: which lateral CG is plotted against which longitudinal CG. Gold: −1.6 against 93.8. Text mode restates the question: "The lateral CG value is plotted against the longitudinal CG value." Multimodal: correct. |

**B. Right page retrieved, wrong page used (both modes).**

| | |
|---|---|
| g043, `faa-weight-balance` p.53, rank 1 | Q: total weight and moment in the loading schedule. Gold: 3,027 lb and 131.8. Text mode cites p.75 (rank 3) and gives that page's airliner totals: 105,500 lb and 98,837.0. Multimodal: correct. |
| g047, `faa-powered-parachute` p.60, rank 2 | Q: numbered walk-around steps for the cart and the wing. Gold: 8 and 11. Multimodal cites p.69 (rank 1, a different checklist) and answers 7 and 8. Text mode also wrong. |
| g053, `faa-h-8083-21` p.126, rank 1 | Q: which instrument carries the "Primary Pitch" label in the steady-climb photo. Gold: the airspeed indicator. Multimodal cites a similar page in another handbook (`faa-instrument-flying` p.176, rank 2) and answers "The Primary Pitch instrument". |

**C. Misreading the image (multimodal).**

| | |
|---|---|
| g014, `doe-hdbk-1012-v2` p.68, rank 1 | Q: peak neutron flux in the core-flux plot. Gold: about 8 × 10^13 n/cm²·s. Answer: 8 × 10^5; the axis exponent was misread. |
| g029, `doe-hdbk-1017-v2` p.75–76, ranks 1 and 3 | Q: cadmium's absorption cross-section and its share in the Ag-In-Cd alloy. Gold: 2,450 barns; 5%. Answer: a list of five control-rod poisons, which is on the page but does not answer either part. |
| g012, `nasa-hdbk-4007` p.47, rank 1 (text mode) | Q: maximum field for a hemisphere on a plate. Gold: 3V/a. Text mode: V/r. The formula is in a table the parser flattens. Multimodal: correct. |

**D. Invented answers to unanswerable questions (both modes).** The cited pages exist and are on
the topic, so citation validation passes.

| | |
|---|---|
| g036 | Q: best rate-of-climb speed of the Robinson R44 (not in the corpus). Answer: "VY, which provides the most altitude gain", citing a generic helicopter handbook page. |
| g039 | Q: licensed empty weight of a Cessna 172 in the handbook (the handbook has none). Answer: the empty weight of a Cessna 182L, 1,883.38 lb: it substitutes a nearby aircraft. |
| g090 | Q: rated horsepower of the Lycoming O-360. Answer: "up to 115 hp at 2,800 rpm", the rating of the Lycoming O-233 described on the cited page (`faa-amt-powerplant` p.448). |

**E. Wrong decline caused by retrieval depth.** g046 (RNAV approach chart, `figure`): gold page
at rank 5, outside the 3 images the multimodal prompt receives; both modes declined. g005 and
g044 had their gold page at ranks 7 and 9, and both modes still answered correctly from other
retrieved pages with the same information.

**F. Holdout: the same patterns.** On the holdout the gold page was in the top 2 for every wrong
answer, so again retrieval was not the cause.

| | |
|---|---|
| h048, `nasa-hdbk-4007` p.121, text | Q: density and resistivity of magnesium in the conductor table. Gold: 1.74 g/cm³ and 4.6 µΩ·cm. Text mode swaps the two values: the flattened table loses which number belongs to which column. Multimodal: correct. |
| h034, `doe-hdbk-1017-v2` p.100, text | Q: the three curves in the irradiation-effects figure. Gold: unirradiated, medium fluence, high fluence. Text mode names three properties from the surrounding text (yield strength, tensile strength, ductility). Multimodal: correct. |
| h007, `nasa-hdbk-4002b` p.88, multimodal | Q: which ESD source has the longest pulse width, and its energy. Gold: paint on high-gain antenna, 150 mJ (2,400 ns). Multimodal picks a row with 600 ns and 35.6 mJ, also citing the previous page. Text mode: correct. |
| h017, unanswerable, both modes | Q: empty weight of a Beechcraft Bonanza. Both answer 14,729 lb, the loaded weight of a commuter-category aircraft in a worked example (`faa-weight-balance` p.89–90). |
| h037, unanswerable, text | Q: root cause of the Challenger accident "according to the handbook". Text mode answers with the cause of an icing accident described on the cited page of the instrument flying handbook. |

**What would fix what:**
- A and C: page images (A) and a stronger vision model or higher-resolution crops (C).
- B: one page per evidence block with its rank shown, or a re-read step that checks the cited
  page against the question.
- D: a support check that compares the answer's entity (aircraft, engine model) with the
  question's; the current numeric check only looks for the numbers.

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
- **No set of scanned documents (decided 2026-12-09).** My plan asks for at least five
  scanned documents; the corpus has none that is image-only (`docs/corpus_audit.md`). The
  closest are the 195 pages with almost no text layer and the one scan with a noisy OCR
  layer above. I recorded the gap rather than filling it, because adding documents now
  would change a corpus whose gold set and holdout are already sealed. What this leaves untested:
  - Covered: the ingestion code path for image-only pages. It flags them (`is_scanned`),
    renders them, and keeps them for page-image and caption retrieval; unit tests run it on a
    synthetic image-only PDF (`tests/test_ingest_pipeline.py`, `tests/test_captions.py`).
  - Not covered: retrieval and answer quality on whole scanned documents. The text indexes
    would find nothing on them without OCR, so results there would rest entirely on page-image
    retrieval; the 7 image-only chart pages suggest that works, but 7 pages is not a
    measurement.

## 9. Limitations

- One AI assistant (Claude) drafted every question and I verified them.
- The table index includes front-matter lists that look like tables (9 of 20 sampled).
- Small type subsets: 18 dev and 12 holdout table questions; intervals are wide.
- Caption quality: I marked a 30-page seeded sample accurate, as the only reviewer; in the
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
| Caption index, caption-only and hybrid+caption runs | done on dev and holdout (section 4.4) |
| Caption vs page-image comparison with intervals | done (section 4.4) |
| Answer generation, citation validation, abstention evaluation | done, dev and holdout (section 5) |
| Chunking comparison | done (section 4.5) |
| `parser_comparison.md` (plan 1.5; Docling vs PyMuPDF on 30 pages) | done: PyMuPDF kept |
| 20 extracted tables checked by hand (plan 1.4) | done (section 4.3) |
| `threat_model.md` | done, including the end-to-end injection test and two opt-in mitigations (guard, verifier) measured; neither stops attacks written as document content |
| Storage footprint, per-stage latency, cost table | done (section 6) |
| Failure gallery | done (section 7) |
| `notebooks/visual_index_job.ipynb` | written (BUILD_SPEC section 10); input archive and loading dry-run checked locally; not run on a hosted GPU (the real export ran on the local 3070) |
| README status | updated 2026-12-09 |
| At least five scanned documents (plan) | not met; recorded as a deviation (section 8) |
| Publisher reuse-policy quotes as `rights_evidence` | done for DOE, NASA, NIST (22 of 32 documents, 2026-12-09); FAA and USGS pages refused automated fetching, so their 10 documents are still open (`docs/corpus_audit.md`) |

# Phase 2: visual retrieval proof of concept

Script: `scripts/visual_poc.py`. Raw results: `data/poc/results.json`. Questions: `data/poc/questions.jsonl`.

## Setup
- Model: `vidore/colqwen2-v1.0` via `colpali-engine==0.3.12`, bf16, RTX 3070 Laptop 8 GB.
- Pool: 120 pages = 20 hand-picked hard pages (10 table pages and 10 figure pages, 13 of them from the earlier scan) + 100 seeded random distractor pages from the 32 accepted documents.
- 40 questions, 2 per hard page. The gold page is the only gold label. **Questions and answers were written by the assistant after viewing the pages. They are not human-verified.**
- Variants: whole page at 100 dpi, whole page at 150 dpi, 2x2 overlapping tiles at 150 dpi (page score = max over its tiles). Baseline: BM25 over the PDF text layer.

## Results (recall of the gold page, 40 questions)

| Variant | R@1 | R@5 | R@10 | s/page | vectors/page | fp32 MB (120 pages) |
|---|---|---|---|---|---|---|
| whole 100 dpi | 0.950 | 0.975 | 1.000 | 0.64 | 755 | 46 |
| whole 150 dpi | 0.950 | 1.000 | 1.000 | 0.67 | 755 | 46 |
| tiles 2x2 150 dpi | 0.950 | 1.000 | 1.000 | 2.96 | 3021 | 186 |
| BM25 text layer | 0.925 | 0.975 | 0.975 | n/a | n/a | n/a |

By modality, R@5 is 1.0 for tables on every variant. For figures it is 0.95 (whole 100 dpi and BM25) and 1.0 (whole 150 dpi and tiles). Peak GPU memory is 4.7 GB (whole) and 4.9 GB (tiles). Misses beyond rank 1 are p21 and p22 (IAP chart pages: ranks 2 to 8 visually; 4 and 13 for BM25).

## Findings
1. **Go by the IMPLEMENTATION_PLAN 2.3 bar.** The gold page is in the top 5 for 97.5% to 100% of questions, which is a clear majority.
2. **DPI does not matter for whole pages.** 100 and 150 dpi give the same 755 vectors per page because the processor resizes to a fixed patch budget. Use 100 dpi (cheaper to render and store) for the full index.
3. **Tiling does not pay off here.** Same R@1 as whole page at 4x the vectors and 4.6x the encode time. Keep whole-page units. Revisit tiles only for failures found on the real gold set.
4. **The PoC is weak at discriminating visual from text.** BM25 is within about 2 points of the visual variants. The cause is the test design: the pool is only 120 pages, and my questions reuse caption and label words that exist in the text layer. This result shows that visual retrieval works. It does **not** show that it beats text retrieval. The real gold set needs questions that avoid caption wording, and it needs the full 4,739-page pool.
5. Throughput: about 0.65 s per page, so the full 4,739 pages take about 52 minutes. Whole-page vectors are about 755 x 128 x 4 B, or 0.39 MB per page, so about 1.8 GB in fp32 for the full corpus.

## Engineering notes
- `ColQwenEncoder` now keeps only real (unpadded) token vectors, using the attention mask.
- transformers 4.53.3 fails to load the ColQwen2 processor from a hub id (`TypeError` on chat templates). The encoder loads the processor from a local `snapshot_download` instead.

## Decision
Go. Run the full visual indexing job with whole-page units at 100 dpi, as long as the review of this result is positive. Treat the visual-vs-text comparison as unproven until the gold set exists.

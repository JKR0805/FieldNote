# Parser comparison: PyMuPDF vs Docling (plan task 1.5)

**Decision: I'm keeping PyMuPDF as the default parser.** Docling reads tables and scanned pages
better, but it drops all text printed inside figures, which the figure questions depend on, and
it is about 26 times slower on my machine. Its strengths are partly covered by other parts of the
system: page-image retrieval and page captions for tables and scans, and the table index.

## Method

- **Pages:** 30, seeded sample (seed 0):
  - 8 dev table evidence pages
  - 8 dev figure evidence pages
  - 8 random text pages
  - 4 pages of the scanned USGS TWRI 3-A13
  - 2 image-only chart pages

  Dev pages only; I did not read the holdout. Script: `scripts/parser_compare.py`. The sample
  list is in `data/parser_cmp_record/sample.json`.
- **Parsers:**
  - PyMuPDF text blocks (`ingest/parse_pymupdf.py`), plus PyMuPDF `find_tables`
    (`ingest/tables_pymupdf.py`).
  - Docling 2.157.0 with its default pipeline (layout model, TableFormer, RapidOCR), run on
    CPU in a separate environment, because installing it in the main environment would have
    downgraded typer.
- **Unit:** I converted each page as a one-page PDF.
- **Judgement:** for each page, I compared both outputs with the page image on three
  questions:
  - reading order
  - tables
  - missing or garbled text

  I marked each one PyMuPDF better, Docling better, about the same, or not applicable. My
  decisions are in `data/parser_cmp_record/parser_comparison.json`.

## Speed

Measured on my RTX 3070 Laptop machine, with both parsers on CPU:

| | Per page (median) | Whole corpus, 4,739 pages (estimate) |
|---|---|---|
| PyMuPDF text | 0.27 s | about 20 min |
| PyMuPDF `find_tables` | 1.2 s | about 1.5 h |
| Docling | 7.1 s, plus 45 s model loading on the first page | about 9–10 h |

## Judgements

| Question | PyMuPDF better | Docling better | Same | N/A |
|---|---|---|---|---|
| Reading order | 1 | 11 | 16 | 2 |
| Tables | 0 | 5 | 10 | 15 |
| Missing or garbled text | 13 | 5 | 12 | 0 |

By page group:

- **Table pages (8):**
  - Docling has the better reading order on all 8. PyMuPDF splits multi-line header cells into
    separate lines, and on two-list tables it alternates between the columns, so the reader
    cannot tell which list an item belongs to (DOE 1017 v2 p. 99).
  - Tables: Docling better on 2, the same on 6. Of the two dev table pages where `find_tables`
    found nothing, I judged Docling's table better on DOE 1017 v2 p. 99 and about the same
    on DOE 1011 v1 p. 114.
- **Figure pages (8):**
  - PyMuPDF was better on missing text on all 8. Docling replaces each figure with an image
    placeholder and keeps only the caption. Labels, part names, altitudes and axis values
    printed inside the diagrams are lost.
- **Random pages (8):**
  - Mostly the same. On missing text PyMuPDF was better on 4: Docling dropped formulas on
    2 pages and figure text on 1.
  - On one page Docling turned an index-like list into a table that is not on the page, so
    PyMuPDF was better on reading order there.
- **Scanned USGS pages (4):**
  - Docling was better on missing text on 3. Its own OCR is cleaner than the poor OCR layer
    that came with the PDF ("TEC14NIQUF9 OF WATFR-REF¬)URCES").
  - Docling was also better on both tables on these pages.
- **Image-only charts (2):**
  - Docling's OCR recovers 30–41 characters (a few axis labels). PyMuPDF recovers nothing.
    Neither extracts the chart's content.

## Why I'm keeping PyMuPDF

1. **Figure questions need the text inside figures.** 21 of 75 answerable dev questions are
   figure questions, and Docling loses that text on every figure page in the sample.
2. **Docling's gains are partly covered elsewhere:**
   - page-image retrieval, the strongest configuration on every question type, including
     tables and scans
   - page captions
   - the separate table index
3. **Cost and validity.**
   - Re-parsing the corpus with Docling would take about 9–10 hours on CPU.
   - It would change every text chunk, so the BM25, dense and hybrid results already measured
     on the sealed holdout would no longer describe the system.

**Not tried yet:** a hybrid that keeps PyMuPDF text and adds Docling tables and OCR only for
table pages and scanned pages. That is my obvious next step if text-only retrieval on tables
or scans needs to improve.

## Limitations

- One reviewer: me.
- 30 pages.
- Only 4 scanned pages, all from one document.
- I ran Docling with default settings. I did not enable its picture-description and formula
  options, which might recover some of the figure and formula text.

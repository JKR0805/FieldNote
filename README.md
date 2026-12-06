# Fieldnote

Multimodal technical knowledge assistant: layout-aware ingestion, BM25 / dense / visual
(ColQwen2) / caption retrieval, page-level fusion, cited answers with abstention.
See PLAN.md, IMPLEMENTATION_PLAN.md and BUILD_SPEC.md.

**Status:** code for BUILD_SPEC steps 1-9 is written and unit-tested with fakes (no network,
GPU or model downloads). Nothing has been run against real documents or models.

**Not done**
- `eval/retrieval_eval.py`: needs the `evalforge` package (not built yet).
- `CORPUS_MANIFEST.csv` has only a header: each document needs a human rights audit.
- Gold set (`data/gold/questions_dev.jsonl`) is empty; holdout hash not created.
- Docling parser, ColQwen2 encoder, sentence-transformers, litellm paths are untested here.

**Local use:** single user, no authentication, API bound to 127.0.0.1.

    py -3.11 -m venv .venv && .venv/Scripts/pip install -e .[dev]
    pytest && ruff check . && mypy

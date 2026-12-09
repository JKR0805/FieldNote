# Fieldnote

Multimodal technical knowledge assistant: layout-aware ingestion, BM25 / dense / visual
(ColQwen2) / caption / table retrieval, page-level fusion, cited answers with abstention.
See PLAN.md, IMPLEMENTATION_PLAN.md and BUILD_SPEC.md; results are in `docs/report.md`.

**Status (2026-12-09):** built and run end to end on a 32-document, 4,739-page public-domain
corpus, with a 150-question human-verified gold set (90 dev, 60 sealed holdout).

- Retrieval: page-image retrieval (ColQwen2) beats every text configuration and the
  caption index on dev and holdout (report section 4).
- Answers: a local qwen2.5vl:7b via Ollama. On dev, answers judged correct by a human go
  from .67 (text evidence) to .85 (page images); on the sealed holdout from .68 to .86
  (+0.18 [+0.04, +0.32]). The model still answers 4-6 of 10 unanswerable holdout questions
  instead of declining (section 5).

- Security: an end-to-end injection test with the real model found that 6 of 20 planted
  attacks were obeyed, mostly a fake "system note" that changes a value; citation validation
  does not stop these (`docs/threat_model.md`). Safe for this fixed public corpus, not for
  user uploads.

**Deviations** (report section 8) include: no scanned documents in the corpus (the plan
asked for five; the scanned-page code path is unit-tested only).

**Not done** (report section 10): publisher reuse-policy quotes in the manifest; the injection
mitigations listed in the threat model.

**Local use:** single user, no authentication, API bound to 127.0.0.1. Hardware used: RTX 3070
Laptop (8 GB); ColQwen2 and the 7B generator do not fit on it together, so the answer eval
retrieves first, frees the GPU, then generates.

    py -3.11 -m venv .venv && .venv/Scripts/pip install -e .[dev]
    pytest && ruff check . && mypy

    .venv/Scripts/fieldnote.exe fetch && .venv/Scripts/fieldnote.exe ingest --dpi 100
    .venv/Scripts/fieldnote.exe index text
    .venv/Scripts/fieldnote.exe eval retrieval configs/search_visual.yaml --split dev
    set FIELDNOTE_GEN_MODEL=ollama_chat/qwen2.5vl:7b
    set FIELDNOTE_GEN_NUM_CTX=8192
    .venv/Scripts/fieldnote.exe ask "..." --config configs/search_visual.yaml
    .venv/Scripts/fieldnote.exe eval answers configs/search_visual.yaml --split dev --mode multimodal

Keys, if a hosted model is used, come from the environment or `.env` (git-ignored).

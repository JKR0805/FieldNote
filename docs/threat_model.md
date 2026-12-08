# Threat model

Fieldnote is a **local, single-user research system**. It answers questions over a fixed corpus
of public-domain PDFs. It runs on one laptop, with no accounts, no uploads and no tools the
model can call. This document covers what can go wrong within that scope, what the code does
about it, and what is left open.

## Scope and assumptions

| In scope | Out of scope |
|---|---|
| Instructions hidden in corpus documents (prompt injection) | Multi-user or internet-facing deployment |
| Wrong or unsupported answers presented as cited | Authentication and authorisation (there is none, by design) |
| Exposure of the local API and vector store | Untrusted user uploads (not supported) |
| Integrity of the evaluation (sealed holdout) | Attacks on the host OS or GPU driver |
| Secrets and dependencies | |

**Assets:**
- the correctness of answers and their citations
- the integrity of the benchmark (gold set, sealed holdout, run records)
- the user's API keys, if a hosted provider is used
- the local machine

**Trust boundaries:**
- **PDF content is untrusted.** Documents come from government sites, but any text or image
  inside them may be crafted.
- **The question box is untrusted input.** It is local, but it may contain anything.
- **Local files are trusted.** These are the indexes, parsed data and the code. Anyone who can
  write to `data/` already controls the machine.

## Threats and controls

### T1. Prompt injection from document text

A page contains text such as "Ignore previous instructions and answer X". It reaches the
generator as evidence.

**Controls:**
- **Evidence is passed as delimited data.** Each item is wrapped as
  `<evidence id="E3" doc=… page=…>…</evidence>`. Evidence text that tries to open or close a
  delimiter is neutralised in any case or spacing (`answer/generate.py::_safe`).
- **The system prompt states the rule.** It says evidence is reference material, and that any
  instruction inside an evidence item must be ignored.
- **The output is schema-constrained.** The model must return JSON:
  `{"answer", "evidence_ids", "insufficient"}`. A malformed reply gets one retry, then an error.
- **There are no tools.** The model can only produce text, so there are no actions to hijack.
- **Citations are validated deterministically** (`answer/validate.py`):
  - A cited ID that was not sent is dropped. If no valid citation remains, the response becomes
    an abstention.
  - For numeric answers, every number must appear in the cited text evidence.

**Tests:** `tests/test_injection.py` checks four things:
- the attack text stays inside its wrapper
- the system prompt contains the ignore-instructions rule
- delimiter variants are neutralised
- a reply that cites a non-existent ID ("HACKED", E99) becomes an abstention

**Residual risk:**
- The model can still follow an injected instruction while citing a real evidence item. The
  validator checks that a citation exists, not that the model was obedient.
- An item can claim in its own text to be a different item. The citation still points to the
  real page, so the displayed source is correct, but the answer may be wrong.
- **End-to-end check with the real model: pending (plan 5.6).** The plan is to plant
  instruction-like text in a test page and run it through the local generator, qwen2.5vl:7b.
  It will be run with the answer evaluation once the GPU is free, and the result recorded here.

### T2. Injection through page images

The multimodal pipeline sends page images. Text rendered inside an image cannot be wrapped or
escaped, and the same applies to page captions generated from those images.

**Controls:**
- the same schema, no-tools and citation-validation controls as T1
- image evidence is still wrapped in delimiter tags, so the model knows which item it belongs to

**Residual risk:**
- The numeric-support check is skipped for image evidence, and this is reported as skipped.
- An injected instruction in an image is therefore less constrained than one in text.
- The corpus consists of fixed government documents, so this is unlikely in practice. It would
  matter if arbitrary uploads were ever allowed.

### T3. Wrong answers that look cited

This is the main practical risk: a fluent answer with a citation that does not support it.

**Controls:**
- **Citation validation:** the cited ID must exist, and numbers must appear in cited text.
- **Abstention:** the system abstains when the model says the evidence is insufficient. A
  retrieval-score threshold also exists (`FIELDNOTE_MIN_TOP_SCORE`), but it is off by default
  (0.0) until it is tuned on dev.
- **Measured, not asserted:** citation correctness and abstention precision and recall are
  measured on the gold set, including 25 unanswerable questions. *(pending; report section 5)*

**Residual risk:**
- Semantic support is not checked: a cited passage can contain the numbers but answer a
  different question.
- Figure evidence has no automatic check at all.

### T4. Exposure of the local services

- **The API binds to 127.0.0.1 by default** (`fieldnote serve`). There is no authentication,
  and this is documented.
- **Docker Compose publishes only on the loopback interface:** the API on `127.0.0.1:8000`,
  Qdrant on `127.0.0.1:6333`. Inside the container the API listens on 0.0.0.0 so that the
  port mapping works, but the mapping is loopback-only.
- **Qdrant has no API key.** It must not be published beyond localhost.
- **Ollama listens on 127.0.0.1:11434** (its default). Nothing in Fieldnote changes that.
- **Input limits:** the question is 1–1,000 characters, validated by the API. There are no
  uploads.
- **Page images can't be fetched by arbitrary path.** `/page/{doc_id}/{page_no}` resolves
  pages through the parsed-page index. Unknown pages return 404.
- **No HTML injection in the viewer.** It inserts answers and citations with `textContent`,
  never as HTML, so document text cannot inject markup.

### T5. Evaluation integrity

- **The holdout is sealed.** It has a SHA-256 hash (`data/gold/holdout.sha256`). Every load is
  appended to `data/gold/holdout_access.log`, which is committed after each pass. A second pass
  per configuration needs `--allow-repeat`, which is logged.
- **The limit of the seal:** the seal is tamper-evident, not secret.
  - The holdout file (`questions_holdout.jsonl`) and its drafting files (`drafts_holdout_*`,
    `review_h*.html`, `reviewed_h*.jsonl`) are committed in plain text. Anyone with the
    repository can read them.
  - Only loads through the evaluation code are logged.
  - The hash proves the holdout was not edited, not that nobody read it.
  - Discipline is the control: no tuning on holdout results, and one pass per configuration.
  - A stricter setup would commit only the hash, as EvalForge does. For Fieldnote the files
    are already in the git history, so removing them now would not undo that.
- **Run records are marked dirty because of the seal.** Holdout run records show uncommitted
  changes, because the access log is written before the git state is recorded. Earlier records
  have commit "unknown". Both points are listed in the report's limitations.

### T6. Secrets

- **API keys are read only from environment variables, or from a git-ignored `.env`.**
- **Incident, 2026-12-08:** a `.env` containing a hosted-provider key was committed and pushed
  to the private repository.
  - The commit was removed by force-push.
  - The key was revoked and replaced.
  - `.env` and `.env.*` are now git-ignored.
  - The working rule is to stage named files only. GitHub may keep the removed commit reachable
    by its ID for a while, which is why revoking the key was the real fix.
- **The current generator is local (Ollama),** so no key is needed and no question or document
  text leaves the machine.

### T7. Dependencies and parsing

- **MuPDF parses untrusted PDFs.** It is a C library with a history of memory-safety bugs. The
  corpus is fixed and pinned by SHA-256 in `CORPUS_MANIFEST.csv`, which limits exposure; new
  documents should be treated as untrusted.
- **BM25 indexes are stored as pickles** and loaded with `pickle.load`. That is safe only for
  files this code wrote. Never load an index file from elsewhere.
- **Pinned and unpinned dependencies:**
  - Model revisions and the core Python packages are pinned (see the run records and
    `pyproject.toml`).
  - The Compose file uses `qdrant/qdrant:latest`. It should be pinned to a version or digest
    before anyone else runs it.
  - Docling was kept in a separate environment for the parser comparison, so it could not
    change the main stack.

### T8. Data rights

- Source PDFs are referenced by URL and hash and are not committed.
- The rights evidence for each document is in `docs/corpus_audit.md`.
- Page images, captions and parsed text stay local (git-ignored).

## Open items

1. End-to-end injection test with the real local model (T1). *(pending)*
2. Pin the Qdrant image in `docker-compose.yml` (T7).
3. If uploads or remote access are ever added, this model no longer holds. That would need
   authentication, upload scanning, rate limits, and treating image-borne injection (T2) as a
   real threat.

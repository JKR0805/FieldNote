"""Command line interface."""

import json
import time
from pathlib import Path
from typing import Annotated, Literal

import typer

from fieldnote import paths
from fieldnote.schema import Caption, QueryResponse

app = typer.Typer(no_args_is_help=True, add_completion=False)
index_app = typer.Typer(no_args_is_help=True, help="Build indexes.")
eval_app = typer.Typer(no_args_is_help=True, help="Run evaluations.")
app.add_typer(index_app, name="index")
app.add_typer(eval_app, name="eval")

Manifest = Annotated[Path, typer.Option(help="Corpus manifest CSV.")]


@app.command()
def fetch(manifest: Manifest = Path("CORPUS_MANIFEST.csv")) -> None:
    """Download manifest PDFs and verify their SHA-256."""
    from fieldnote.ingest.fetch import fetch_all, load_manifest

    for r in fetch_all(load_manifest(manifest), paths.pdfs_dir()):
        typer.echo(f"{r.doc_id}: {r.status} {r.error}".rstrip())


@app.command()
def ingest(
    manifest: Manifest = Path("CORPUS_MANIFEST.csv"),
    parser: Literal["pymupdf", "docling"] = "pymupdf",
    chunking: Literal["layout", "fixed"] = "layout",
    dpi: int = 150,
) -> None:
    """Parse, render and chunk every manifest document."""
    from fieldnote.ingest.pipeline import ingest as run

    report = run(manifest, parser, dpi, chunking)
    for d in report.docs:
        typer.echo(d.model_dump_json())
    if any(d.status == "failed" for d in report.docs):
        raise typer.Exit(1)


@index_app.command("text")
def index_text(
    chunking: Literal["layout", "fixed"] = "layout",
    skip_dense: Annotated[bool, typer.Option(help="Build BM25 only (no model download).")] = False,
) -> None:
    """Build the BM25 and dense text indexes."""
    from fieldnote.index.bm25 import BM25Index
    from fieldnote.runtime import local_qdrant
    from fieldnote.store import load_disk_store

    suffix = "" if chunking == "layout" else f"_{chunking}"  # layout keeps the original names
    chunks = load_disk_store(paths.parsed_dir(), chunking).all_chunks()
    paths.index_dir().mkdir(parents=True, exist_ok=True)
    BM25Index.build(chunks).save(paths.index_dir() / f"bm25{suffix}.pkl")
    typer.echo(f"bm25{suffix}: {len(chunks)} chunks")
    if not skip_dense:
        from fieldnote.index.dense import DenseIndex, SentenceTransformerEncoder

        coll = f"text_dense{suffix}"
        DenseIndex(local_qdrant(), SentenceTransformerEncoder(), collection=coll).build(chunks)
        typer.echo(f"{coll}: built")


@index_app.command("captions")
def index_captions(
    chunking: Literal["layout", "fixed"] = "layout",
    unit: Annotated[
        str, typer.Option(help="page: one caption per page image; block: per figure/table crop.")
    ] = "page",
    limit: Annotated[int, typer.Option(help="Stop after this many new captions (0 = all).")] = 0,
    sample: Annotated[
        int, typer.Option(help="Caption a seeded random sample of N uncaptioned pages.")
    ] = 0,
    seed: int = 0,
    build: Annotated[bool, typer.Option(help="Build the caption index afterwards.")] = True,
) -> None:
    """Generate captions (resumable), then index them."""
    from fieldnote.answer.provider import LiteLLMProvider
    from fieldnote.errors import ProviderQuotaExhausted
    from fieldnote.index.captions import CaptionIndex, generate_captions, generate_page_captions
    from fieldnote.index.dense import SentenceTransformerEncoder
    from fieldnote.runtime import local_qdrant
    from fieldnote.schema import Block
    from fieldnote.settings import load_settings
    from fieldnote.store import load_disk_store

    s = load_settings()
    store = load_disk_store(paths.parsed_dir(), chunking)
    blocks = [
        Block.model_validate_json(x)
        for f in sorted(paths.parsed_dir().glob("*/blocks.jsonl"))
        for x in f.read_text("utf-8").splitlines()
        if x.strip()
    ]
    provider = LiteLLMProvider(s.caption_model, min_interval_s=s.min_interval_s)
    pages = store.all_pages()
    try:
        if unit == "page":
            from fieldnote.answer.prompt import PAGE_CAPTION_PROMPT_VERSION

            out = paths.index_dir() / "page_captions.jsonl"
            meta = out.with_suffix(".meta.json")
            info = {
                "model": s.caption_model,
                "prompt": PAGE_CAPTION_PROMPT_VERSION,
                "max_tokens": 600,
            }
            if meta.exists() and json.loads(meta.read_text("utf-8")) != info:
                raise typer.BadParameter(f"{out} was made with different settings: {meta}")
            out.parent.mkdir(parents=True, exist_ok=True)
            meta.write_text(json.dumps(info, indent=1), "utf-8")
            keys = [(p.doc_id, p.page_no) for p in pages]
            if limit or sample:
                import random

                done = {(c.doc_id, c.page_no) for c in _read_captions(out)}
                keys = [k for k in keys if k not in done]
                if sample:
                    keys = sorted(random.Random(seed).sample(keys, min(sample, len(keys))))
                if limit:
                    keys = keys[:limit]
            failed: list[str] = []
            caps = generate_page_captions(
                pages, keys, provider, out, paths.pages_dir(), failed=failed
            )
            if failed:
                typer.echo(f"{len(failed)} pages failed (rerun to retry them):", err=True)
                for f in failed:
                    typer.echo(f"  {f}", err=True)
        elif unit == "block":
            caps = generate_captions(
                pages, blocks, provider, paths.index_dir() / "captions.jsonl", paths.pages_dir()
            )
        else:
            raise typer.BadParameter("unit must be page or block")
    except ProviderQuotaExhausted as e:
        typer.echo(f"provider kept rate-limiting; stopped, rerun to resume: {e}", err=True)
        raise typer.Exit(3) from None
    typer.echo(f"captions: {len(caps)} (model reported: {provider.last_model or 'n/a'})")
    if build:
        CaptionIndex(local_qdrant(), SentenceTransformerEncoder()).build_captions(caps, blocks)
        typer.echo("caption index: built")


def _read_captions(path: Path) -> list[Caption]:
    if not path.exists():
        return []
    return [
        Caption.model_validate_json(x) for x in path.read_text("utf-8").splitlines() if x.strip()
    ]


@index_app.command("tables")
def index_tables() -> None:
    """Extract tables with PyMuPDF find_tables (tables_pymupdf.jsonl) and build the table index.

    Does not touch blocks, chunks or the text indexes."""
    import re

    from fieldnote.index.bm25 import TableIndex
    from fieldnote.ingest.tables_pymupdf import extract_tables, table_chunks
    from fieldnote.schema import Block, Table

    tables: list[Table] = []
    titles: dict[tuple[str, int], str] = {}
    title_re = re.compile(r"\s*Table\s+[A-Z0-9]")
    for d in sorted(p for p in paths.parsed_dir().iterdir() if p.is_dir()):
        pdf = paths.pdfs_dir() / f"{d.name}.pdf"
        out = d / "tables_pymupdf.jsonl"
        if out.exists():
            got = [Table.model_validate_json(x) for x in out.read_text("utf-8").splitlines() if x]
        else:
            got = extract_tables(pdf, d.name)
            out.write_text("".join(t.model_dump_json() + "\n" for t in got), "utf-8")
        tables += got
        for x in (d / "blocks.jsonl").read_text("utf-8").splitlines():
            b = Block.model_validate_json(x)
            if b.type == "caption" and title_re.match(b.text):
                key = (b.doc_id, b.page_no)
                titles[key] = (titles.get(key, "") + " " + b.text.replace("\n", " ")).strip()
        typer.echo(f"{d.name}: {len(got)} tables")
    chunks = table_chunks(tables, titles)
    TableIndex.build(chunks).save(paths.index_dir() / "table_bm25.pkl")
    typer.echo(f"table index: {len(chunks)} tables on {len({c.pages[0] for c in chunks})} pages")


@index_app.command("visual-export")
def visual_export(out: Annotated[Path, typer.Option(help="Output directory.")]) -> None:
    """Encode page images to vector files (run on a GPU machine)."""
    from fieldnote.index.visual import ColQwenEncoder, export_vectors
    from fieldnote.store import load_disk_store

    pages = load_disk_store(paths.parsed_dir()).all_pages()
    export_vectors(pages, ColQwenEncoder(), out, paths.pages_dir())


@index_app.command("visual-load")
def visual_load(directory: Path) -> None:
    """Load exported vectors into the local visual collection."""
    from fieldnote.index.visual import ColQwenEncoder, VisualIndex
    from fieldnote.runtime import local_qdrant

    n = VisualIndex(local_qdrant(), ColQwenEncoder(device="cpu")).load_exported(directory)
    typer.echo(f"visual: {n} units")


@eval_app.command("seal-holdout")
def eval_seal_holdout() -> None:
    """Validate data/gold/questions_holdout.jsonl and record its hash (one-way)."""
    from fieldnote.errors import GoldSetError
    from fieldnote.eval.holdout import seal_holdout

    try:
        digest = seal_holdout(paths.gold_dir())
    except GoldSetError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from None
    typer.echo(f"sealed: sha256 {digest}")


@eval_app.command("retrieval")
def eval_retrieval(
    config: Path,
    split: str = "dev",
    runs: Annotated[Path, typer.Option(help="EvalForge run store.")] = Path("runs"),
    allow_repeat: Annotated[
        bool, typer.Option(help="Allow a second holdout pass for this config (logged).")
    ] = False,
) -> None:
    """Retrieval evaluation as an EvalForge run record (requires evalforge).

    The holdout split loads only from the sealed file, one pass per configuration.
    """
    try:
        import evalforge  # noqa: F401
    except ImportError:
        typer.echo("evalforge is not installed; retrieval evaluation is unavailable.", err=True)
        raise typer.Exit(2) from None
    from evalforge.envinfo import collect_code

    from fieldnote.eval.goldset import load_goldset
    from fieldnote.eval.retrieval_eval import evaluate_retrieval
    from fieldnote.ids import page_key
    from fieldnote.retrieve.search import SearchConfig
    from fieldnote.runtime import build_runtime

    code = collect_code()  # before the holdout load writes to the (committed) access log
    if split == "holdout":
        from fieldnote.errors import GoldSetError
        from fieldnote.eval.holdout import load_sealed_holdout

        try:
            qs = load_sealed_holdout(paths.gold_dir(), config.stem, allow_repeat=allow_repeat)
        except GoldSetError as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(2) from None
    else:
        qs = load_goldset(paths.gold_dir() / "questions_dev.jsonl", split)
    if not any(q.modality != "unanswerable" for q in qs):
        typer.echo(f"no answerable '{split}' gold questions; nothing to evaluate.", err=True)
        raise typer.Exit(2)
    cfg = SearchConfig.from_yaml(config)
    rt = build_runtime(cfg)
    keys = [page_key(p.doc_id, p.page_no) for p in rt.deps.store.all_pages()]
    from evalforge.store import RunStore

    rec = evaluate_retrieval(
        qs,
        cfg,
        rt.deps.searchers,
        config.stem,
        corpus_keys=keys,
        split=split,
        reranker=rt.deps.reranker,
        store=RunStore(runs),
        code=code,
    )
    typer.echo(f"{rec.run_id[:16]} {rec.aggregate}")


@eval_app.command("answers")
def eval_answers(
    config: Path,
    split: str = "dev",
    mode: Literal["text", "multimodal"] = "multimodal",
    out: Annotated[Path, typer.Option(help="Where answer run records go.")] = Path("runs/answers"),
    allow_repeat: Annotated[
        bool,
        typer.Option(help="Allow a second holdout pass, or resume a partial one (logged)."),
    ] = False,
) -> None:
    """Answer, citation and abstention evaluation, saved with every question's response.

    Resumes from a partial file if one exists. The holdout loads only from the sealed file,
    one pass per configuration and mode; resuming a holdout pass needs --allow-repeat.
    """
    from fieldnote.answer.pipeline import answer
    from fieldnote.eval.answer_run import (
        git_state,
        ollama_digest,
        ollama_unload,
        pending,
        run_answers,
        run_name,
    )
    from fieldnote.eval.goldset import load_goldset
    from fieldnote.eval.holdout import DEV_FILE, HOLDOUT_FILE, file_sha256
    from fieldnote.retrieve.search import SearchConfig, SearchResult, search
    from fieldnote.runtime import build_runtime
    from fieldnote.settings import load_settings

    s = load_settings()
    if not s.gen_model:
        typer.echo("set FIELDNOTE_GEN_MODEL first.", err=True)
        raise typer.Exit(2)
    code = git_state()  # before the holdout load writes to the (committed) access log
    cfg = SearchConfig.from_yaml(config)
    # Retrieval and a local generator do not share the 8 GB GPU: unload the generator first.
    ollama_unload(s.gen_model)
    rt = build_runtime(cfg)  # slow; done before the holdout load so a failure costs no pass
    gold = paths.gold_dir()
    if split == "holdout":
        from fieldnote.errors import GoldSetError
        from fieldnote.eval.holdout import load_sealed_holdout

        if (out / f"{run_name(config.stem, mode, split)}.partial.jsonl").exists() and (
            not allow_repeat
        ):
            typer.echo("a partial holdout run exists; resume it with --allow-repeat.", err=True)
            raise typer.Exit(2)
        try:
            qs = load_sealed_holdout(
                gold, f"answers/{config.stem}/{mode}", allow_repeat=allow_repeat
            )
        except GoldSetError as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(2) from None
        gold_file = gold / HOLDOUT_FILE
    else:
        gold_file = gold / DEV_FILE
        qs = load_goldset(gold_file, split)
    if not qs:
        typer.echo(f"no '{split}' gold questions.", err=True)
        raise typer.Exit(2)

    # Phase 1: retrieve for every unanswered question, then free the retrieval models' GPU
    # memory. Phase 2 (run_answers) only generates.
    searched: dict[str, tuple[SearchResult, float]] = {}
    for q in pending(qs, out, run_name(config.stem, mode, split)):
        t0 = time.perf_counter()
        res = search(q.question, rt.search_cfg, rt.deps.searchers, rt.deps.reranker)
        searched[q.question] = (res, (time.perf_counter() - t0) * 1000)
    typer.echo(f"retrieved {len(searched)} questions; freeing retrieval models", err=True)
    for searcher in rt.deps.searchers.values():
        release = getattr(getattr(searcher, "encoder", None), "release", None)
        if release:
            release()

    def one(question: str) -> QueryResponse:
        pre = searched[question]
        return answer(question, rt.search_cfg, rt.suff_cfg, mode, rt.deps, searched=pre)

    meta = {
        "search_config": cfg.model_dump(mode="json"),
        "sufficiency": {"mode": rt.suff_cfg.mode, "min_top_score": rt.suff_cfg.min_top_score},
        "generator": {
            "model_id": s.gen_model,
            "ollama_digest": ollama_digest(s.gen_model),
            "num_ctx": s.gen_num_ctx,
            "max_tokens": rt.deps.max_tokens,
        },
    }
    path = run_answers(
        qs,
        one,
        out_dir=out,
        config_name=config.stem,
        mode=mode,
        split=split,
        code=code,
        meta=meta,
        gold_sha256=file_sha256(gold_file),
        progress=lambda m: typer.echo(m, err=True),
    )
    record = json.loads(path.read_text("utf-8"))
    # the model name the server reported on the last reply (None if nothing was generated)
    record["generator"]["reported_model"] = getattr(rt.deps.provider, "last_model", "") or None
    path.write_text(json.dumps(record, indent=1, ensure_ascii=False), "utf-8")
    typer.echo(str(path))
    typer.echo(json.dumps(record["metrics"]["overall"], indent=1))


@app.command()
def ask(
    question: str,
    config: Path = Path("configs/search_hybrid.yaml"),
    mode: Literal["text", "multimodal"] = "multimodal",
) -> None:
    """Ask one question."""
    from fieldnote.answer.pipeline import answer
    from fieldnote.retrieve.search import SearchConfig
    from fieldnote.runtime import build_runtime

    rt = build_runtime(SearchConfig.from_yaml(config))
    r = answer(question, rt.search_cfg, rt.suff_cfg, mode, rt.deps)
    if r.abstained:
        typer.echo(f"Not found in the corpus ({r.abstain_reason}).")
    else:
        typer.echo(r.answer)
        for c in r.citations:
            typer.echo(f"  [{c.evidence_id}] {c.doc_id} p.{c.page_no}")
    typer.echo(json.dumps(r.timings_ms), err=True)


@app.command()
def serve(
    config: Path = Path("configs/search_hybrid.yaml"),
    port: int = 8000,
    host: str = "127.0.0.1",
) -> None:
    """Run the local API and viewer on 127.0.0.1."""
    import uvicorn

    from fieldnote.api import create_app
    from fieldnote.retrieve.search import SearchConfig
    from fieldnote.runtime import build_runtime

    uvicorn.run(create_app(build_runtime(SearchConfig.from_yaml(config))), host=host, port=port)

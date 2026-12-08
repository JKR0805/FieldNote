"""Page-level retrieval evaluation emitting EvalForge run records."""

import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from evalforge.envinfo import collect_code, collect_env
from evalforge.hashing import hash_obj
from evalforge.metrics import aggregate, compute_metrics
from evalforge.schema import (
    CodeInfo,
    CorpusDoc,
    Dataset,
    DatasetHashes,
    Qrel,
    Query,
    QueryResult,
    RetrieverConfig,
    RunConfig,
    RunRecord,
    ScoredDoc,
    compute_run_id,
    config_hash,
)
from evalforge.store import RunStore

from fieldnote.ids import page_key
from fieldnote.retrieve.rerank import PageReranker
from fieldnote.retrieve.search import SearchConfig, search
from fieldnote.retrieve.types import Searcher
from fieldnote.schema import GoldQuestion

METRICS = ["recall@1", "recall@5", "recall@10", "mrr@10", "ndcg@10"]
DATASET_NAME = "fieldnote-gold"


def build_dataset(
    questions: list[GoldQuestion], corpus_keys: list[str], split: str
) -> tuple[Dataset, list[dict[str, str]]]:
    """In-memory EvalForge dataset: documents are pages, qrels are gold pages (grade 1)."""
    answerable = [q for q in questions if q.modality != "unanswerable"]
    exclusions = [
        {"query_id": q.qid, "reason": "unanswerable"}
        for q in questions
        if q.modality == "unanswerable"
    ]
    keys = sorted(
        set(corpus_keys) | {page_key(g.doc_id, g.page_no) for q in answerable for g in q.gold_pages}
    )
    corpus = {k: CorpusDoc(doc_id=k, text="") for k in keys}
    queries = {
        q.qid: Query(query_id=q.qid, text=q.question, category=q.modality, author=q.author)
        for q in answerable
    }
    qrels = {q.qid: {page_key(g.doc_id, g.page_no): 1 for g in q.gold_pages} for q in answerable}
    rows = [Qrel(query_id=qid, doc_id=d, grade=g) for qid, m in qrels.items() for d, g in m.items()]
    hashes = DatasetHashes.from_parts(
        hash_obj(keys),
        hash_obj([queries[q].model_dump(mode="json") for q in sorted(queries)]),
        hash_obj(
            [r.model_dump(mode="json") for r in sorted(rows, key=lambda r: (r.query_id, r.doc_id))]
        ),
    )
    ds = Dataset(
        name=DATASET_NAME,
        revision="local",
        split=split,
        corpus=corpus,
        queries=queries,
        qrels=qrels,
        hashes=hashes,
    )
    return ds, exclusions


def _config_params(cfg: SearchConfig) -> dict[str, object]:
    # "chunking" is left out at its default so configs evaluated before the field existed
    # keep the same config hash.
    exclude = {"chunking"} if cfg.chunking == "layout" else set()
    return cfg.model_dump(mode="json", exclude=exclude)


def _retriever_config(cfg: SearchConfig) -> RetrieverConfig:
    kind = "rerank" if cfg.rerank else ("hybrid" if len(cfg.use) > 1 else cfg.use[0])
    # Fieldnote sources (visual, caption) have no EvalForge type; the full config is the identity.
    ef_type = kind if kind in ("bm25", "dense", "hybrid", "rerank") else "hybrid"
    return RetrieverConfig(type=ef_type, params={"fieldnote_search": _config_params(cfg)})


def evaluate_retrieval(
    questions: list[GoldQuestion],
    search_cfg: SearchConfig,
    searchers: dict[str, Searcher],
    name: str,
    *,
    corpus_keys: list[str] | None = None,
    split: str = "dev",
    reranker: PageReranker | None = None,
    store: RunStore | None = None,
    code: CodeInfo | None = None,
) -> RunRecord:
    ds, exclusions = build_dataset(questions, corpus_keys or [], split)
    config = RunConfig(
        name=name,
        dataset_dir="in-memory",
        dataset_name=DATASET_NAME,
        split=split,
        retriever=_retriever_config(search_cfg),
        k=search_cfg.final_k,
        metrics=METRICS,
    )
    code = code or collect_code()  # callers pass it in when a holdout load writes the log
    cfg_hash = config_hash(config)
    run_id = compute_run_id(ds.hashes.combined, cfg_hash, code.commit)

    rankings: dict[str, list[ScoredDoc]] = {}
    latency: dict[str, float] = {}
    for qid in sorted(ds.queries):
        t = time.perf_counter()
        fused = search(ds.queries[qid].text, search_cfg, searchers, reranker).fused
        latency[qid] = (time.perf_counter() - t) * 1000
        n = len(fused)
        # Strictly decreasing synthetic scores preserve rank order for the metric engine.
        rankings[qid] = [
            ScoredDoc(doc_id=page_key(c.doc_id, c.page_no), score=float(n - i))
            for i, c in enumerate(fused)
        ]
    per_q = compute_metrics(ds.qrels, rankings, METRICS)
    overall, by_cat = aggregate(per_q, ds.queries)
    lat = list(latency.values())
    record = RunRecord(
        run_id=run_id,
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        config=config,
        config_hash=cfg_hash,
        dataset_hashes=ds.hashes,
        code=code,
        env=collect_env(),
        index_build_s=0.0,
        per_query=[
            QueryResult(
                query_id=q,
                category=ds.queries[q].category,
                ranking=rankings[q],
                metrics=per_q[q],
                latency_ms=latency[q],
            )
            for q in sorted(ds.queries)
        ],
        aggregate=overall,
        aggregate_by_category=by_cat,
        latency_p50_ms=float(np.percentile(lat, 50)) if lat else 0.0,
        latency_p95_ms=float(np.percentile(lat, 95)) if lat else 0.0,
        exclusions=exclusions,
    )
    if store is not None:
        store.save(record)
    return record


def default_store(root: str | Path = "runs") -> RunStore:
    return RunStore(Path(root))

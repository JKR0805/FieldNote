"""Phase 2 visual proof of concept: does ColQwen2 find hard table/figure pages?

Pool = the hard pages in data/poc/questions.jsonl + seeded random distractor pages.
Variants: whole-page 100 dpi, whole-page 150 dpi, 2x2 overlapping tiles at 150 dpi
(page score = max over tiles). Baseline: BM25 on the text layer.
"""

import json
import random
import re
import time
from pathlib import Path

import numpy as np
import pymupdf
from rank_bm25 import BM25Okapi

from fieldnote.index.visual import ColQwenEncoder, maxsim

ROOT = Path(__file__).resolve().parents[1]
POC = ROOT / "data" / "poc"
N_DISTRACTORS = 100
SEED = 7
KS = (1, 5, 10)


def tok(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


def render(doc_id: str, page: int, dpi: int, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        with pymupdf.open(ROOT / "data" / "pdfs" / f"{doc_id}.pdf") as d:
            d[page - 1].get_pixmap(dpi=dpi).save(out)
    return out


def tiles(src: Path, stem: str) -> list[Path]:
    """2x2 tiles with 20% overlap."""
    from PIL import Image

    im = Image.open(src).convert("RGB")
    w, h = im.size
    tw, th = int(w * 0.6), int(h * 0.6)
    out = []
    for r, y in enumerate((0, h - th)):
        for c, x in enumerate((0, w - tw)):
            p = src.parent / f"{stem}_t{r}{c}.png"
            if not p.exists():
                im.crop((x, y, x + tw, y + th)).save(p)
            out.append(p)
    return out


def main() -> None:
    import torch

    qs = [json.loads(ln) for ln in (POC / "questions.jsonl").read_text("utf-8").splitlines() if ln]
    hard = sorted({(q["doc_id"], q["page"]) for q in qs})
    rng = random.Random(SEED)
    allpages = []
    import csv

    accepted = {
        r["doc_id"] for r in csv.DictReader((ROOT / "CORPUS_MANIFEST.csv").open(encoding="utf-8"))
    }
    for pdf in sorted((ROOT / "data" / "pdfs").glob("*.pdf")):
        if pdf.stem not in accepted:
            continue
        with pymupdf.open(pdf) as d:
            allpages += [(pdf.stem, i + 1) for i in range(d.page_count)]
    manifest_docs = {p[0] for p in allpages}
    cand = [p for p in allpages if p not in set(hard)]
    pool = hard + rng.sample(cand, N_DISTRACTORS)
    print(f"pool={len(pool)} hard={len(hard)} docs_available={len(manifest_docs)}", flush=True)

    texts = {}
    for d, p in pool:
        with pymupdf.open(ROOT / "data" / "pdfs" / f"{d}.pdf") as doc:
            texts[(d, p)] = doc[p - 1].get_text()

    enc = ColQwenEncoder()
    stats: dict[str, dict] = {}
    # variant -> {page_key: list of vector arrays}
    vecs: dict[str, dict[tuple, list[np.ndarray]]] = {}
    for variant, dpi, tiled in (
        ("whole100", 100, False),
        ("whole150", 150, False),
        ("tiles150", 150, True),
    ):
        torch.cuda.reset_peak_memory_stats()
        t0 = time.time()
        vecs[variant] = {}
        for i, (d, p) in enumerate(pool):
            src = render(d, p, dpi, POC / "img" / f"{dpi}" / f"{d}_p{p}.png")
            paths = tiles(src, src.stem) if tiled else [src]
            out = []
            for j in range(0, len(paths), 2):
                out += enc.encode_images([str(x) for x in paths[j : j + 2]])
            vecs[variant][(d, p)] = out
            if i % 20 == 0:
                print(variant, i, f"{time.time() - t0:.0f}s", flush=True)
        el = time.time() - t0
        nv = sum(v.shape[0] for vs in vecs[variant].values() for v in vs)
        stats[variant] = {
            "seconds_per_page": el / len(pool),
            "peak_gpu_gb": torch.cuda.max_memory_allocated() / 1e9,
            "vectors_total": nv,
            "vectors_per_page": nv / len(pool),
            "mb_fp32": nv * 128 * 4 / 1e6,
        }
        print(variant, stats[variant], flush=True)

    keys = list(pool)
    bm = BM25Okapi([tok(texts[k]) or ["_"] for k in keys])
    ranks: dict[str, list[int]] = {v: [] for v in [*vecs, "bm25"]}
    for q in qs:
        gold = (q["doc_id"], q["page"])
        qv = enc.encode_query(q["question"])
        for v in vecs:
            sc = [max(maxsim(qv, x) for x in vecs[v][k]) for k in keys]
            order = np.argsort(-np.array(sc), kind="stable")
            ranks[v].append(1 + [keys[i] for i in order].index(gold))
        sc = bm.get_scores(tok(q["question"]))
        order = np.argsort(-np.array(sc), kind="stable")
        ranks["bm25"].append(1 + [keys[i] for i in order].index(gold))

    def rec(idx: list[int], v: str, k: int) -> float:
        return float(np.mean([ranks[v][i] <= k for i in idx])) if idx else float("nan")

    groups = {
        "all": list(range(len(qs))),
        "table": [i for i, q in enumerate(qs) if q["modality"] == "table"],
        "figure": [i for i, q in enumerate(qs) if q["modality"] == "figure"],
        "figure_text_not_recoverable": [
            i for i, q in enumerate(qs) if q["modality"] == "figure" and not q["text_recoverable"]
        ],
    }
    result = {
        "pool": len(pool),
        "questions": len(qs),
        "stats": stats,
        "recall": {
            g: {v: {k: rec(ix, v, k) for k in KS} for v in ranks} for g, ix in groups.items()
        },
        "ranks": {v: ranks[v] for v in ranks},
        "qids": [q["qid"] for q in qs],
    }
    (POC / "results.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result["recall"], indent=1))


if __name__ == "__main__":
    main()

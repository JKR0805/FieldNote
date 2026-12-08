"""Visual (late-interaction) page index. Torch/colpali imports are lazy."""

import time
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from qdrant_client import QdrantClient

from fieldnote.index import qdrant_store
from fieldnote.schema import BBox, Candidate, Page, VisualUnit

Array = np.ndarray[Any, Any]


class VisualEncoder(Protocol):
    dim: int

    def encode_images(self, paths: list[str]) -> list[Array]: ...

    def encode_query(self, text: str) -> Array: ...


def maxsim(query_vecs: Array, doc_vecs: Array) -> float:
    """Sum over query vectors of the maximum dot product with any document vector."""
    return float((query_vecs @ doc_vecs.T).max(axis=1).sum())


class ColQwenEncoder:
    """ColQwen2 via colpali-engine. Pin the colpali-engine version and record it."""

    def __init__(self, model_name: str = "vidore/colqwen2-v1.0", device: str = "cuda") -> None:
        import torch
        from colpali_engine.models import ColQwen2, ColQwen2Processor

        self._torch = torch
        self.model = ColQwen2.from_pretrained(
            model_name, torch_dtype=torch.bfloat16, device_map=device
        ).eval()
        # transformers 4.53 mis-resolves chat templates for hub ids; a local snapshot loads fine.
        from huggingface_hub import snapshot_download

        local = snapshot_download(model_name, allow_patterns=["*.json", "*.txt", "*.jinja"])
        self.processor = ColQwen2Processor.from_pretrained(local)
        self.dim = 128

    def release(self) -> None:
        """Free the model's GPU memory (e.g. before a local generator needs the GPU)."""
        import gc

        del self.model
        gc.collect()
        if self._torch.cuda.is_available():
            self._torch.cuda.empty_cache()

    def _forward(self, batch: Any) -> list[Array]:
        batch = {k: v.to(self.model.device) for k, v in batch.items()}
        with self._torch.no_grad():
            out = self.model(**batch)
        mask = batch["attention_mask"].bool()
        # Batches are padded; keep only real token vectors so counts and storage are honest.
        return [out[i][mask[i]].float().cpu().numpy() for i in range(out.shape[0])]

    def encode_images(self, paths: list[str]) -> list[Array]:
        from PIL import Image

        images = [Image.open(p).convert("RGB") for p in paths]
        return self._forward(self.processor.process_images(images))

    def encode_query(self, text: str) -> Array:
        return self._forward(self.processor.process_queries([text]))[0]


def export_vectors(
    pages: list[Page],
    encoder: VisualEncoder,
    out_dir: str | Path,
    pages_root: str | Path,
    batch_size: int = 4,
) -> list[VisualUnit]:
    """Encode whole pages and write one .npy per unit plus units.jsonl (GPU job)."""
    out = Path(out_dir)
    root = Path(pages_root)
    todo = [p for p in pages if p.status != "failed" and p.image_path]
    units: list[VisualUnit] = []
    total_bytes = 0
    start = time.time()
    for i in range(0, len(todo), batch_size):
        batch = todo[i : i + batch_size]
        vecs = encoder.encode_images([str(root.joinpath(*p.image_path.split("/"))) for p in batch])
        for p, v in zip(batch, vecs, strict=True):
            rel = f"{p.doc_id}/p{p.page_no:04d}.npy"
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            np.save(target, v.astype(np.float32))
            total_bytes += target.stat().st_size
            units.append(
                VisualUnit(
                    unit_id=f"{p.doc_id}:p{p.page_no}",
                    doc_id=p.doc_id,
                    page_no=p.page_no,
                    bbox=None,
                    n_vectors=int(v.shape[0]),
                    vector_file=rel,
                )
            )
    out.mkdir(parents=True, exist_ok=True)
    (out / "units.jsonl").write_text(
        "".join(u.model_dump_json() + "\n" for u in units), encoding="utf-8"
    )
    print(
        f"units={len(units)} vectors={sum(u.n_vectors for u in units)} "
        f"bytes={total_bytes} elapsed_s={time.time() - start:.1f}"
    )
    return units


class VisualIndex:
    source = "visual"

    def __init__(
        self, client: QdrantClient, encoder: VisualEncoder, collection: str = "visual"
    ) -> None:
        self.client, self.encoder, self.collection = client, encoder, collection

    def load_exported(self, directory: str | Path) -> int:
        d = Path(directory)
        qdrant_store.ensure_multivector(self.client, self.collection, self.encoder.dim)
        lines = (d / "units.jsonl").read_text(encoding="utf-8").splitlines()
        units = [VisualUnit.model_validate_json(ln) for ln in lines if ln.strip()]
        for u in units:
            vecs = np.load(d / u.vector_file)
            payload: dict[str, Any] = {
                "doc_id": u.doc_id,
                "page_no": u.page_no,
                "bbox": u.bbox.model_dump() if u.bbox else None,
            }
            qdrant_store.upsert(
                self.client, self.collection, [u.unit_id], [vecs.tolist()], [payload]
            )
        return len(units)

    def search(self, query: str, k: int) -> list[Candidate]:
        vec = self.encoder.encode_query(query).tolist()
        hits = qdrant_store.query(self.client, self.collection, vec, k)
        hits.sort(key=lambda h: (-h[1], h[0]["item_id"]))
        return [
            Candidate(
                source="visual",
                item_id=p["item_id"],
                doc_id=p["doc_id"],
                page_no=int(p["page_no"]),
                score=s,
                bbox=BBox.model_validate(p["bbox"]) if p.get("bbox") else None,
            )
            for p, s in hits
        ]

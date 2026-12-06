"""All Qdrant calls live here."""

import uuid
from typing import Any

from qdrant_client import QdrantClient, models


def get_client(url: str | None, path: str | None = None) -> QdrantClient:
    """Server if url; else on-disk local mode if path; else in-memory."""
    if url is not None:
        return QdrantClient(url=url)
    return QdrantClient(path=path) if path else QdrantClient(":memory:")


def ensure_dense(client: QdrantClient, name: str, dim: int) -> None:
    if not client.collection_exists(name):
        client.create_collection(
            name,
            vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
        )


def ensure_multivector(client: QdrantClient, name: str, dim: int = 128) -> None:
    if not client.collection_exists(name):
        client.create_collection(
            name,
            vectors_config=models.VectorParams(
                size=dim,
                distance=models.Distance.COSINE,
                multivector_config=models.MultiVectorConfig(
                    comparator=models.MultiVectorComparator.MAX_SIM
                ),
            ),
        )


def point_id(item_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, item_id))


def upsert(
    client: QdrantClient,
    name: str,
    ids: list[str],
    vectors: list[Any],
    payloads: list[dict[str, Any]],
) -> None:
    points = [
        models.PointStruct(id=point_id(i), vector=v, payload={**p, "item_id": i})
        for i, v, p in zip(ids, vectors, payloads, strict=True)
    ]
    client.upsert(name, points=points)


def query(
    client: QdrantClient, name: str, vector: Any, k: int
) -> list[tuple[dict[str, Any], float]]:
    pts = client.query_points(name, query=vector, limit=k).points
    return [(dict(p.payload or {}), float(p.score)) for p in pts]


def count(client: QdrantClient, name: str) -> int:
    return int(client.count(name).count) if client.collection_exists(name) else 0

"""Page-level reciprocal-rank fusion."""

from fieldnote.ids import page_key
from fieldnote.schema import Candidate


def to_pages(cands: list[Candidate]) -> list[Candidate]:
    """Keep the best-ranked candidate per page, preserving order."""
    seen: set[str] = set()
    out: list[Candidate] = []
    for c in cands:
        key = page_key(c.doc_id, c.page_no)
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def rrf(
    lists: dict[str, list[Candidate]],
    rrf_k: int = 60,
    k: int = 20,
    weights: dict[str, float] | None = None,
) -> list[Candidate]:
    """Reciprocal-rank fusion; `weights` scales each source's contribution (default 1.0)."""
    scores: dict[str, float] = {}
    best: dict[str, tuple[int, str, Candidate]] = {}
    for source in sorted(lists):
        weight = 1.0 if weights is None else weights.get(source, 1.0)
        for rank, c in enumerate(to_pages(lists[source]), start=1):
            key = page_key(c.doc_id, c.page_no)
            scores[key] = scores.get(key, 0.0) + weight / (rrf_k + rank)
            if key not in best or (rank, source) < best[key][:2]:
                best[key] = (rank, source, c)
    order = sorted(scores, key=lambda key: (-round(scores[key], 12), key))
    return [
        Candidate(
            source="fused",
            item_id=best[key][2].item_id,
            doc_id=best[key][2].doc_id,
            page_no=best[key][2].page_no,
            score=scores[key],
            bbox=best[key][2].bbox,
        )
        for key in order[:k]
    ]

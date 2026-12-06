from dataclasses import dataclass
from typing import Literal

from fieldnote.schema import Candidate


@dataclass(frozen=True)
class SufficiencyConfig:
    mode: Literal["score", "model", "both"]
    min_top_score: float


def retrieval_sufficient(fused: list[Candidate], cfg: SufficiencyConfig) -> bool:
    return bool(fused) and fused[0].score >= cfg.min_top_score

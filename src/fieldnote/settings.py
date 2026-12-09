"""Environment-driven settings. Keys and URLs come from the environment only."""

import os
from dataclasses import dataclass
from typing import Literal, cast


@dataclass(frozen=True)
class Settings:
    data: str
    qdrant_url: str | None
    gen_model: str
    caption_model: str
    min_top_score: float
    sufficiency_mode: Literal["score", "model", "both"]
    min_interval_s: float = 0.0
    gen_num_ctx: int | None = None
    injection_guard: bool = False
    verify_answers: bool = False


def load_settings() -> Settings:
    mode = os.environ.get("FIELDNOTE_SUFFICIENCY_MODE", "both")
    if mode not in ("score", "model", "both"):
        raise ValueError(f"FIELDNOTE_SUFFICIENCY_MODE must be score|model|both, got {mode!r}")
    return Settings(
        data=os.environ.get("FIELDNOTE_DATA", "data"),
        qdrant_url=os.environ.get("FIELDNOTE_QDRANT_URL") or None,
        gen_model=os.environ.get("FIELDNOTE_GEN_MODEL", "").strip(),
        caption_model=os.environ.get("FIELDNOTE_CAPTION_MODEL", "").strip(),
        min_top_score=float(os.environ.get("FIELDNOTE_MIN_TOP_SCORE", "0.0")),
        min_interval_s=float(os.environ.get("FIELDNOTE_MIN_INTERVAL_S", "0")),
        sufficiency_mode=cast(Literal["score", "model", "both"], mode),
        gen_num_ctx=int(os.environ["FIELDNOTE_GEN_NUM_CTX"])
        if os.environ.get("FIELDNOTE_GEN_NUM_CTX")
        else None,
        injection_guard=_flag("FIELDNOTE_INJECTION_GUARD"),
        verify_answers=_flag("FIELDNOTE_VERIFY_ANSWERS"),
    )


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")

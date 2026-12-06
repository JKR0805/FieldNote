import numpy as np


def summarise(timings: list[dict[str, float]]) -> dict[str, dict[str, float]]:
    """p50 / p95 per stage from per-query timing dicts (milliseconds)."""
    stages = sorted({s for t in timings for s in t})
    out: dict[str, dict[str, float]] = {}
    for stage in stages:
        vals = [t[stage] for t in timings if stage in t]
        out[stage] = {
            "p50": float(np.percentile(vals, 50)),
            "p95": float(np.percentile(vals, 95)),
            "n": float(len(vals)),
        }
    return out

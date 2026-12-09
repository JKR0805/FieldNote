"""Score a blind answer review (scripts/answer_review.py export) against the two run records.

Usage: python scripts/score_judgements.py JUDGEMENTS.json RUNS_DIR

Correctness per answerable question and mode: 1 if judged "correct", else 0 (partly, wrong
and declined answers count 0; --partly half|full changes how "partly" counts). Prints each
group's share for both modes and the paired multimodal - text difference with a 95%
bootstrap interval (10,000 resamples of questions, seed 0), plus judgement counts.
"""

import argparse
import json
import random
from pathlib import Path

GROUPS = [
    ("All answerable", None),
    ("Text", {"text"}),
    ("Table", {"table"}),
    ("Figure", {"figure"}),
    ("Multi-page", {"multi_page"}),
    ("Figure + table", {"figure", "table"}),
]


def boot(diffs: list[float], n: int = 10_000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    k = len(diffs)
    means = sorted(sum(rng.choice(diffs) for _ in range(k)) / k for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("judgements", type=Path)
    ap.add_argument("runs_dir", type=Path)
    ap.add_argument("--partly", choices=["zero", "half", "full"], default="zero")
    a = ap.parse_args()
    j = json.loads(a.judgements.read_text("utf-8"))
    runs = [json.loads((a.runs_dir / name).read_text("utf-8")) for name in j["runs"]]
    rows = {r["mode"]: {x["qid"]: x for x in r["per_question"]} for r in runs}
    partly = {"zero": 0.0, "half": 0.5, "full": 1.0}[a.partly]
    score: dict[str, dict[str, float]] = {"text": {}, "multimodal": {}}
    counts = {m: {"correct": 0, "partly": 0, "wrong": 0, "declined": 0} for m in score}
    missing = []
    for qid, sides in j["mapping"].items():
        dec = j["decisions"].get(qid) or {}
        for side, mode in sides.items():
            row = rows[mode][qid]
            if row["response"]["abstained"]:
                counts[mode]["declined"] += 1
                score[mode][qid] = 0.0
                continue
            v = dec.get(side)
            if v is None:
                missing.append(f"{qid}/{mode}")
                v = "wrong"
            counts[mode][v] += 1
            score[mode][qid] = {"correct": 1.0, "partly": partly, "wrong": 0.0}[v]
    if missing:
        print("UNJUDGED (counted wrong):", ", ".join(missing))
    modality = {q: rows["text"][q]["modality"] for q in j["mapping"]}
    print(f"partly counts as {partly}")
    print("| Questions | n | Text | Multimodal | Difference |")
    print("|---|---|---|---|---|")
    for name, mods in GROUPS:
        qs = [q for q in j["mapping"] if mods is None or modality[q] in mods]
        t = [score["text"][q] for q in qs]
        m = [score["multimodal"][q] for q in qs]
        d = [y - x for x, y in zip(t, m, strict=True)]
        lo, hi = boot(d)
        print(
            f"| {name} | {len(qs)} | {sum(t) / len(qs):.2f} | {sum(m) / len(qs):.2f} | "
            f"{sum(d) / len(qs):+.2f} [{lo:+.2f}, {hi:+.2f}] |"
        )
    for mode, c in counts.items():
        print(mode, c)
    for mode in score:
        wrong = [
            q
            for q, sides in j["mapping"].items()
            for s, md in sides.items()
            if md == mode and (j["decisions"].get(q) or {}).get(s) == "wrong"
        ]
        print(f"{mode} wrong: {', '.join(sorted(wrong))}")


if __name__ == "__main__":
    main()

import json
from pathlib import Path

import pytest

from fieldnote.errors import GoldSetError
from fieldnote.eval.holdout import (
    HASH_FILE,
    HOLDOUT_FILE,
    LOG_FILE,
    check_holdout,
    load_sealed_holdout,
    read_log,
    seal_holdout,
)


def row(qid: str, split: str, page: int, verified: str = "rev") -> str:
    return json.dumps(
        {
            "qid": qid,
            "question": "q",
            "answer": "a",
            "answer_type": "short",
            "modality": "text",
            "gold_pages": [{"doc_id": "d", "page_no": page}],
            "gold_regions": [],
            "rationale": "r",
            "author": "a",
            "verified_by": verified,
            "split": split,
        }
    )


def make(tmp_path: Path, holdout: list[str]) -> Path:
    (tmp_path / "questions_dev.jsonl").write_text(row("d1", "dev", 1) + "\n")
    (tmp_path / HOLDOUT_FILE).write_text("".join(h + "\n" for h in holdout))
    return tmp_path


def test_seal_then_guarded_load(tmp_path: Path) -> None:
    g = make(tmp_path, [row("h1", "holdout", 2), row("h2", "holdout", 3)])
    digest = seal_holdout(g)
    assert (g / HASH_FILE).read_text().split()[0] == digest
    assert seal_holdout(g) == digest  # idempotent for an unchanged file
    assert len(load_sealed_holdout(g, "visual")) == 2
    with pytest.raises(GoldSetError, match="already evaluated"):
        load_sealed_holdout(g, "visual")
    assert len(load_sealed_holdout(g, "visual", allow_repeat=True)) == 2
    assert len(load_sealed_holdout(g, "bm25")) == 2
    events = [(e["event"], e.get("config"), e.get("repeat")) for e in read_log(g)]
    assert events == [
        ("sealed", None, None),
        ("loaded", "visual", False),
        ("loaded", "visual", True),
        ("loaded", "bm25", False),
    ]
    assert (g / LOG_FILE).exists()


def test_tampering_is_detected(tmp_path: Path) -> None:
    g = make(tmp_path, [row("h1", "holdout", 2)])
    seal_holdout(g)
    (g / HOLDOUT_FILE).write_text(row("h1", "holdout", 2, verified="other") + "\n")
    with pytest.raises(GoldSetError, match="sealed hash"):
        load_sealed_holdout(g, "visual")
    with pytest.raises(GoldSetError, match="different hash"):
        seal_holdout(g)


def test_load_requires_seal(tmp_path: Path) -> None:
    g = make(tmp_path, [row("h1", "holdout", 2)])
    with pytest.raises(GoldSetError, match="not sealed"):
        load_sealed_holdout(g, "visual")


@pytest.mark.parametrize(
    "line,message",
    [
        (row("h1", "dev", 2), "split 'holdout'"),
        (row("h1", "holdout", 2, verified=""), "unverified"),
        (row("d1", "holdout", 2), "shared with dev"),
        (row("h1", "holdout", 1), "also used by dev"),
    ],
)
def test_unsealable_holdouts(tmp_path: Path, line: str, message: str) -> None:
    g = make(tmp_path, [line])
    with pytest.raises(GoldSetError, match=message):
        check_holdout(g)
    with pytest.raises(GoldSetError):
        seal_holdout(g)
    assert not (g / HASH_FILE).exists()

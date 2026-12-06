from pathlib import Path

import pytest

from fieldnote.errors import GoldSetError
from fieldnote.eval.goldset import load_goldset


def row(qid: str, modality: str, pages: list[dict[str, object]], atype: str = "short") -> str:
    import json

    return json.dumps(
        {
            "qid": qid,
            "question": "q",
            "answer": "a",
            "answer_type": atype,
            "modality": modality,
            "gold_pages": pages,
            "gold_regions": [],
            "rationale": "r",
            "author": "a",
            "verified_by": "b",
            "split": "dev",
        }
    )


PAGE = [{"doc_id": "d", "page_no": 1}]


def test_valid_and_filtered(tmp_path: Path) -> None:
    p = tmp_path / "g.jsonl"
    p.write_text(row("a", "text", PAGE) + "\n" + row("b", "unanswerable", [], "none") + "\n")
    assert len(load_goldset(p)) == 2 and len(load_goldset(p, split="holdout")) == 0


@pytest.mark.parametrize(
    "line",
    [
        row("a", "unanswerable", PAGE, "none"),
        row("a", "text", []),
        row("a", "text", PAGE, "none"),
        row("a", "unanswerable", [], "short"),
    ],
)
def test_invalid_rejected(tmp_path: Path, line: str) -> None:
    p = tmp_path / "g.jsonl"
    p.write_text(line + "\n")
    with pytest.raises(GoldSetError):
        load_goldset(p)


def test_duplicate_qid(tmp_path: Path) -> None:
    p = tmp_path / "g.jsonl"
    p.write_text(row("a", "text", PAGE) + "\n" + row("a", "text", PAGE) + "\n")
    with pytest.raises(GoldSetError):
        load_goldset(p)

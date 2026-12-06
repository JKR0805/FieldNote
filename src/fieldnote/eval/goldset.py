"""Gold set loading and invariant checks."""

from pathlib import Path

from fieldnote.errors import GoldSetError
from fieldnote.schema import GoldQuestion


def validate_question(q: GoldQuestion) -> None:
    if q.modality == "unanswerable":
        if q.gold_pages:
            raise GoldSetError(f"{q.qid}: unanswerable question has gold pages")
        if q.answer_type != "none":
            raise GoldSetError(f"{q.qid}: unanswerable question must have answer_type 'none'")
    else:
        if not q.gold_pages:
            raise GoldSetError(f"{q.qid}: answerable question has no gold pages")
        if q.answer_type == "none":
            raise GoldSetError(f"{q.qid}: answerable question cannot have answer_type 'none'")


def load_goldset(path: str | Path, split: str | None = None) -> list[GoldQuestion]:
    questions: list[GoldQuestion] = []
    seen: set[str] = set()
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        q = GoldQuestion.model_validate_json(line)
        if q.qid in seen:
            raise GoldSetError(f"line {n}: duplicate qid {q.qid}")
        seen.add(q.qid)
        validate_question(q)
        if split is None or q.split == split:
            questions.append(q)
    return questions

from fieldnote.answer.generate import GenResult
from fieldnote.answer.validate import numeric_supported, validate_citations
from fieldnote.schema import EvidenceItem


def ev(i: int, kind: str = "text", text: str = "max 350 kPa") -> EvidenceItem:
    return EvidenceItem(
        evidence_id=f"E{i}",
        kind=kind,
        doc_id="d",
        page_no=i,
        text=text,
        item_id=f"x{i}",  # type: ignore[arg-type]
    )


def test_unknown_dropped_and_all_unknown_empty() -> None:
    cites, dropped = validate_citations(GenResult(evidence_ids=["E1", "E9", "E1"]), [ev(1)])
    assert [c.evidence_id for c in cites] == ["E1"] and dropped == ["E9"]
    cites, dropped = validate_citations(GenResult(evidence_ids=["E7"]), [ev(1)])
    assert cites == [] and dropped == ["E7"]


def test_numeric_supported() -> None:
    assert numeric_supported("350 kPa", [ev(1)]) is True
    assert numeric_supported("360 kPa", [ev(1)]) is False
    assert numeric_supported("350 kPa", [ev(1, kind="image", text="")]) is None
    assert numeric_supported("no digits here", [ev(1)]) is None
    assert numeric_supported("1,200 kPa", [ev(1, text="limit 1200 kPa")]) is True
    # a number with a thousands separator and a decimal is one number
    assert numeric_supported("1,882.5 lb", [ev(1, text="empty weight 1882.5 lb")]) is True
    assert numeric_supported("1,882.5 lb", [ev(1, text="1882 lb and 5 kg")]) is False

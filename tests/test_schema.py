import pytest
from pydantic import ValidationError

from fieldnote.schema import BBox, Cell


def test_bbox_ordering_enforced() -> None:
    BBox(x0=0, y0=0, x1=1, y1=1)
    with pytest.raises(ValidationError):
        BBox(x0=2, y0=0, x1=1, y1=1)


def test_extra_forbidden_and_frozen() -> None:
    with pytest.raises(ValidationError):
        Cell.model_validate({"row": 0, "col": 0, "text": "x", "bogus": 1})
    c = Cell(row=0, col=0, text="x")
    with pytest.raises(ValidationError):
        c.text = "y"  # type: ignore[misc]

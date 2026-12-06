"""Answer normalisation and deterministic matching."""

import re
import unicodedata
from decimal import Decimal, InvalidOperation

_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^[^\w]+|[^\w]+$", "", s)


def _numbers(s: str) -> list[Decimal]:
    out: list[Decimal] = []
    for m in _NUM.findall(unicodedata.normalize("NFKC", s)):
        try:
            out.append(Decimal(m.replace(",", "")))
        except InvalidOperation:
            continue
    return out


def norm_number(s: str) -> Decimal | None:
    """First number in the string, thousands separators and units stripped."""
    nums = _numbers(s)
    return nums[0] if nums else None


def answers_match(pred: str, gold: str, answer_type: str) -> bool | None:
    """True/False for numeric and short answers; None when a human or judge is needed."""
    if answer_type == "numeric":
        g = norm_number(gold)
        return g is not None and g in _numbers(pred)
    if answer_type == "short":
        p, gs = norm_text(pred), norm_text(gold)
        if not gs:
            return False
        return p == gs or re.search(rf"(?<!\w){re.escape(gs)}(?!\w)", p) is not None
    return None

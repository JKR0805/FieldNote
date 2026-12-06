from decimal import Decimal

from fieldnote.eval.normalize import answers_match, norm_number, norm_text


def test_numbers() -> None:
    assert norm_number("1,200 kPa") == norm_number("1200") == Decimal(1200)
    assert answers_match("3.50", "3.5", "numeric") is True
    assert answers_match("The limit is 350 kPa.", "350", "numeric") is True
    assert answers_match("351", "350", "numeric") is False


def test_short_whole_word() -> None:
    assert answers_match("The value is 12", "12", "short") is True
    assert answers_match("The value is 120", "12", "short") is False
    assert answers_match("  Valve A. ", "valve a", "short") is True


def test_free_needs_judge_and_text_norm() -> None:
    assert answers_match("anything", "x", "free") is None
    assert norm_text("  Ｈello   World!! ") == "hello world"

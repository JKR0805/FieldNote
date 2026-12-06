from answer_helpers import make_deps, reply
from fieldnote.answer.pipeline import answer
from fieldnote.answer.sufficiency import SufficiencyConfig
from fieldnote.retrieve.search import SearchConfig

CFG = SearchConfig(use=["bm25"])
BOTH = SufficiencyConfig("both", 0.5)


def run(script, **kw):  # type: ignore[no-untyped-def]
    deps, prov = make_deps(script, **kw)
    return answer("max pressure?", CFG, kw.get("suff", BOTH), "text", deps), prov


def test_success() -> None:
    r, _ = run(lambda s, p: reply())
    assert not r.abstained and r.answer == "350 kPa" and r.citations[0].page_no == 1
    assert r.numeric_supported is True and "search" in r.timings_ms and r.tokens["input"] == 10


def test_low_retrieval_score() -> None:
    r, prov = run(lambda s, p: reply(), score=0.0)
    assert r.abstain_reason == "low_retrieval_score" and prov.calls == 0
    deps, prov = make_deps(lambda s, p: reply(), score=0.1)
    r = answer("q", CFG, BOTH, "text", deps)
    assert r.abstain_reason == "low_retrieval_score" and prov.calls == 0


def test_model_insufficient() -> None:
    r, _ = run(lambda s, p: reply("", [], True))
    assert r.abstain_reason == "model_insufficient"


def test_no_valid_citation() -> None:
    r, _ = run(lambda s, p: reply(ids=["E9"]))
    assert r.abstain_reason == "no_valid_citation"


def test_generation_error() -> None:
    r, prov = run(lambda s, p: "not json at all")
    assert r.abstain_reason == "generation_error" and prov.calls == 2


def test_malformed_then_valid_two_calls() -> None:
    replies = iter(["```oops```", reply()])
    r, prov = run(lambda s, p: next(replies))
    assert not r.abstained and prov.calls == 2


def test_abstention_is_empty() -> None:
    r, _ = run(lambda s, p: reply(ids=["E9"]))
    assert r.abstained and r.answer == "" and r.citations == []

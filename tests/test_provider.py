"""LiteLLMProvider retry and throttle behaviour, with litellm.completion patched (no network)."""

from types import SimpleNamespace
from typing import Any

import httpx
import pytest

litellm = pytest.importorskip("litellm")

from fieldnote.answer import provider as prov_mod
from fieldnote.answer.provider import LiteLLMProvider, TextPart
from fieldnote.errors import ProviderQuotaExhausted


def _reply(text: str = "ok") -> Any:
    return SimpleNamespace(
        model="m-2409",
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=11, completion_tokens=3),
    )


def _rate_limit() -> Exception:
    resp = httpx.Response(429, request=httpx.Request("POST", "http://x"))
    return litellm.RateLimitError("slow down", llm_provider="mistral", model="m", response=resp)


@pytest.fixture
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr(prov_mod.time, "sleep", lambda s: slept.append(s))
    return slept


def test_rate_limit_retried_then_succeeds(
    monkeypatch: pytest.MonkeyPatch, no_sleep: list[float]
) -> None:
    calls = iter([_rate_limit(), _rate_limit(), _reply("fine")])

    def fake(**kw: Any) -> Any:
        r = next(calls)
        if isinstance(r, Exception):
            raise r
        assert kw["temperature"] == 0
        return r

    monkeypatch.setattr(litellm, "completion", fake)
    p = LiteLLMProvider("mistral/m")
    c = p.complete("", [TextPart("hi")], 10)
    assert c.text == "fine" and c.input_tokens == 11 and p.last_model == "m-2409"
    assert no_sleep[:2] == [5, 10]


def test_persistent_rate_limit_raises_quota(
    monkeypatch: pytest.MonkeyPatch, no_sleep: list[float]
) -> None:
    def fake(**kw: Any) -> Any:
        raise _rate_limit()

    monkeypatch.setattr(litellm, "completion", fake)
    with pytest.raises(ProviderQuotaExhausted):
        LiteLLMProvider("mistral/m").complete("", [TextPart("hi")], 10)


def test_empty_model_fails_on_call_not_construction() -> None:
    p = LiteLLMProvider("")  # retrieval-only runtimes build a provider they never call
    with pytest.raises(ValueError):
        p.complete("", [TextPart("hi")], 10)


def test_num_ctx_passed_only_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, Any]] = []

    def fake(**kw: Any) -> Any:
        seen.append(kw)
        return _reply()

    monkeypatch.setattr(litellm, "completion", fake)
    LiteLLMProvider("ollama_chat/m", num_ctx=8192).complete("", [TextPart("hi")], 10)
    LiteLLMProvider("ollama_chat/m").complete("", [TextPart("hi")], 10)
    assert seen[0]["num_ctx"] == 8192 and "num_ctx" not in seen[1]

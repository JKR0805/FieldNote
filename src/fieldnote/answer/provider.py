"""LLM provider abstraction. litellm is imported lazily."""

import base64
import mimetypes
import time
from dataclasses import dataclass
from typing import Any, Protocol

from fieldnote.errors import ProviderQuotaExhausted, ProviderTimeout


@dataclass(frozen=True)
class TextPart:
    text: str


@dataclass(frozen=True)
class ImagePart:
    path: str


Part = TextPart | ImagePart


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int
    output_tokens: int


class LLMProvider(Protocol):
    model_id: str

    def complete(self, system: str, parts: list[Part], max_tokens: int) -> Completion: ...


def build_messages(system: str, parts: list[Part]) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = []
    for p in parts:
        if isinstance(p, TextPart):
            content.append({"type": "text", "text": p.text})
        else:
            mime = mimetypes.guess_type(p.path)[0] or "image/png"
            with open(p.path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
    msgs: list[dict[str, Any]] = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": content})
    return msgs


class LiteLLMProvider:
    """litellm-backed provider.

    ``min_interval_s`` spaces calls out (free tiers limit requests per second or minute).
    Timeouts and connection errors are retried twice with short backoff. Rate-limit errors
    are retried with longer backoff (5, 10, 20, 40 s); if they persist, ProviderQuotaExhausted
    is raised so a resumable job can stop cleanly instead of writing an empty result.
    ``last_model`` records the model name the provider reported on the last reply.
    """

    TIMEOUT_S = 60
    RETRIES = 2
    RATE_LIMIT_BACKOFF_S = (5, 10, 20, 40)
    SERVER_ERROR_BACKOFF_S = (10, 30)

    def __init__(
        self, model: str, min_interval_s: float = 0.0, num_ctx: int | None = None
    ) -> None:
        self.model_id = model
        self.min_interval_s = min_interval_s
        self.num_ctx = num_ctx  # context window for local Ollama models; None = server default
        self.last_model = ""
        self._last_call = 0.0

    def _wait_turn(self) -> None:
        gap = time.monotonic() - self._last_call
        if gap < self.min_interval_s:
            time.sleep(self.min_interval_s - gap)
        self._last_call = time.monotonic()

    def complete(self, system: str, parts: list[Part], max_tokens: int) -> Completion:
        if not self.model_id:
            raise ValueError(
                "no model configured (set FIELDNOTE_GEN_MODEL / FIELDNOTE_CAPTION_MODEL)"
            )
        import litellm
        from litellm.exceptions import (
            APIConnectionError,
            InternalServerError,
            RateLimitError,
            ServiceUnavailableError,
            Timeout,
        )

        messages = build_messages(system, parts)
        extra: dict[str, Any] = {"num_ctx": self.num_ctx} if self.num_ctx else {}
        other_failures = 0
        rate_limited = 0
        while True:
            self._wait_turn()
            try:
                resp = litellm.completion(
                    model=self.model_id,
                    messages=messages,
                    max_tokens=max_tokens,
                    timeout=self.TIMEOUT_S,
                    temperature=0,
                    **extra,
                )
                break
            except RateLimitError as e:
                if rate_limited == len(self.RATE_LIMIT_BACKOFF_S):
                    raise ProviderQuotaExhausted(str(e)) from e
                time.sleep(self.RATE_LIMIT_BACKOFF_S[rate_limited])
                rate_limited += 1
            except Timeout as e:
                if other_failures == self.RETRIES:
                    raise ProviderTimeout(str(e)) from e
                time.sleep(2**other_failures)
                other_failures += 1
            except APIConnectionError:
                if other_failures == self.RETRIES:
                    raise
                time.sleep(2**other_failures)
                other_failures += 1
            except (InternalServerError, ServiceUnavailableError):
                # e.g. a local server running out of GPU memory; give it time to recover
                if other_failures == self.RETRIES:
                    raise
                time.sleep(self.SERVER_ERROR_BACKOFF_S[other_failures])
                other_failures += 1
        self.last_model = str(getattr(resp, "model", "") or "")
        usage = resp.usage
        return Completion(
            text=resp.choices[0].message.content or "",
            input_tokens=int(usage.prompt_tokens),
            output_tokens=int(usage.completion_tokens),
        )

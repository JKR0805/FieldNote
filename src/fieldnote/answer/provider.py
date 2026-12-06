"""LLM provider abstraction. litellm is imported lazily."""

import base64
import mimetypes
import time
from dataclasses import dataclass
from typing import Any, Protocol

from fieldnote.errors import ProviderTimeout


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
    TIMEOUT_S = 60
    RETRIES = 2

    def __init__(self, model: str) -> None:
        self.model_id = model

    def complete(self, system: str, parts: list[Part], max_tokens: int) -> Completion:
        import litellm

        retryable = (litellm.RateLimitError, litellm.APIConnectionError)
        messages = build_messages(system, parts)
        for attempt in range(self.RETRIES + 1):
            try:
                resp = litellm.completion(
                    model=self.model_id,
                    messages=messages,
                    max_tokens=max_tokens,
                    timeout=self.TIMEOUT_S,
                )
                break
            except litellm.Timeout as e:
                if attempt == self.RETRIES:
                    raise ProviderTimeout(str(e)) from e
                time.sleep(2**attempt)
            except retryable:
                if attempt == self.RETRIES:
                    raise
                time.sleep(2**attempt)
        usage = resp.usage
        return Completion(
            text=resp.choices[0].message.content or "",
            input_tokens=int(usage.prompt_tokens),
            output_tokens=int(usage.completion_tokens),
        )

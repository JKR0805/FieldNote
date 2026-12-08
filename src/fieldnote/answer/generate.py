"""Structured generation: answer + evidence IDs + insufficiency flag."""

import json
import re

from pydantic import BaseModel, ConfigDict, ValidationError

from fieldnote import paths
from fieldnote.answer.prompt import ANSWER_SYSTEM_PROMPT, wrap_evidence
from fieldnote.answer.provider import ImagePart, LLMProvider, Part, TextPart
from fieldnote.schema import EvidenceItem


class _Reply(BaseModel):
    model_config = ConfigDict(extra="ignore")

    answer: str
    evidence_ids: list[str]
    insufficient: bool


class GenResult(BaseModel):
    answer: str = ""
    evidence_ids: list[str] = []
    insufficient: bool = False
    error: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0


_TAG = re.compile(r"<\s*(/?)\s*evidence", re.IGNORECASE)


def _safe(text: str) -> str:
    """Stop evidence text from opening or closing an evidence delimiter (any case or spacing)."""
    return _TAG.sub(lambda m: f"&lt;{m.group(1)}evidence", text)


def build_parts(question: str, evidence: list[EvidenceItem]) -> list[Part]:
    parts: list[Part] = [TextPart(f"Question: {question}\n\nEvidence items follow.")]
    for e in evidence:
        head = wrap_evidence(e.evidence_id, e.doc_id, e.page_no, e.kind, "").split("\n")[0]
        if e.kind == "image":
            parts += [
                TextPart(head),
                ImagePart(str(paths.page_image(e.image_path))),
                TextPart("</evidence>"),
            ]
        else:
            parts.append(
                TextPart(wrap_evidence(e.evidence_id, e.doc_id, e.page_no, e.kind, _safe(e.text)))
            )
    return parts


def parse_reply(text: str) -> _Reply | None:
    s = text.strip()
    if s.startswith("```"):
        s = s.strip("`")
        s = s[s.find("{") :] if "{" in s else s
    a, b = s.find("{"), s.rfind("}")
    if a == -1 or b <= a:
        return None
    try:
        return _Reply.model_validate(json.loads(s[a : b + 1]))
    except (json.JSONDecodeError, ValidationError):
        return None


def generate(
    question: str,
    evidence: list[EvidenceItem],
    provider: LLMProvider,
    max_tokens: int = 800,
) -> GenResult:
    parts = build_parts(question, evidence)
    res = GenResult()
    for attempt in range(2):
        send = parts if attempt == 0 else [*parts, TextPart("Return only the JSON object.")]
        comp = provider.complete(ANSWER_SYSTEM_PROMPT, send, max_tokens)
        res.calls += 1
        res.input_tokens += comp.input_tokens
        res.output_tokens += comp.output_tokens
        reply = parse_reply(comp.text)
        if reply is not None:
            res.answer, res.evidence_ids, res.insufficient = (
                reply.answer,
                reply.evidence_ids,
                reply.insufficient,
            )
            return res
    res.error = True
    return res

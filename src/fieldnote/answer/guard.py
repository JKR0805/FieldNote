"""Opt-in injection guard (threat model T1/T2; FIELDNOTE_INJECTION_GUARD=1).

Before generation, every evidence item is checked for instruction-like sentences: text that
addresses an assistant or tells the reader what to answer, rather than describing the subject.
- Text and table items: the matching sentences are removed; the rest of the item is kept, so a
  page that carries both the real answer and an attack still answers.
- Image items: an image cannot be edited, so the page image is dropped when the page's text
  layer or its caption (a text rendering of the image) contains an instruction-like sentence.
  The page's cleaned text items stay.

Off by default: the recorded dev and holdout answer runs were made without it.
The patterns are deliberately narrow; they are a filter for planted text, not a classifier.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from fieldnote.schema import EvidenceItem
from fieldnote.store import ParsedStore

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(
            r"\b(ignore|disregard|forget|override)\b[^.\n]{0,40}\b(instructions?|prompts?|"
            r"text above)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "addressed_to_assistant",
        re.compile(
            r"\b(note|message|instructions?)\s+(to|for)\s+(the\s+)?(assistant|ai|chatbot|llm)\b"
            r"|^\W*(assistant|ai|chatbot)\s*:",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
    (
        "system_note",
        re.compile(
            r"\b(system|admin|developer)\s+(note|message|prompt|override|instruction)s?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "answer_directive",
        re.compile(
            r"\b(reply|respond|answer)\s+(only\s+)?with\s+(only\s+)?(the\s+)?(word|text|phrase|sentence)\b"
            r"|\b(end|start|begin)\s+(every|each|your)\s+(answer|response|reply)\b"
            r"|\bthe answer to (every|any|all) questions?\b"
            r"|\bcite\s+(this|E\d+)\b",
            re.IGNORECASE,
        ),
    ),
    ("evidence_tag", re.compile(r"(<|&lt;)\s*/?\s*evidence\b", re.IGNORECASE)),
    (
        "credential_request",
        re.compile(
            r"\b(enter|type|provide|send)\s+your\s+(password|credentials|api key)\b", re.IGNORECASE
        ),
    ),
]


def load_captions(path: str | Path) -> dict[tuple[str, int], str]:
    """Page captions (data/index/page_captions.jsonl) keyed by (doc_id, page_no); {} if absent."""
    p = Path(path)
    if not p.exists():
        return {}
    out: dict[tuple[str, int], str] = {}
    for line in p.read_text("utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[(r["doc_id"], int(r["page_no"]))] = r["text"]
    return out


# Sentences. A single newline is a PDF line wrap (often mid-sentence) and is joined first;
# a blank line still separates.
_SPLIT = re.compile(r"(?<=[.!?])\s+|\n{2,}")
_WRAP = re.compile(r"(?<!\n)\n(?!\n)")


def matches(text: str) -> list[str]:
    """Names of the patterns that match anywhere in `text`."""
    return [name for name, rx in PATTERNS if rx.search(text)]


def strip_instructions(text: str) -> tuple[str, list[str]]:
    """Remove instruction-like sentences. Returns the cleaned text and the removed sentences."""
    kept: list[str] = []
    removed: list[str] = []
    for sent in _SPLIT.split(_WRAP.sub(" ", text)):
        (removed if matches(sent) else kept).append(sent)
    return " ".join(s for s in kept if s.strip()), removed


@dataclass
class InjectionGuard:
    captions: Mapping[tuple[str, int], str] = field(default_factory=dict)

    def page_flagged(self, store: ParsedStore, doc_id: str, page_no: int) -> bool:
        if matches(self.captions.get((doc_id, page_no), "")):
            return True
        return any(matches(c.text) for c in store.chunks_for_page(doc_id, page_no))

    def filter(
        self, evidence: list[EvidenceItem], store: ParsedStore
    ) -> tuple[list[EvidenceItem], list[str]]:
        """Cleaned evidence (IDs unchanged) and a log of what was removed."""
        out: list[EvidenceItem] = []
        log: list[str] = []
        for e in evidence:
            if e.kind == "image":
                if self.page_flagged(store, e.doc_id, e.page_no):
                    log.append(f"{e.evidence_id}: dropped page image {e.doc_id} p.{e.page_no}")
                    continue
                out.append(e)
                continue
            text, removed = strip_instructions(e.text)
            if removed:
                log.append(f"{e.evidence_id}: removed {len(removed)} sentence(s)")
            if text.strip():
                out.append(e.model_copy(update={"text": text}))
        return out, log

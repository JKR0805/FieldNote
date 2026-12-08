"""Answer-evaluation runs saved as one JSON record with every question's response.

A run answers each gold question through the full pipeline (retrieval, evidence, generator,
citation validation, abstention) and records:

- what produced it: search config, sufficiency settings, generator model, the model name the
  server reported, context window, prompt version and hash, gold-file hash, git state
- every question's response (answer, citations, abstention reason, fused ranking, timings,
  tokens), so failures can be inspected later
- the metrics from `answer_eval.evaluate_answers`

Responses are appended to a `.partial.jsonl` file as they arrive, so an interrupted run
resumes where it stopped. The git state is passed in by the caller, so it can be captured
before a holdout load writes to the access log.
"""

import hashlib
import json
import os
import subprocess
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fieldnote.answer.prompt import ANSWER_PROMPT_VERSION, ANSWER_SYSTEM_PROMPT
from fieldnote.eval.answer_eval import evaluate_answers
from fieldnote.eval.normalize import answers_match
from fieldnote.schema import GoldQuestion, QueryResponse

Mode = Literal["text", "multimodal"]


@dataclass(frozen=True)
class GitState:
    commit: str
    dirty: bool


def git_state() -> GitState:
    """Commit and dirty flag of the working tree (untracked files count as dirty)."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True, text=True, check=True
        ).stdout.strip()
        return GitState(commit, bool(status))
    except (OSError, subprocess.SubprocessError):
        return GitState("unknown", True)


def ollama_digest(model_id: str) -> str | None:
    """Digest of a local Ollama model (`ollama_chat/name:tag`), or None if unavailable."""
    if not model_id.startswith(("ollama/", "ollama_chat/")):
        return None
    name = model_id.split("/", 1)[1]
    base = os.environ.get("OLLAMA_API_BASE", "http://127.0.0.1:11434").rstrip("/")
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=3) as r:
            tags = json.load(r)
    except (OSError, ValueError):
        return None
    for m in tags.get("models", []):
        if m.get("name") == name or m.get("model") == name:
            return str(m.get("digest", ""))[:12] or None
    return None


def ollama_unload(model_id: str) -> None:
    """Ask a local Ollama server to unload the model now (frees its GPU memory)."""
    if not model_id.startswith(("ollama/", "ollama_chat/")):
        return
    base = os.environ.get("OLLAMA_API_BASE", "http://127.0.0.1:11434").rstrip("/")
    body = json.dumps({"model": model_id.split("/", 1)[1], "keep_alive": 0}).encode()
    req = urllib.request.Request(f"{base}/api/generate", body, {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=30).close()
    except OSError:
        pass  # server not running: nothing is loaded


def run_name(config_name: str, mode: Mode, split: str) -> str:
    return f"answers_{config_name}_{mode}_{split}"


def pending(questions: list[GoldQuestion], out_dir: Path, name: str) -> list[GoldQuestion]:
    """Questions not yet answered in this run's partial file."""
    partial = out_dir / f"{name}.partial.jsonl"
    if not partial.exists():
        return list(questions)
    lines = partial.read_text("utf-8").splitlines()
    done = {json.loads(line)["qid"] for line in lines if line.strip()}
    return [q for q in questions if q.qid not in done]


def _slim(resp: QueryResponse) -> dict[str, Any]:
    """The response without per-source candidate lists (the fused ranking is kept)."""
    d = resp.model_dump(mode="json")
    d["retrieved"] = {"fused": d["retrieved"].get("fused", [])}
    return d


def _correct(q: GoldQuestion, resp: QueryResponse) -> bool | None:
    if q.modality == "unanswerable":
        return resp.abstained
    if q.answer_type not in ("numeric", "short"):
        return None  # free-text answers are judged by hand
    return not resp.abstained and answers_match(resp.answer, q.answer, q.answer_type)


def run_answers(
    questions: list[GoldQuestion],
    answer_fn: Callable[[str], QueryResponse],
    *,
    out_dir: Path,
    config_name: str,
    mode: Mode,
    split: str,
    code: GitState,
    meta: dict[str, Any],
    gold_sha256: str,
    progress: Callable[[str], None] | None = None,
) -> Path:
    """Answer every question (resuming from a partial file) and write the run record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    name = run_name(config_name, mode, split)
    partial = out_dir / f"{name}.partial.jsonl"
    done: dict[str, QueryResponse] = {}
    if partial.exists():
        for line in partial.read_text("utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["qid"]] = QueryResponse.model_validate(row["response"])
    with partial.open("a", encoding="utf-8", newline="\n") as f:
        for i, q in enumerate(questions, 1):
            if q.qid in done:
                continue
            resp = answer_fn(q.question)
            done[q.qid] = resp
            f.write(json.dumps({"qid": q.qid, "response": _slim(resp)}, ensure_ascii=False) + "\n")
            f.flush()
            if progress:
                state = resp.abstain_reason or "answered"
                progress(f"{i}/{len(questions)} {q.qid} {state}")

    metrics = evaluate_answers(questions, done)
    created = datetime.now(UTC).isoformat(timespec="seconds")
    record = {
        "name": name,
        "created_at": created,
        "split": split,
        "mode": mode,
        "config_name": config_name,
        "code": {"commit": code.commit, "dirty": code.dirty},
        "gold_sha256": gold_sha256,
        **meta,
        "answer_prompt": {
            "version": ANSWER_PROMPT_VERSION,
            "sha256": hashlib.sha256(ANSWER_SYSTEM_PROMPT.encode()).hexdigest()[:16],
        },
        "metrics": metrics.model_dump(mode="json"),
        "per_question": [
            {
                "qid": q.qid,
                "modality": q.modality,
                "answer_type": q.answer_type,
                "question": q.question,
                "gold_answer": q.answer,
                "gold_pages": [[p.doc_id, p.page_no] for p in q.gold_pages],
                "correct": _correct(q, done[q.qid]),
                "response": _slim(done[q.qid]),
            }
            for q in questions
        ],
    }
    stamp = created.replace(":", "").replace("-", "")[:15]
    out = out_dir / f"{name}_{stamp}.json"
    out.write_text(json.dumps(record, indent=1, ensure_ascii=False), "utf-8")
    partial.unlink()
    return out

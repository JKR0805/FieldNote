"""Sealing and guarded access for the holdout split.

Sealing records the SHA-256 of `questions_holdout.jsonl` in `holdout.sha256` and appends a
`sealed` event to `holdout_access.log`. Loading the holdout afterwards verifies that hash,
logs every pass, and refuses a second pass of the same configuration unless explicitly
overridden (the override is logged too). The hash proves the file was not edited after
sealing; it cannot prove nobody looked at it.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fieldnote.errors import GoldSetError
from fieldnote.eval.goldset import load_goldset
from fieldnote.schema import GoldQuestion

HOLDOUT_FILE = "questions_holdout.jsonl"
DEV_FILE = "questions_dev.jsonl"
HASH_FILE = "holdout.sha256"
LOG_FILE = "holdout_access.log"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _log(gold_dir: Path, event: str, **fields: Any) -> None:
    entry = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "event": event, **fields}
    with (gold_dir / LOG_FILE).open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_log(gold_dir: Path) -> list[dict[str, Any]]:
    path = gold_dir / LOG_FILE
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _gold_pages(questions: list[GoldQuestion]) -> set[tuple[str, int]]:
    return {(g.doc_id, g.page_no) for q in questions for g in q.gold_pages}


def check_holdout(gold_dir: Path) -> list[GoldQuestion]:
    """Validate the unsealed holdout file against the invariants required before sealing."""
    holdout = load_goldset(gold_dir / HOLDOUT_FILE)
    dev = load_goldset(gold_dir / DEV_FILE)
    if not holdout:
        raise GoldSetError("holdout file has no questions")
    if any(q.split != "holdout" for q in holdout):
        raise GoldSetError("every holdout row must have split 'holdout'")
    unverified = [q.qid for q in holdout if not q.verified_by.strip()]
    if unverified:
        raise GoldSetError(f"unverified holdout rows: {', '.join(unverified)}")
    clash = {q.qid for q in holdout} & {q.qid for q in dev}
    if clash:
        raise GoldSetError(f"qids shared with dev: {', '.join(sorted(clash))}")
    pages = sorted(_gold_pages(holdout) & _gold_pages(dev))
    if pages:
        raise GoldSetError(f"holdout gold pages also used by dev: {pages[:5]}")
    return holdout


def seal_holdout(gold_dir: Path) -> str:
    """Validate, hash and seal the holdout. Refuses to re-seal a changed file."""
    check_holdout(gold_dir)
    path = gold_dir / HOLDOUT_FILE
    digest = file_sha256(path)
    hash_path = gold_dir / HASH_FILE
    if hash_path.exists():
        recorded = hash_path.read_text(encoding="utf-8").split()[0]
        if recorded != digest:
            raise GoldSetError("holdout is already sealed with a different hash; will not re-seal")
        return digest
    hash_path.write_text(f"{digest}  {HOLDOUT_FILE}\n", encoding="utf-8", newline="\n")
    _log(gold_dir, "sealed", sha256=digest, questions=len(load_goldset(path)))
    return digest


def verify_seal(gold_dir: Path) -> str:
    hash_path = gold_dir / HASH_FILE
    if not hash_path.exists():
        raise GoldSetError("holdout is not sealed (no holdout.sha256)")
    recorded = hash_path.read_text(encoding="utf-8").split()[0]
    actual = file_sha256(gold_dir / HOLDOUT_FILE)
    if recorded != actual:
        raise GoldSetError("holdout file does not match its sealed hash; refusing to load")
    return actual


def load_sealed_holdout(
    gold_dir: Path, config: str, *, allow_repeat: bool = False
) -> list[GoldQuestion]:
    """Load the holdout for one evaluation pass of `config`, recording the access."""
    digest = verify_seal(gold_dir)
    passes = [e for e in read_log(gold_dir) if e["event"] == "loaded" and e.get("config") == config]
    if passes and not allow_repeat:
        raise GoldSetError(
            f"holdout was already evaluated for config '{config}' at {passes[-1]['at']}; "
            "one pass per configuration (use --allow-repeat to override; it is logged)"
        )
    _log(gold_dir, "loaded", config=config, sha256=digest, repeat=bool(passes))
    return load_goldset(gold_dir / HOLDOUT_FILE, "holdout")

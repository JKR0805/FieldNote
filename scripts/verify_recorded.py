"""Run the opt-in answer verifier over recorded answers and compare with the human judgements.

Usage: python scripts/verify_recorded.py JUDGEMENTS.json RUNS_DIR OUT.json

For every non-declined answer in the two runs named in the judgements file, rebuild the cited
evidence items from the recorded retrieval list (evidence building is deterministic), call
`fieldnote.answer.verify.verify` with the real model, and record its flags next to the human
verdict. Answers are not regenerated, so this measures the verifier alone: how many answers
judged correct it would reject (the cost), and how many wrong answers and invented answers to
unanswerable questions it would reject (the benefit).

Needs FIELDNOTE_GEN_MODEL (and FIELDNOTE_GEN_NUM_CTX for page images).
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

from fieldnote import paths
from fieldnote.answer.evidence import build_evidence
from fieldnote.answer.provider import LiteLLMProvider
from fieldnote.answer.verify import VERIFY_PROMPT_VERSION, verify
from fieldnote.schema import Candidate
from fieldnote.settings import load_settings
from fieldnote.store import load_disk_store


def main() -> None:
    jpath, runs_dir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    s = load_settings()
    if not s.gen_model:
        raise SystemExit("set FIELDNOTE_GEN_MODEL")
    provider = LiteLLMProvider(s.gen_model, num_ctx=s.gen_num_ctx)
    store = load_disk_store(paths.parsed_dir())
    j = json.loads(jpath.read_text("utf-8"))
    rows = []
    for name in j["runs"]:
        run = json.loads((runs_dir / name).read_text("utf-8"))
        mode = run["mode"]
        for x in run["per_question"]:
            resp = x["response"]
            if resp["abstained"]:
                continue
            if x["modality"] == "unanswerable":
                human = "unanswerable_answered"
            else:
                side = next(k for k, m in j["mapping"][x["qid"]].items() if m == mode)
                human = (j["decisions"].get(x["qid"]) or {}).get(side, "unjudged")
            fused = [Candidate(**c) for c in resp["retrieved"]["fused"]]
            ev = {e.evidence_id: e for e in build_evidence(fused, store, mode)}
            cited = [ev[c["evidence_id"]] for c in resp["citations"] if c["evidence_id"] in ev]
            t0 = time.time()
            v = verify(x["question"], resp["answer"], cited, provider)
            rows.append(
                {
                    "qid": x["qid"],
                    "mode": mode,
                    "human": human,
                    "rejected": not v.ok,
                    "relies_on_instruction": v.relies_on_instruction,
                    "supported": v.supported,
                    "error": v.error,
                    "seconds": round(time.time() - t0, 1),
                }
            )
            print(x["qid"], mode, human, "REJECT" if not v.ok else "pass", flush=True)
    summary: dict[str, dict[str, str]] = {}
    for mode in ("text", "multimodal"):
        c = Counter((r["human"], r["rejected"]) for r in rows if r["mode"] == mode)
        summary[mode] = {
            h: f"{c[(h, True)]} of {c[(h, True)] + c[(h, False)]} rejected"
            for h in ("correct", "partly", "wrong", "unanswerable_answered")
        }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "judgements": jpath.name,
                "runs": j["runs"],
                "model": s.gen_model,
                "verify_prompt": VERIFY_PROMPT_VERSION,
                "summary": summary,
                "rows": rows,
            },
            indent=1,
        ),
        "utf-8",
    )
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

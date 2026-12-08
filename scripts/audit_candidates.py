"""Download candidate PDFs and produce raw audit evidence (hash, pages, rights-marker scan).

Output is evidence for a human decision, not a decision. Run isolated: python -I.
Writes data/pdfs/<doc_id>.pdf (git-ignored) and data/audit/audit_raw.jsonl.
"""

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

import httpx
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
UA = "Mozilla/5.0 (compatible; fieldnote-corpus-audit/0.1)"

MARKERS = {
    "copyright": re.compile(r"(?:©|\(c\)\s*\d{4}|copyright)", re.IGNORECASE),
    "permission": re.compile(
        r"(?:used with permission|with permission|by permission|reprinted|reproduced (?:with|by)|"
        r"permission (?:of|from))",
        re.IGNORECASE,
    ),
    "courtesy": re.compile(r"courtesy(?: of|:)", re.IGNORECASE),
    "trademark": re.compile(r"(?:®|™|registered trademark)", re.IGNORECASE),
}
AGENCY = re.compile(
    r"(Federal Aviation Administration|Department of Transportation|National Institute of "
    r"Standards|Department of Commerce|National Aeronautics and Space|Department of Energy|"
    r"Geological Survey|Department of the Interior|Army Corps of Engineers|Marshall Space Flight)",
    re.IGNORECASE,
)


def snippet(text: str, m: re.Match[str], width: int = 70) -> str:
    s = max(0, m.start() - width)
    return re.sub(r"\s+", " ", text[s : m.end() + width]).strip()


def audit(path: Path) -> dict[str, object]:
    out: dict[str, object] = {}
    with pymupdf.open(str(path)) as doc:
        out["pages"] = doc.page_count
        out["meta_title"] = (doc.metadata or {}).get("title", "")
        out["meta_author"] = (doc.metadata or {}).get("author", "")
        front = " ".join(doc[i].get_text("text") for i in range(min(4, doc.page_count)))
        out["front_text"] = re.sub(r"\s+", " ", front)[:700]
        out["agencies_on_front"] = sorted({m.group(1).lower() for m in AGENCY.finditer(front)})
        counts: dict[str, int] = {k: 0 for k in MARKERS}
        pages: dict[str, list[int]] = {k: [] for k in MARKERS}
        snips: dict[str, list[str]] = {k: [] for k in MARKERS}
        scanned = 0
        for i in range(doc.page_count):
            t = doc[i].get_text("text")
            if len(t.strip()) < 20:
                scanned += 1
            for k, rx in MARKERS.items():
                for m in rx.finditer(t):
                    counts[k] += 1
                    if i + 1 not in pages[k]:
                        pages[k].append(i + 1)
                    if len(snips[k]) < 6:
                        snips[k].append(f"p{i + 1}: {snippet(t, m)}")
        out["marker_counts"] = counts
        out["marker_pages"] = {k: v[:40] for k, v in pages.items()}
        out["marker_snippets"] = snips
        out["scanned_pages"] = scanned
    return out


def main() -> int:
    pdfs = ROOT / "data" / "pdfs"
    pdfs.mkdir(parents=True, exist_ok=True)
    out_path = ROOT / "data" / "audit" / "audit_raw.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    with open(ROOT / "configs" / "corpus_candidates.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    done: dict[str, dict[str, object]] = {}
    if out_path.exists():
        for ln in out_path.read_text("utf-8").splitlines():
            r = json.loads(ln)
            done[r["doc_id"]] = r
    with httpx.Client(follow_redirects=True, timeout=180, headers={"User-Agent": UA}) as client:
        for row in rows:
            did = row["doc_id"]
            if (only and did not in only) or done.get(did, {}).get("status") == "ok":
                continue
            rec: dict[str, object] = {
                "doc_id": did,
                "publisher": row["publisher"],
                "url": row["url"],
            }
            target = pdfs / f"{did}.pdf"
            try:
                if not target.exists():
                    r = client.get(row["url"])
                    rec["http_status"] = r.status_code
                    rec["final_url"] = str(r.url)
                    if r.status_code != 200 or not r.content.startswith(b"%PDF"):
                        rec["status"] = "download_failed"
                        done[did] = rec
                        print(did, "FAILED", r.status_code, flush=True)
                        continue
                    target.write_bytes(r.content)
                data = target.read_bytes()
                rec["bytes"] = len(data)
                rec["sha256"] = hashlib.sha256(data).hexdigest()
                rec.update(audit(target))
                rec["status"] = "ok"
                print(did, "ok", rec["pages"], "pages", rec["marker_counts"], flush=True)
            except Exception as e:  # noqa: BLE001 - record any failure and continue
                rec["status"] = "error"
                rec["error"] = f"{type(e).__name__}: {e}"
                print(did, "ERROR", rec["error"], flush=True)
            done[did] = rec
            out_path.write_text(
                "".join(json.dumps(v) + "\n" for v in done.values()), encoding="utf-8"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())

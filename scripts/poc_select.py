"""Score every corpus page for 'table-ness' and 'schematic-ness' to shortlist hard pages."""

import csv
import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
NUM = re.compile(r"[-+]?\d[\d,]*\.?\d*")


def main() -> int:
    with open(ROOT / "CORPUS_MANIFEST.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        with pymupdf.open(str(ROOT / "data" / "pdfs" / f"{r['doc_id']}.pdf")) as doc:
            for i in range(doc.page_count):
                p = doc[i]
                text = p.get_text("text")
                lines = [ln for ln in text.splitlines() if ln.strip()]
                numeric_lines = sum(1 for ln in lines if len(NUM.findall(ln)) >= 3)
                d = p.get_text("dict")
                small = sum(
                    1
                    for b in d["blocks"]
                    if b["type"] == 0
                    for ln in b["lines"]
                    for s in ln["spans"]
                    if s["size"] < 8 and s["text"].strip()
                )
                try:
                    n_draw = len(p.get_cdrawings())
                except Exception:  # noqa: BLE001
                    n_draw = 0
                out.append(
                    {
                        "doc_id": r["doc_id"],
                        "page": i + 1,
                        "chars": len(text),
                        "numeric_lines": numeric_lines,
                        "small_spans": small,
                        "drawings": n_draw,
                        "images": len(p.get_images()),
                    }
                )
    (ROOT / "data" / "poc" / "page_stats.json").write_text(json.dumps(out), encoding="utf-8")
    print(len(out), "pages scored")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Run Docling on single-page PDFs; meant for the separate .venv-docling (no fieldnote import).

Usage: .venv-docling/Scripts/python scripts/docling_runner.py IN_DIR OUT.jsonl

For each IN_DIR/*.pdf writes one JSON line: page key (file stem), seconds, the document as
Markdown (reading order), item label counts, and each table as a grid of cell texts.
The converter is built once; the first page's time includes model loading and is flagged.
"""

import json
import sys
import time
from pathlib import Path


def main() -> None:
    from docling.document_converter import DocumentConverter

    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    conv = DocumentConverter()
    with out.open("w", encoding="utf-8") as f:
        for i, pdf in enumerate(sorted(src.glob("*.pdf"))):
            t = time.perf_counter()
            doc = conv.convert(str(pdf)).document
            secs = time.perf_counter() - t
            labels: dict[str, int] = {}
            for item, _ in doc.iterate_items():
                lab = str(getattr(item, "label", "?")).split(".")[-1].lower()
                labels[lab] = labels.get(lab, 0) + 1
            tables = []
            for tb in doc.tables:
                d = tb.data
                grid = [["" for _ in range(d.num_cols)] for _ in range(d.num_rows)]
                for c in d.table_cells:
                    grid[c.start_row_offset_idx][c.start_col_offset_idx] = c.text
                tables.append(grid)
            row = {
                "key": pdf.stem,
                "secs": round(secs, 2),
                "first": i == 0,
                "markdown": doc.export_to_markdown(),
                "labels": labels,
                "tables": tables,
            }
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{pdf.stem} {secs:.1f}s tables={len(tables)}", flush=True)


if __name__ == "__main__":
    main()

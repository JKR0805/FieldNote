"""PyMuPDF vs Docling on 30 sampled pages (plan task 1.5).

    python scripts/parser_compare.py sample     # pick pages, write one-page PDFs
    python scripts/parser_compare.py pymupdf    # run the PyMuPDF parser and find_tables
    .venv-docling/Scripts/python scripts/docling_runner.py data/parser_cmp/pdfs data/parser_cmp/docling.jsonl
    python scripts/parser_compare.py review     # side-by-side HTML for a human judgement

Sample (seed 0): 8 dev table evidence pages, 8 dev figure evidence pages, 8 random corpus
pages, 4 pages of the scanned USGS TWRI 3-A13 and 2 image-only chart pages. Dev pages only;
the holdout is not read. Docling runs in its own environment (it would downgrade typer here).
"""

import base64
import html
import json
import random
import sys
import time

import pymupdf

from fieldnote import paths
from fieldnote.ingest.parse_pymupdf import parse
from fieldnote.ingest.tables_pymupdf import extract_tables

ROOT = paths.data_dir() / "parser_cmp"
PDFS = ROOT / "pdfs"
IMAGE_ONLY = [("doe-hdbk-1012-v1", 131), ("doe-hdbk-1012-v1", 119)]


def key(doc_id: str, page_no: int) -> str:
    return f"{doc_id}__p{page_no:04d}"


def unkey(k: str) -> tuple[str, int]:
    d, p = k.rsplit("__p", 1)
    return d, int(p)


def sample() -> None:
    rng = random.Random(0)
    gold: dict[str, list[tuple[str, int]]] = {"table": [], "figure": []}
    for line in (paths.gold_dir() / "questions_dev.jsonl").read_text("utf-8").splitlines():
        q = json.loads(line)
        if q["modality"] in gold:
            gold[q["modality"]] += [(g["doc_id"], g["page_no"]) for g in q["gold_pages"]]
    pages = []
    for f in sorted(paths.parsed_dir().glob("*/pages.jsonl")):
        pages += [json.loads(x) for x in f.read_text("utf-8").splitlines() if x.strip()]
    texty = [(p["doc_id"], p["page_no"]) for p in pages if not p["is_scanned"]]
    usgs = [(p["doc_id"], p["page_no"]) for p in pages if p["doc_id"] == "usgs-twri3-a13"]
    picked: list[tuple[str, str, int]] = []
    seen: set[tuple[str, int]] = set()

    def take(group: str, pool: list[tuple[str, int]], n: int) -> None:
        pool = sorted(set(pool) - seen)
        for d, p in rng.sample(pool, n):
            picked.append((group, d, p))
            seen.add((d, p))

    take("table", gold["table"], 8)
    take("figure", gold["figure"], 8)
    take("random", texty, 8)
    take("scanned", usgs, 4)
    for d, p in IMAGE_ONLY:
        picked.append(("image-only", d, p))
    PDFS.mkdir(parents=True, exist_ok=True)
    for _, d, p in picked:
        with pymupdf.open(str(paths.pdfs_dir() / f"{d}.pdf")) as src:
            one = pymupdf.open()
            one.insert_pdf(src, from_page=p - 1, to_page=p - 1)
            one.save(str(PDFS / f"{key(d, p)}.pdf"))
    rows = [{"group": g, "key": key(d, p)} for g, d, p in picked]
    (ROOT / "sample.json").write_text(json.dumps(rows, indent=1), "utf-8")
    print(f"{len(rows)} pages -> {PDFS}")


def run_pymupdf() -> None:
    out = (ROOT / "pymupdf.jsonl").open("w", encoding="utf-8")
    for row in json.loads((ROOT / "sample.json").read_text("utf-8")):
        pdf = PDFS / f"{row['key']}.pdf"
        t = time.perf_counter()
        blocks = parse(pdf, "x")
        t_text = time.perf_counter() - t
        t = time.perf_counter()
        tables = extract_tables(pdf, "x")
        t_tab = time.perf_counter() - t
        grids = []
        for tb in tables:
            g = [["" for _ in range(tb.n_cols)] for _ in range(tb.n_rows)]
            for c in tb.cells:
                g[c.row][c.col] = c.text
            grids.append(g)
        text = "\n\n".join(b.text for b in blocks if b.text)
        rec = {"key": row["key"], "secs_text": round(t_text, 3), "secs_tables": round(t_tab, 2)}
        rec |= {"text": text, "n_blocks": len(blocks), "tables": grids}
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{row['key']} text {t_text:.2f}s tables {t_tab:.1f}s n={len(grids)}", flush=True)
    out.close()


def _grid(g: list[list[str]]) -> str:
    rows = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in g)
    return f"<table>{rows}</table>"


TEMPLATE = """<!doctype html><meta charset="utf-8"><title>Parser comparison</title>
<style>
body{font:14px system-ui;margin:0;background:#f4f4f2;color:#222}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ccc;padding:8px 16px;z-index:5;
display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.card{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin:14px;padding:12px;background:#fff;
border:1px solid #ccc;border-radius:6px}.done{border-left:6px solid #2a8a3c}
img{width:100%;border:1px solid #bbb;cursor:zoom-in}img.big{position:fixed;inset:0;margin:auto;height:96vh;
width:auto;z-index:9;background:#fff;cursor:zoom-out}
.out{white-space:pre-wrap;max-height:75vh;overflow:auto;border:1px solid #ddd;padding:8px;background:#fafafa;
font:13px/1.4 system-ui}
table{border-collapse:collapse;font-size:12px;margin:6px 0}td{border:1px solid #bbb;padding:2px 4px}
h4{margin:2px 0 6px}.meta{color:#666;font-size:12px}.q{margin-top:8px}.q b{display:block;font-size:13px}
.q label{margin-right:10px}
</style>
<header><b>Parser comparison</b> <span id="count"></span>
<label>Your name <input id="who" style="width:170px"></label>
<button onclick="exportJson()">Export decisions</button>
<span class="meta">Middle: PyMuPDF text blocks in order, then find_tables grids. Right: Docling
Markdown (its tables are inside the Markdown). Judge reading order, table fidelity and whether
text is missing.</span></header><main id="m"></main>
<script>
const ITEMS = __ITEMS__;
const QS = [["order","Reading order"],["tables","Tables (if any)"],["missing","Text missing or garbled"]];
const OPTS = [["pymupdf","PyMuPDF better"],["docling","Docling better"],["same","About the same"],["na","N/A"]];
const KEY = "fieldnote-parser-cmp", st = JSON.parse(localStorage.getItem(KEY) || "{}");
const who = document.getElementById("who"); who.value = st.__who || "";
who.oninput = () => { st.__who = who.value; save(); };
function save(){ localStorage.setItem(KEY, JSON.stringify(st)); count(); }
function full(id){ return QS.every(([q]) => (st[id]||{})[q]); }
function count(){ document.getElementById("count").textContent =
  ITEMS.filter(i => full(i.id)).length + " / " + ITEMS.length + " judged"; }
const m = document.getElementById("m");
ITEMS.forEach((it, k) => {
  const d = st[it.id] = st[it.id] || {}; const c = document.createElement("div");
  c.className = "card" + (full(it.id) ? " done" : "");
  c.innerHTML = `<div><div class="meta">${k+1}. ${it.id} · ${it.group}</div>
    <img src="${it.img}" onclick="this.classList.toggle('big')">
    ${QS.map(([q, t]) => `<div class="q"><b>${t}</b>${OPTS.map(([v, l]) =>
      `<label><input type="radio" name="${it.id}-${q}" value="${v}" ${d[q]===v?"checked":""}> ${l}</label>`
    ).join("")}</div>`).join("")}
    <input placeholder="Note" style="width:100%;margin-top:8px" value="${(d.note||"").replace(/"/g,"&quot;")}"></div>
    <div><h4>PyMuPDF <span class="meta">${it.pm_meta}</span></h4><div class="out">${it.pm}</div></div>
    <div><h4>Docling <span class="meta">${it.dl_meta}</span></h4><div class="out">${it.dl}</div></div>`;
  c.querySelectorAll("input[type=radio]").forEach(r => r.onchange = () => {
    d[r.name.split("-").pop()] = r.value; save(); c.className = "card" + (full(it.id) ? " done" : ""); });
  c.querySelector("input[placeholder]").oninput = e => { d.note = e.target.value; save(); };
  m.appendChild(c);
});
count();
function exportJson(){
  if (!who.value.trim()) { alert("Enter your name first."); return; }
  const out = {reviewer: who.value.trim(), exported: new Date().toISOString(),
    decisions: Object.fromEntries(ITEMS.map(i => [i.id, st[i.id]]))};
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: "application/json"}));
  a.download = "parser_comparison.json"; a.click();
}
</script>
"""


def review() -> None:
    sample_rows = json.loads((ROOT / "sample.json").read_text("utf-8"))

    def load(name: str) -> dict[str, dict[str, object]]:
        lines = (ROOT / name).read_text("utf-8").splitlines()
        return {r["key"]: r for r in (json.loads(x) for x in lines if x.strip())}

    pm, dl = load("pymupdf.jsonl"), load("docling.jsonl")
    items = []
    for row in sample_rows:
        k = row["key"]
        d, p = unkey(k)
        a, b = pm[k], dl[k]
        img = paths.pages_dir() / d / f"{p:04d}.png"
        grids = "".join(_grid(g) for g in a["tables"]) or "<i>none found</i>"  # type: ignore[union-attr]
        pm_html = (
            "<b>1. Text blocks, in PyMuPDF reading order</b>"
            " (table cells appear here as plain lines)\n\n"
            + html.escape(str(a["text"]))
            + "\n\n<b>2. find_tables grids</b> (a separate step; used by the table index)"
            + grids
        )
        items.append(
            {
                "id": k,
                "group": row["group"],
                "img": "data:image/png;base64," + base64.b64encode(img.read_bytes()).decode(),
                "pm": pm_html,
                "pm_meta": f"{a['secs_text']}s text + {a['secs_tables']}s tables, "
                f"{len(a['tables'])} tables",  # type: ignore[arg-type]
                "dl": html.escape(str(b["markdown"])),
                "dl_meta": f"{b['secs']}s, {len(b['tables'])} tables",  # type: ignore[arg-type]
            }
        )
    out = ROOT / "review.html"
    out.write_text(TEMPLATE.replace("__ITEMS__", json.dumps(items)), "utf-8")
    print(f"{len(items)} pages -> {out}")


if __name__ == "__main__":
    {"sample": sample, "pymupdf": run_pymupdf, "review": review}[sys.argv[1]]()

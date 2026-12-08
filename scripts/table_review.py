"""Build a self-contained HTML page for hand-checking extracted tables (plan task 1.4).

Usage: python scripts/table_review.py OUT.html [--n 20] [--seed 0]

Samples N tables (seeded) from data/parsed/*/tables_pymupdf.jsonl. Each card shows the page image
next to the extracted cell grid. The reviewer gives a verdict (Correct / Minor errors / Wrong)
and ticks the error types seen, then exports a JSON file with their name.
"""

import argparse
import base64
import html
import json
import random
from pathlib import Path

from fieldnote import paths
from fieldnote.ingest.tables_pymupdf import table_page
from fieldnote.schema import Table

ERRORS = [
    ("not_table", "Not a table (layout box, form, text frame)"),
    ("split_cols", "Columns split or misaligned"),
    ("merged", "Cells merged that should be separate"),
    ("missing", "Rows or columns missing"),
    ("header", "Header row wrong or missing"),
    ("text", "Cell text garbled or wrong"),
    ("partial", "Only part of a larger table"),
]

TEMPLATE = """<!doctype html><meta charset="utf-8"><title>Table hand-check</title>
<style>
body{font:15px system-ui;margin:0;background:#f4f4f2;color:#222}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ccc;padding:8px 16px;z-index:5;
display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.card{display:grid;grid-template-columns:minmax(360px,1fr) 1fr;gap:16px;margin:16px;padding:14px;
background:#fff;border:1px solid #ccc;border-radius:6px}
.card.ok{border-left:6px solid #2a8a3c}.card.minor{border-left:6px solid #d90}
.card.wrong{border-left:6px solid #b33}
img{width:100%;border:1px solid #bbb;cursor:zoom-in}img.big{position:fixed;inset:0;margin:auto;
height:96vh;width:auto;z-index:9;background:#fff;cursor:zoom-out}
.grid{overflow:auto;max-height:70vh;border:1px solid #ddd}
table{border-collapse:collapse;font-size:13px}td{border:1px solid #bbb;padding:3px 6px;vertical-align:top}
tr:first-child td{background:#eef}
.meta{color:#666;font-size:13px}button{font:inherit;padding:5px 12px;margin:8px 6px 0 0;cursor:pointer}
.on-ok{background:#2a8a3c;color:#fff}.on-minor{background:#d90;color:#fff}.on-wrong{background:#b33;color:#fff}
label.e{display:block;font-size:14px}input[type=text]{width:100%;box-sizing:border-box;font:inherit;margin-top:8px}
</style>
<header><b>Table hand-check</b> <span id="count"></span>
<label>Your name <input id="who" type="text" style="width:180px"></label>
<button onclick="exportJson()">Export decisions</button>
<span class="meta">Compare the grid (right; first row shaded) with the table on the page.
Correct = every cell right. Minor = small slips, still usable. Wrong = unusable or not a table.</span>
</header><main id="m"></main>
<script>
const ITEMS = __ITEMS__, ERRS = __ERRS__;
const KEY = "fieldnote-table-check";
const st = JSON.parse(localStorage.getItem(KEY) || "{}");
const who = document.getElementById("who"); who.value = st.__who || "";
who.oninput = () => { st.__who = who.value; save(); };
function save(){ localStorage.setItem(KEY, JSON.stringify(st)); count(); }
function count(){ const n = ITEMS.filter(i => st[i.id] && st[i.id].v).length;
  document.getElementById("count").textContent = n + " / " + ITEMS.length + " checked"; }
const m = document.getElementById("m");
ITEMS.forEach((it, k) => {
  const d = st[it.id] = st[it.id] || {errors: []}; const c = document.createElement("div");
  c.innerHTML = `<div><img src="${it.img}" onclick="this.classList.toggle('big')"></div>
  <div><div class="meta">${k+1}. ${it.page} · ${it.id} · ${it.shape}</div>
  <div class="grid">${it.grid}</div>
  <button data-v="ok">Correct</button><button data-v="minor">Minor errors</button>
  <button data-v="wrong">Wrong</button>
  <div>${ERRS.map(([k2, t]) => `<label class="e"><input type="checkbox" value="${k2}"
    ${d.errors.includes(k2) ? "checked" : ""}> ${t}</label>`).join("")}</div>
  <input type="text" placeholder="Note" value="${(d.note || "").replace(/"/g, "&quot;")}"></div>`;
  const paint = () => { c.className = "card " + (d.v || "");
    c.querySelectorAll("button").forEach(b => b.className = d.v === b.dataset.v ? "on-" + b.dataset.v : ""); };
  c.querySelectorAll("button").forEach(b => b.onclick = () => { d.v = b.dataset.v; save(); paint(); });
  c.querySelectorAll("input[type=checkbox]").forEach(x => x.onchange = () => {
    d.errors = [...c.querySelectorAll("input[type=checkbox]:checked")].map(y => y.value); save(); });
  c.querySelector("input[type=text]").oninput = e => { d.note = e.target.value; save(); };
  paint(); m.appendChild(c);
});
count();
function exportJson(){
  if (!who.value.trim()) { alert("Enter your name first."); return; }
  const todo = ITEMS.filter(i => !st[i.id].v);
  if (todo.length && !confirm(todo.length + " tables are unchecked. Export anyway?")) return;
  const out = {reviewer: who.value.trim(), exported: new Date().toISOString(),
    decisions: Object.fromEntries(ITEMS.map(i => [i.id, st[i.id]]))};
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: "application/json"}));
  a.download = "table_check.json"; a.click();
}
</script>
"""


def grid_html(t: Table) -> str:
    g = [["" for _ in range(t.n_cols)] for _ in range(t.n_rows)]
    for c in t.cells:
        g[c.row][c.col] = c.text
    rows = "".join("<tr>" + "".join(f"<td>{html.escape(x)}</td>" for x in r) + "</tr>" for r in g)
    return f"<table>{rows}</table>"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    tables = [
        Table.model_validate_json(x)
        for f in sorted(paths.parsed_dir().glob("*/tables_pymupdf.jsonl"))
        for x in f.read_text("utf-8").splitlines()
        if x.strip()
    ]
    sample = sorted(random.Random(a.seed).sample(tables, a.n), key=lambda t: t.block_id)
    items = []
    for t in sample:
        doc_id, page_no = table_page(t)
        img = paths.pages_dir() / doc_id / f"{page_no:04d}.png"
        items.append(
            {
                "id": t.block_id,
                "page": f"{doc_id} p.{page_no}",
                "shape": f"{t.n_rows} rows x {t.n_cols} cols",
                "grid": grid_html(t),
                "img": "data:image/png;base64," + base64.b64encode(img.read_bytes()).decode(),
            }
        )
    out = TEMPLATE.replace("__ITEMS__", json.dumps(items)).replace("__ERRS__", json.dumps(ERRORS))
    a.out.write_text(out, "utf-8")
    print(f"{len(items)} of {len(tables)} tables -> {a.out}")


if __name__ == "__main__":
    main()

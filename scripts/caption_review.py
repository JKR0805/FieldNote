"""Build a self-contained HTML page for spot-checking page captions against page images.

Usage: python scripts/caption_review.py data/index/page_captions.jsonl OUT.html [--first 30]

Each card shows the page image next to its caption. The reviewer marks every caption
Accurate, Minor errors (something missed or slightly wrong, still useful for search) or Wrong
(invented or misread values, or a wrong description), adds an optional note, and exports a
JSON file with their name. Decisions are kept in localStorage until exported.
"""

import argparse
import base64
import json
from pathlib import Path

from fieldnote import paths
from fieldnote.schema import Caption

TEMPLATE = """<!doctype html><meta charset="utf-8"><title>Caption spot-check</title>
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
pre{white-space:pre-wrap;font:14px/1.45 system-ui;background:#fafafa;border:1px solid #ddd;padding:10px}
.meta{color:#666;font-size:13px}button{font:inherit;padding:5px 12px;margin-right:6px;cursor:pointer}
.on-ok{background:#2a8a3c;color:#fff}.on-minor{background:#d90;color:#fff}.on-wrong{background:#b33;color:#fff}
input[type=text]{width:100%;box-sizing:border-box;font:inherit;margin-top:8px}
</style>
<header><b>Caption spot-check</b> <span id="count"></span>
<label>Your name <input id="who" type="text" style="width:180px"></label>
<button onclick="exportJson()">Export decisions</button>
<span class="meta">Accurate = everything stated is on the page. Minor = small omission or slip,
still useful for search. Wrong = invented or misread values, or describes the page wrongly.</span>
</header><main id="m"></main>
<script>
const ITEMS = __ITEMS__;
const KEY = "fieldnote-caption-check";
const st = JSON.parse(localStorage.getItem(KEY) || "{}");
const who = document.getElementById("who"); who.value = st.__who || "";
who.oninput = () => { st.__who = who.value; save(); };
function save(){ localStorage.setItem(KEY, JSON.stringify(st)); count(); }
function count(){ const n = ITEMS.filter(i => st[i.id] && st[i.id].v).length;
  document.getElementById("count").textContent = n + " / " + ITEMS.length + " checked"; }
function esc(s){ return s.replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c])); }
const m = document.getElementById("m");
ITEMS.forEach((it, k) => {
  const d = st[it.id] || {}; const c = document.createElement("div");
  c.className = "card " + (d.v || "");
  c.innerHTML = `<div><img src="${it.img}" onclick="this.classList.toggle('big')"></div>
  <div><div class="meta">${k+1}. ${it.page} · ${it.id}</div><pre>${esc(it.text)}</pre>
  <button data-v="ok">Accurate</button><button data-v="minor">Minor errors</button>
  <button data-v="wrong">Wrong</button>
  <input type="text" placeholder="Note (what is wrong or missing)" value="${esc(d.note || "")}"></div>`;
  const paint = () => { c.className = "card " + ((st[it.id]||{}).v || "");
    c.querySelectorAll("button").forEach(b => b.className =
      (st[it.id]||{}).v === b.dataset.v ? "on-" + b.dataset.v : ""); };
  c.querySelectorAll("button").forEach(b => b.onclick = () => {
    st[it.id] = Object.assign(st[it.id] || {}, {v: b.dataset.v}); save(); paint(); });
  c.querySelector("input").oninput = e => {
    st[it.id] = Object.assign(st[it.id] || {}, {note: e.target.value}); save(); };
  paint(); m.appendChild(c);
});
count();
function exportJson(){
  if (!who.value.trim()) { alert("Enter your name first."); return; }
  const todo = ITEMS.filter(i => !(st[i.id] && st[i.id].v));
  if (todo.length && !confirm(todo.length + " captions are unchecked. Export anyway?")) return;
  const out = {reviewer: who.value.trim(), exported: new Date().toISOString(),
    decisions: Object.fromEntries(ITEMS.map(i => [i.id, st[i.id] || {}]))};
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: "application/json"}));
  a.download = "caption_spotcheck.json"; a.click();
}
</script>
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("captions", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--first", type=int, default=30)
    a = ap.parse_args()
    lines = [x for x in a.captions.read_text("utf-8").splitlines() if x.strip()][: a.first]
    items = []
    for line in lines:
        c = Caption.model_validate_json(line)
        img = paths.pages_dir() / c.doc_id / f"{c.page_no:04d}.png"
        b64 = base64.b64encode(img.read_bytes()).decode()
        items.append(
            {
                "id": c.caption_id,
                "page": f"{c.doc_id} p.{c.page_no}",
                "text": c.text,
                "img": f"data:image/png;base64,{b64}",
            }
        )
    html = TEMPLATE.replace("__ITEMS__", json.dumps(items))
    a.out.write_text(html, "utf-8")
    print(f"{len(items)} captions -> {a.out}")


if __name__ == "__main__":
    main()

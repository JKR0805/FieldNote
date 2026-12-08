"""Blind side-by-side review of generated answers against the gold answers.

Usage: python scripts/answer_review.py RUN_A.json RUN_B.json OUT.html

Takes two answer run records (e.g. the text-only and the multimodal run of one config and
split) and writes one card per answerable gold question: the question, the gold answer, the
gold page image, and the two runs' answers as "Answer A" and "Answer B" in a seeded random
order, so the reviewer does not know which mode produced which. Abstentions are shown as
such and need no judgement. The reviewer marks each answer Correct, Partly correct (right
but incomplete, or with a wrong detail) or Wrong, then exports a JSON file with their name;
the export includes the A/B-to-run mapping. Decisions are kept in localStorage until export.

Model output is inserted with textContent, never as HTML (threat model T4).
"""

import json
import os
import random
import sys
from pathlib import Path

from fieldnote import paths

TEMPLATE = """<!doctype html><meta charset="utf-8"><title>Answer review</title>
<style>
body{font:15px system-ui;margin:0;background:#f4f4f2;color:#222}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ccc;padding:8px 16px;z-index:5;
display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.card{display:grid;grid-template-columns:minmax(340px,1fr) 1.2fr;gap:16px;margin:16px;padding:14px;
background:#fff;border:1px solid #ccc;border-radius:6px}.card.done{border-left:6px solid #2a8a3c}
img{width:100%;border:1px solid #bbb;cursor:zoom-in}img.big{position:fixed;inset:0;margin:auto;
height:96vh;width:auto;z-index:9;background:#fff;cursor:zoom-out}
.meta{color:#666;font-size:13px}.q{font-weight:600;margin:4px 0 8px}
.gold{background:#eef6ee;border:1px solid #cdc;padding:8px;margin-bottom:10px;white-space:pre-wrap}
.ans{border:1px solid #ddd;background:#fafafa;padding:8px;margin:8px 0;white-space:pre-wrap}
.ans b{display:block;margin-bottom:4px}.cites{color:#666;font-size:13px;margin-top:4px}
.abst{color:#875;font-style:italic}label{margin-right:12px}
</style>
<header><b>Answer review</b> <span id="count"></span>
<label>Your name <input id="who" style="width:170px"></label>
<button id="exp">Export decisions</button>
<span class="meta">Judge each answer against the gold answer and the page. Correct: right and
complete. Partly: right but incomplete, or one wrong detail. Wrong: wrong, or answers a
different question. Extra correct detail is fine.</span></header><main id="m"></main>
<script>
const ITEMS = __ITEMS__, META = __META__;
const KEY = "fieldnote-answer-review-" + META.key, st = JSON.parse(localStorage.getItem(KEY) || "{}");
const OPTS = [["correct","Correct"],["partly","Partly correct"],["wrong","Wrong"]];
const who = document.getElementById("who"); who.value = st.__who || "";
who.oninput = () => { st.__who = who.value; save(); };
function save(){ localStorage.setItem(KEY, JSON.stringify(st)); count(); }
function needs(it){ return ["A","B"].filter(s => !it[s].abstained); }
function full(it){ const d = st[it.qid] || {}; return needs(it).every(s => d[s]); }
function count(){ document.getElementById("count").textContent =
  ITEMS.filter(full).length + " / " + ITEMS.length + " done"; }
function el(tag, cls, text){ const e = document.createElement(tag); if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text; return e; }
const m = document.getElementById("m");
ITEMS.forEach((it, k) => {
  const d = st[it.qid] = st[it.qid] || {};
  const c = el("div", "card" + (full(it) ? " done" : ""));
  const left = el("div"); left.appendChild(el("div", "meta",
    (k+1) + ". " + it.qid + " · " + it.modality + " · gold page " + it.gold_label));
  if (it.img) { const im = el("img"); im.src = it.img; im.loading = "lazy";
    im.onclick = () => im.classList.toggle("big"); left.appendChild(im); }
  const right = el("div");
  right.appendChild(el("div", "q", it.question));
  right.appendChild(el("div", "gold", "Gold: " + it.gold));
  ["A","B"].forEach(s => {
    const a = it[s], box = el("div", "ans"); box.appendChild(el("b", null, "Answer " + s));
    if (a.abstained) { box.appendChild(el("span", "abst", "Abstained (" + a.reason + "); no judgement needed")); }
    else {
      box.appendChild(el("div", null, a.answer));
      box.appendChild(el("div", "cites", "Cites: " + (a.cites.join(", ") || "none")));
      const row = el("div");
      OPTS.forEach(([v, l]) => { const lab = el("label"), r = el("input");
        r.type = "radio"; r.name = it.qid + "-" + s; r.value = v; r.checked = d[s] === v;
        r.onchange = () => { d[s] = v; save(); c.className = "card" + (full(it) ? " done" : ""); };
        lab.appendChild(r); lab.appendChild(document.createTextNode(" " + l)); row.appendChild(lab); });
      box.appendChild(row);
    }
    right.appendChild(box);
  });
  const note = el("input"); note.placeholder = "Note"; note.style.width = "100%"; note.value = d.note || "";
  note.oninput = () => { d.note = note.value; save(); }; right.appendChild(note);
  c.appendChild(left); c.appendChild(right); m.appendChild(c);
});
count();
document.getElementById("exp").onclick = () => {
  if (!who.value.trim()) { alert("Enter your name first."); return; }
  const out = {reviewer: who.value.trim(), exported: new Date().toISOString(), runs: META.runs,
    mapping: Object.fromEntries(ITEMS.map(i => [i.qid, {A: i.A.run, B: i.B.run}])),
    decisions: Object.fromEntries(ITEMS.map(i => [i.qid, st[i.qid]]))};
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: "application/json"}));
  a.download = "answer_judgements.json"; a.click();
};
</script>
"""


def _side(row: dict, run: str) -> dict:
    r = row["response"]
    return {
        "run": run,
        "abstained": r["abstained"],
        "reason": r["abstain_reason"],
        "answer": r["answer"],
        "cites": sorted({f"{c['doc_id']} p.{c['page_no']}" for c in r["citations"]}),
    }


def main() -> None:
    path_a, path_b, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    runs = [json.loads(p.read_text("utf-8")) for p in (path_a, path_b)]
    labels = [f"{r['mode']}" for r in runs]
    by = [{x["qid"]: x for x in r["per_question"]} for r in runs]
    rng = random.Random(0)
    items = []
    for qid, row in sorted(by[0].items()):
        if row["modality"] == "unanswerable":
            continue
        sides = [_side(by[0][qid], labels[0]), _side(by[1][qid], labels[1])]
        rng.shuffle(sides)
        doc, page = row["gold_pages"][0]
        img = paths.pages_dir() / doc / f"{page:04d}.png"
        items.append(
            {
                "qid": qid,
                "modality": row["modality"],
                "question": row["question"],
                "gold": row["gold_answer"],
                "gold_label": ", ".join(f"{d} p.{p}" for d, p in row["gold_pages"]),
                "img": Path(os.path.relpath(img, out.parent)).as_posix() if img.exists() else "",
                "A": sides[0],
                "B": sides[1],
            }
        )
    meta = {
        "key": f"{runs[0]['split']}-{runs[0]['config_name']}",
        "runs": [p.name for p in (path_a, path_b)],
    }
    out.parent.mkdir(parents=True, exist_ok=True)

    def js(obj: object) -> str:  # JSON safe inside <script>: model text could contain "</script>"
        return json.dumps(obj).replace("<", "\\u003c")

    html = TEMPLATE.replace("__ITEMS__", js(items)).replace("__META__", js(meta))
    out.write_text(html, "utf-8")
    print(f"{len(items)} questions -> {out}")


if __name__ == "__main__":
    main()

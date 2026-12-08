"""Build a self-contained HTML review page for drafted gold questions.

Usage: python scripts/gold_review.py data/gold/drafts_dev_b1.jsonl data/gold/review_b1.html

The page shows each draft next to its gold page image. The reviewer marks Accept, Fix or
Reject, may edit the answer and page numbers, and exports a JSONL of accepted rows with
`verified_by` set to the reviewer's name. Decisions are kept in localStorage until exported.
"""

import json
import sys
from pathlib import Path

from fieldnote.eval.goldset import load_goldset

TEMPLATE = """<!doctype html><meta charset="utf-8"><title>Gold set review</title>
<style>
body{font:15px system-ui;margin:0;background:#f4f4f2;color:#222}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ccc;padding:8px 16px;z-index:5;
display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.card{display:grid;grid-template-columns:minmax(360px,1fr) 1.3fr;gap:16px;margin:16px;padding:14px;
background:#fff;border:1px solid #ccc;border-radius:6px}
.card.acc{border-left:6px solid #2a8a3c}.card.rej{border-left:6px solid #b33}.card.fix{border-left:6px solid #d90}
img{width:100%;border:1px solid #bbb;cursor:zoom-in}img.big{position:fixed;inset:0;margin:auto;height:96vh;
width:auto;z-index:9;background:#fff;cursor:zoom-out}
.q{font-weight:600;margin:4px 0 8px}.meta{color:#666;font-size:13px}
textarea,input[type=text]{width:100%;box-sizing:border-box;font:inherit}
button{font:inherit;padding:5px 12px;margin-right:6px;cursor:pointer}
.on-a{background:#2a8a3c;color:#fff}.on-f{background:#d90;color:#fff}.on-r{background:#b33;color:#fff}
label{display:block;margin-top:8px;font-size:13px;color:#555}
</style>
<header><b>Gold review</b><span id=stat></span>
<label style="margin:0">Reviewer <input id=who type=text style="width:140px"></label>
<button onclick="exportJ()">Export accepted (.jsonl)</button></header>
<div id=app></div>
<script>
const DATA=__DATA__;
const KEY='goldreview:'+location.pathname;
let S=JSON.parse(localStorage.getItem(KEY)||'{}');
const who=document.getElementById('who');who.value=S._who||'';
who.oninput=()=>{S._who=who.value;save()};
function save(){localStorage.setItem(KEY,JSON.stringify(S));stat()}
function st(q){return S[q.qid]||(S[q.qid]={d:'',a:q.answer,p:q.gold_pages.map(g=>g.page_no).join(','),n:''})}
function stat(){const c={a:0,f:0,r:0,'':0};DATA.forEach(q=>c[st(q).d]++);
document.getElementById('stat').textContent=`accepted ${c.a} | fix ${c.f} | rejected ${c.r} | todo ${c['']}`}
function set(id,d){S[id].d=d;save();render()}
function img(d,p,cap){return `<img src="../pages/${d}/${String(p).padStart(4,'0')}.png" onclick="this.classList.toggle('big')"><div class=meta>${cap}</div>`}
function imgs(q){if(q.gold_pages.length)return q.gold_pages.map(g=>img(g.doc_id,g.page_no,g.doc_id+' p'+g.page_no)).join('');
const m=/\\[ctx ([\\w-]+) p(\\d+)\\]/.exec(q.rationale);
return m?img(m[1],m[2],'CONTEXT page '+m[1]+' p'+m[2]+' (topic is here; the answer should NOT be)'):'(no page)'}
function render(){document.getElementById('app').innerHTML=DATA.map(q=>{const s=st(q);
const g=q.gold_pages[0];const cls=s.d=='a'?'acc':s.d=='r'?'rej':s.d=='f'?'fix':'';
return `<div class="card ${cls}"><div>${imgs(q)}</div><div>
<div class=meta>${q.qid} | ${q.modality} | ${q.answer_type} | ${q.split}</div>
<div class=q>${q.question}</div>
<label>Answer (edit if wrong)</label><textarea rows=2 oninput="S['${q.qid}'].a=this.value;save()">${s.a}</textarea>
<label>${g?'Gold page numbers in '+g.doc_id+' (comma separated)':'Gold pages: none (unanswerable). Reject or flag if the answer exists anywhere.'}</label><input type=text value="${s.p}" oninput="S['${q.qid}'].p=this.value;save()">
<label>Drafter's rationale</label><div class=meta>${q.rationale}</div>
<label>Your note</label><input type=text value="${s.n}" oninput="S['${q.qid}'].n=this.value;save()">
<p><button class="${s.d=='a'?'on-a':''}" onclick="set('${q.qid}','a')">Accept</button>
<button class="${s.d=='f'?'on-f':''}" onclick="set('${q.qid}','f')">Needs fix</button>
<button class="${s.d=='r'?'on-r':''}" onclick="set('${q.qid}','r')">Reject</button></p></div></div>`}).join('');stat()}
function exportJ(){if(!who.value.trim()){alert('Enter your name as reviewer first.');return}
const rows=DATA.filter(q=>st(q).d=='a').map(q=>{const s=st(q),g=q.gold_pages[0];
const pages=s.p.split(',').map(x=>parseInt(x)).filter(x=>x>0).map(n=>g?{doc_id:g.doc_id,page_no:n}:null).filter(Boolean);
return JSON.stringify({...q,answer:s.a,gold_pages:pages,verified_by:who.value.trim()})}).join('\\n')+'\\n';
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows],{type:'application/jsonl'}));
a.download='reviewed.jsonl';a.click()}
render();
</script>"""


def main(src: str, out: str) -> None:
    load_goldset(src)  # raises GoldSetError on invalid rows
    rows = [
        json.loads(line)
        for line in Path(src).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    html = TEMPLATE.replace("__DATA__", json.dumps(rows, ensure_ascii=False).replace("</", "<\\/"))
    Path(out).write_text(html, encoding="utf-8")
    print(f"wrote {out} ({len(rows)} questions)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

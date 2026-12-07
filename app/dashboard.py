"""Self-contained progress page for one playlist. Derived output only: never read back."""
import json
import re

from .storage import write

PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Dela+Gothic+One&amp;display=swap">
<title>進度追蹤</title>
<style>
/* Fashion-house editorial in black and white: a black masthead with an oversized serif title, a running
   ticker, then white pages ruled with solid black hairlines. One world, no theme switch. */
:root {
  color-scheme:light;
  --black:#0a0a0a; --white:#ffffff; --smoke:#f2f2f0; --ash:#8c8c8c; --fog:#d9d9d6; --blue:#2a4dff; --flame:#f23a12;
  /* Display: Dela Gothic One (one weight, no italic) for the title, section heads and numerals. Everything else is a gothic sans. */
  --display:"Dela Gothic One","PingFang TC","Noto Sans TC","Microsoft JhengHei",sans-serif;
  --text:"PingFang TC","Noto Sans TC","Microsoft JhengHei","Helvetica Neue",Arial,sans-serif;
}
* { box-sizing:border-box; border-radius:0; }
html { scroll-behavior:smooth; }
body { margin:0; background:var(--white); color:var(--black); font:15px/1.6 var(--text); -webkit-font-smoothing:antialiased; }
a { color:inherit; } em { font-style:normal; } :focus-visible { outline:2px solid var(--blue); outline-offset:3px; }
.label { font-size:11px; font-weight:600; letter-spacing:.28em; text-transform:uppercase; }
.wrap { max-width:1240px; margin:0 auto; padding:0 28px; }

/* Masthead */
.mast { background:var(--black); color:var(--white); }
.mast .bar { display:flex; flex-wrap:wrap; justify-content:space-between; gap:6px 24px; padding:22px 0; border-bottom:1px solid rgba(255,255,255,.35); }
.mast .bar span:last-child { color:var(--fog); letter-spacing:.12em; }
h1 { font-family:var(--display); font-weight:400; font-size:clamp(72px,16vw,220px); line-height:1; letter-spacing:0; margin:.2em 0 .14em -.03em; }
.deck { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:baseline; gap:8px 24px; padding:0 0 26px; border-bottom:4px double var(--white); }
.deck em { font-family:var(--display); font-size:clamp(16px,2vw,24px); }
.summary { display:grid; grid-template-columns:minmax(260px,360px) 1fr; }
.gauge { padding:44px 40px 44px 0; display:grid; gap:28px; justify-items:center; align-content:center; border-right:1px solid rgba(255,255,255,.35); }
.ring { position:relative; width:230px; height:230px; }
.ring svg { width:100%; height:100%; transform:rotate(-90deg); }
.ring circle { fill:none; } .ring .track { stroke:rgba(255,255,255,.28); stroke-width:1; }
.ring .value { stroke:var(--white); stroke-width:5; transition:stroke-dashoffset 1.4s cubic-bezier(.2,.7,.1,1); }
.ring .mid { position:absolute; inset:0; display:grid; place-content:center; text-align:center; }
.ring .pct { font-family:var(--display); font-size:72px; line-height:1; font-variant-numeric:lining-nums tabular-nums; }
.ring .pct sup { font-size:.32em; vertical-align:top; margin-left:2px; }
.ring .cap { margin-top:12px; color:var(--fog); }
.legend { width:100%; display:grid; gap:12px; }
.stack { display:flex; height:6px; background:rgba(255,255,255,.2); } .stack i { display:block; }
.legend ul { list-style:none; margin:0; padding:0; display:grid; grid-template-columns:1fr 1fr; gap:6px 22px; font-size:13px; }
.legend li { display:flex; align-items:center; gap:9px; } .legend b { margin-left:auto; font-family:var(--display); font-weight:400; font-size:16px; font-variant-numeric:tabular-nums; }
.dot { width:10px; height:10px; flex:none; }
.mast .c-matched { background:var(--white); } .c-review { background:var(--blue); } .c-not_found { background:var(--flame); } .mast .c-pending { background:rgba(255,255,255,.3); }
.steps { list-style:none; margin:0; padding:20px 0 20px 40px; display:grid; align-content:center; }
.steps li { display:grid; grid-template-columns:56px 1fr auto; gap:4px 18px; align-items:baseline; padding:15px 0; border-bottom:1px solid rgba(255,255,255,.28); }
.steps li:last-child { border-bottom:0; }
.steps .no { font-family:var(--display); font-size:26px; line-height:1; color:var(--fog); }
.steps .name { font-size:20px; font-weight:700; }
.steps .state { margin-left:12px; padding:2px 8px; border:1px solid currentColor; font-size:10px; vertical-align:middle; }
.steps .note { color:var(--fog); font-size:13px; }
.steps .value { font-family:var(--display); font-size:26px; line-height:1; font-variant-numeric:tabular-nums; white-space:nowrap; text-align:right; }
.s-done .no { color:var(--white); } .s-done .state { background:var(--white); color:var(--black); border-color:var(--white); }
.s-active .state { color:var(--blue); } .s-waiting .state, .s-waiting .value { color:var(--ash); }

/* Ticker */
.ticker { overflow:hidden; border-bottom:1px solid var(--black); background:var(--white); }
.ticker .run { display:inline-flex; white-space:nowrap; animation:run 60s linear infinite; padding:13px 0; }
.ticker span { font-family:var(--display); font-size:18px; padding-right:.6em; }
@keyframes run { to { transform:translateX(-50%); } }

/* Sections */
section.page { padding:64px 0 0; }
.kicker { display:flex; flex-wrap:wrap; align-items:baseline; justify-content:space-between; gap:6px 24px; padding-bottom:14px; border-bottom:4px double var(--black); margin-bottom:26px; }
h2 { font-family:var(--display); font-weight:400; font-size:clamp(28px,4vw,46px); line-height:1; margin:0; letter-spacing:-.01em; }
h2 em { font-weight:400; }
.cells { display:grid; grid-template-columns:repeat(auto-fill,minmax(18px,1fr)); gap:5px; }
.cells button { aspect-ratio:1; border:1px solid var(--black); padding:0; cursor:pointer; transition:transform .15s ease; }
.cells button:hover { transform:scale(1.45); position:relative; z-index:1; }
.cells .c-matched { background:var(--black); } .cells .c-review { border-color:var(--blue); } .cells .c-not_found { border-color:var(--flame); }
.cells .c-pending { background:var(--white); border-color:var(--fog); } .cells .c-failed { background:var(--white); border-color:var(--flame); }
.key { display:flex; flex-wrap:wrap; gap:8px 26px; margin-top:18px; } .key span { display:flex; align-items:center; gap:9px; }
.key i { width:12px; height:12px; border:1px solid var(--black); display:block; }
.key .c-matched { background:var(--black); } .key .c-review { border-color:var(--blue); } .key .c-not_found { border-color:var(--flame); } .key .c-pending { background:var(--white); border-color:var(--fog); }

/* Index */
.tools { display:flex; flex-wrap:wrap; gap:6px 30px; align-items:flex-end; margin-bottom:8px; }
.tools button { font:inherit; background:none; border:0; border-bottom:3px solid transparent; padding:8px 0; cursor:pointer; color:var(--ash); display:flex; gap:8px; align-items:baseline; }
.tools button span { font-family:var(--display); font-size:14px; letter-spacing:0; }
.tools button:hover { color:var(--black); } .tools button.on { color:var(--black); border-bottom-color:var(--black); }
.tools input { flex:1; min-width:200px; font:inherit; border:0; border-bottom:1px solid var(--black); padding:8px 0; background:none; color:inherit; }
.tools input::placeholder { color:var(--ash); letter-spacing:.08em; }
.item { border-bottom:1px solid var(--black); scroll-margin-top:12px; }
.head { width:100%; display:grid; grid-template-columns:84px 216px 1fr auto; gap:24px; align-items:center; padding:20px 0; background:none; border:0; color:inherit; font:inherit; text-align:left; cursor:pointer; }
.serial { font-family:var(--display); font-size:28px; line-height:1; color:var(--ash); font-variant-numeric:tabular-nums; transition:color .3s ease; }
.head:hover .serial, .item.open .serial { color:var(--black); }
.thumb { position:relative; aspect-ratio:16/9; overflow:hidden; background:var(--smoke); display:grid; place-content:center; color:var(--fog); font-family:var(--display); font-size:30px; }
.thumb img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; transition:transform .8s ease; }
.head:hover .thumb img, .item.open .head .thumb img, .cand:hover .thumb img, .cand.pick .thumb img { transform:scale(1.04); }
.thumb .badge { position:absolute; left:0; bottom:0; padding:3px 9px; background:var(--black); color:var(--white); font-family:var(--text); font-size:10px; }
.song { min-width:0; }
.song .title { font-weight:800; font-size:clamp(22px,2.6vw,30px); line-height:1.15; overflow-wrap:anywhere; }
.song .artist { margin-top:6px; letter-spacing:.12em; font-size:13px; overflow-wrap:anywhere; } .song .artist small { color:var(--ash); letter-spacing:.04em; }
.song .why { color:var(--ash); font-size:13px; margin-top:3px; overflow-wrap:anywhere; }
.pill { padding:6px 14px; border:1px solid var(--black); white-space:nowrap; font-size:10px; }
.p-matched { background:var(--black); color:var(--white); } .p-review { border-color:var(--blue); color:var(--blue); }
.p-not_found, .p-failed { border-color:var(--flame); color:var(--flame); } .p-pending { border-color:var(--fog); color:var(--ash); }
.detail { padding:6px 0 34px 108px; display:grid; gap:16px; }
.query { color:var(--ash); }
.cands { display:grid; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); gap:26px 20px; }
.cand { display:flex; flex-direction:column; gap:10px; } .cand a { text-decoration:none; }
.cand .body { flex:1; display:flex; flex-direction:column; align-items:flex-start; } .cand .body .act, .cand .body .form { margin-top:auto; } .cand .form { width:100%; }
.cand.pick .thumb { outline:3px solid var(--black); outline-offset:3px; }
.cand .t { font-weight:700; font-size:17px; line-height:1.3; overflow-wrap:anywhere; display:block; }
.cand .t:hover, .cand .ch:hover { text-decoration:underline; }
.cand .ch { font-size:11px; letter-spacing:.14em; color:var(--ash); overflow-wrap:anywhere; display:block; margin-top:4px; }
.chips { display:flex; flex-wrap:wrap; gap:5px; margin:8px 0 12px; } .chip { font-size:11px; padding:1px 7px; border:1px solid var(--fog); color:var(--ash); }
.chip.good { background:var(--black); border-color:var(--black); color:var(--white); } .chip.stop { border-color:var(--flame); color:var(--flame); }
.act { font:inherit; margin-top:10px; padding:8px 14px; background:var(--white); color:var(--black); border:1px solid var(--black); cursor:pointer; justify-self:start; }
.act:hover, .act.go, .act.on { background:var(--black); color:var(--white); } .act.on { cursor:default; } .act:disabled { opacity:.45; cursor:default; }
.form { display:grid; gap:8px; margin-top:10px; padding-top:10px; border-top:1px solid var(--black); }
.form select, .form input, .add input { font:inherit; font-size:13px; width:100%; padding:7px 8px; border:1px solid var(--black); background:var(--white); color:var(--black); }
.form .row { display:flex; gap:8px; } .form .act { margin-top:0; }
.msg { font-size:12px; color:var(--flame); min-height:1em; overflow-wrap:anywhere; }
.top { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px 24px; }
.add { display:flex; flex-wrap:wrap; justify-content:flex-end; align-items:center; gap:8px; } .add input { width:min(320px,60vw); } .add .act { margin-top:0; white-space:nowrap; } .add .msg { flex-basis:100%; text-align:right; min-height:0; }
.hint { color:var(--ash); font-size:13px; } .hint code { font-family:ui-monospace,Menlo,monospace; color:var(--black); }
.byhand { margin-top:36px; padding:14px 0; border-top:4px double var(--black); border-bottom:1px solid var(--black); color:var(--flame); font-size:14px; }
.empty { color:var(--ash); padding:48px 0; text-align:center; font-size:18px; }
footer { margin-top:72px; background:var(--black); color:var(--fog); padding:26px 0; text-align:center; }
@media (max-width:860px) {
  .summary { grid-template-columns:1fr; } .gauge { padding:36px 0; border-right:0; border-bottom:1px solid rgba(255,255,255,.35); } .steps { padding-left:0; }
  .steps li { grid-template-columns:44px 1fr; } .steps .value { grid-column:2; text-align:left; font-size:26px; }
  .head { grid-template-columns:120px 1fr; gap:14px; } .serial { display:none; } .head .pill { grid-column:2; justify-self:start; } .detail { padding-left:0; }
}
@media (prefers-reduced-motion: reduce) { html { scroll-behavior:auto; } .ticker .run { animation:none; } .ring .value, .thumb img, .cells button { transition:none; } }
</style>
</head>
<body>
<div class="mast"><div class="wrap">
  <div class="bar label"><span>Spotify — YouTube · The Playlist Index</span><span id="meta"></span></div>
  <h1 id="title"></h1>
  <div class="deck"><em id="deck"></em><span class="label" id="mode">重新整理即為最新狀態</span></div>
  <div class="summary">
    <div class="gauge">
      <div class="ring"><svg viewBox="0 0 120 120" aria-hidden="true"><circle class="track" cx="60" cy="60" r="56"/><circle class="value" id="arc" cx="60" cy="60" r="56"/></svg>
        <div class="mid"><div><div class="pct" id="pct"></div><div class="cap label" id="cap"></div></div></div></div>
      <div class="legend"><div class="stack" id="stack"></div><ul id="legend"></ul></div>
    </div>
    <ol class="steps" id="steps"></ol>
  </div>
</div></div>
<div class="ticker" aria-hidden="true"><div class="run" id="run"></div></div>
<div class="wrap">
  <section class="page"><div class="kicker"><h2><em>The</em> Sequence</h2><span class="label">歌單順序總覽 · 每格一首 · 點選跳至該曲</span></div>
    <div class="cells" id="cells"></div><div class="key label" id="key"></div></section>
  <section class="page"><div class="kicker"><h2><em>The</em> Index</h2><span class="label">逐首狀態 · 點選展開候選影片</span></div>
    <div class="tools label" id="tools"></div><div id="list"></div></section>
</div>
<footer class="label" id="foot"></footer>
<script id="data" type="application/json">__DATA__</script>
__REMOTE__<script>
// The page body is one function of the playlist data: a plain dashboard calls it at once, an exported review page after decrypting.
function boot(D) {
const LABEL = {matched:'已配對', review:'待審核', not_found:'找不到', pending:'未搜尋', failed:'搜尋失敗'};
const STATE = {done:'完成', active:'進行中', waiting:'未開始'};
// A track a person settled by hand counts as matched even if its search never ran.
const state = t => t.search === 'completed' || t.status === 'matched' ? t.status : t.search;
// Not searched and not settled: these are listed last and have to be filled in by hand.
const manual = t => t.search !== 'completed' && t.status !== 'matched';
// Review mode needs somewhere to send decisions: the local review server (it hands the page a token), or the
// exported page's offline store (REVIEW_SINK). Without either the page is read-only.
const SINK = window.REVIEW_SINK || (window.REVIEW_TOKEN ? serverSink(window.REVIEW_TOKEN) : null);
const pend = t => SINK && SINK.pending ? SINK.pending(t.position) : null;
function serverSink(token) {
  async function post(path, body) {
    const r = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Review-Token': token}, body: JSON.stringify(body)});
    const data = await r.json().catch(() => ({error: '伺服器回應異常'}));
    if (!r.ok) throw new Error(data.error || '操作失敗');
  }
  return {
    approve: (t, c, kind, note) => post('/api/approve', {position: t.position, video_id: c.video_id, source_type: kind, note: note}),
    candidate: (t, url) => post('/api/candidate', {position: t.position, url: url}),
  };
}
function saved(position) {
  // The server rewrote the dashboard, so reload it; an offline decision only needs the list redrawn.
  if (SINK.offline) { draw(); open(position); return; }
  location.hash = 't' + position; location.reload();
}
function send(button, msg, action, position) {
  button.disabled = true; msg.textContent = '處理中…';
  Promise.resolve().then(action).then(() => saved(position)).catch(e => { msg.textContent = e.message; button.disabled = false; });
}
function kindSelect(id, value) {
  const kind = el('select'); kind.id = id; kind.setAttribute('aria-label', '影片類型');
  D.kinds.forEach(([key, text]) => { const o = el('option', null, text); o.value = key; kind.append(o); }); kind.value = value; return kind;
}
function approveForm(t, c) {
  const form = el('div', 'form'), kind = kindSelect('kind-' + t.position + '-' + c.video_id, c.suggested), note = el('input'), row = el('div', 'row'), ok = el('button', 'act go label', SINK.offline ? '記下決定' : '確認核准'), cancel = el('button', 'act label', '取消'), msg = el('div', 'msg');
  note.id = 'note-' + t.position + '-' + c.video_id; note.setAttribute('aria-label', '審核說明');
  note.type = 'text'; note.placeholder = '審核說明（必填）'; note.value = '已於審核網頁確認影片內容與版本';
  ok.type = cancel.type = 'button';
  ok.onclick = () => send(ok, msg, () => SINK.approve(t, c, kind.value, note.value), t.position);
  cancel.onclick = () => form.replaceWith(approveButton(t, c));
  row.append(ok, cancel); form.append(kind, note, row, msg); return form;
}
function approveButton(t, c) {
  const b = el('button', 'act label', t.status === 'matched' ? '改用這支' : '選用這支'); b.type = 'button';
  b.onclick = () => b.replaceWith(approveForm(t, c)); return b;
}
function addForm(t) {
  const box = el('div', 'add'), url = el('input'), go = el('button', 'act go label', '加入'), msg = el('div', 'msg');
  url.id = 'url-' + t.position; url.type = 'url'; url.placeholder = '沒有合適的？貼上 YouTube 網址'; url.setAttribute('aria-label', '貼上 YouTube 影片網址加入候選'); go.type = 'button';
  if (!SINK.offline) {
    go.onclick = () => send(go, msg, () => SINK.candidate(t, url.value), t.position);
    box.append(url, go, msg); return box;
  }
  // Offline the page cannot look the video up, so the reviewer types and explains it now; the owner's import checks it.
  const kind = kindSelect('kind-url-' + t.position, 'official_music_video'), note = el('input');
  note.id = 'note-url-' + t.position; note.type = 'text'; note.placeholder = '審核說明（必填）'; note.setAttribute('aria-label', '審核說明');
  go.textContent = '提出這支';
  go.onclick = () => send(go, msg, () => SINK.candidate(t, url.value, kind.value, note.value), t.position);
  box.append(url, kind, note, go, el('div', 'hint', '只檢查網址格式；影片標題與頻道將由擁有者匯入時查證。'), msg); return box;
}
const pad = (n, w) => String(n).padStart(w, '0');
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function link(href, text, cls) { const a = el('a', cls, text); a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a; }
function thumb(id, fallback) {
  const box = el('div', 'thumb', id ? null : fallback);
  if (id) { const img = el('img'); img.loading = 'lazy'; img.alt = ''; img.referrerPolicy = 'no-referrer'; img.src = 'https://i.ytimg.com/vi/' + id + '/mqdefault.jpg'; img.onerror = () => { img.remove(); box.textContent = fallback; }; box.append(img); }
  return box;
}
const total = D.tracks.length, count = k => D.tracks.filter(t => state(t) === k).length;
const searched = D.tracks.filter(t => t.search === 'completed').length, updated = new Date(D.generated_at).toLocaleString('zh-TW');
document.title = D.playlist + ' 進度追蹤';
document.getElementById('title').textContent = D.playlist;
document.getElementById('meta').textContent = '更新於 ' + updated;
document.getElementById('deck').textContent = total + ' tracks, in their original order';
document.getElementById('foot').textContent = D.playlist + ' · ' + total + ' tracks · ' + updated;

// Ring: search progress. Stacked bar: what became of every track.
const arc = document.getElementById('arc'), C = 2 * Math.PI * 56;
arc.style.strokeDasharray = C; arc.style.strokeDashoffset = C;
requestAnimationFrame(() => requestAnimationFrame(() => { arc.style.strokeDashoffset = C * (1 - searched / total); }));
document.getElementById('pct').append(String(Math.round(100 * searched / total)), el('sup', null, '%'));
document.getElementById('cap').textContent = '已搜尋 ' + searched + ' / ' + total;
['matched', 'review', 'not_found', 'pending'].forEach(k => {
  const n = k === 'pending' ? count('pending') + count('failed') : count(k), bar = el('i', 'c-' + k); bar.style.width = (100 * n / total) + '%';
  document.getElementById('stack').append(bar);
  const li = el('li'); li.append(el('span', 'dot c-' + k), el('span', null, LABEL[k]), el('b', null, n)); document.getElementById('legend').append(li);
  const item = el('span'); item.append(el('i', 'c-' + k), document.createTextNode(LABEL[k] + ' ' + n)); document.getElementById('key').append(item);
});
D.steps.forEach((s, i) => {
  const li = el('li', 's-' + s.state), body = el('div'), name = el('div', 'name', s.name);
  name.append(el('span', 'state label', STATE[s.state])); body.append(name, el('div', 'note', s.note));
  li.append(el('div', 'no', pad(i + 1, 2)), body, el('div', 'value', s.value));
  document.getElementById('steps').append(li);
});
const line = [D.playlist, total + ' tracks', searched + ' searched', count('matched') + ' matched', count('review') + ' to review', 'Spotify → YouTube'];
for (let i = 0; i < 2; i++) for (let j = 0; j < 4; j++) line.forEach(text => document.getElementById('run').append(el('span', null, text + ' —')));
D.tracks.forEach(t => {
  const b = el('button', 'c-' + state(t)); b.title = '#' + t.position + ' ' + t.track + '（' + LABEL[state(t)] + '）'; b.setAttribute('aria-label', b.title);
  b.onclick = () => { filter = 'all'; query = ''; draw(); open(t.position); };
  document.getElementById('cells').append(b);
});

let filter = 'all', query = '';
const FILTERS = [['all', '全部'], ['matched', '已配對'], ['review', '待審核'], ['not_found', '找不到'], ['pending', '未搜尋']];
const hit = (t, f) => f === 'all' || (f === 'pending' ? manual(t) : state(t) === f);
function draw() {
  const tools = document.getElementById('tools'); tools.replaceChildren();
  FILTERS.forEach(([key, text]) => {
    const b = el('button', 'label' + (key === filter ? ' on' : ''), text); b.append(el('span', null, D.tracks.filter(t => hit(t, key)).length));
    b.onclick = () => { filter = key; draw(); }; tools.append(b);
  });
  const input = el('input'); input.id = 'q'; input.type = 'search'; input.placeholder = '搜尋藝人或歌名'; input.value = query;
  input.oninput = () => { query = input.value; list(); }; tools.append(input);
  list();
}
function detail(t) {
  const d = el('div', 'detail');
  const top = el('div', 'top'); top.append(el('div', 'query label', t.queries.length ? '查詢 · ' + t.queries.join(' ／ ') : '尚未搜尋'));
  if (SINK) top.append(addForm(t));
  d.append(top);
  const p = pend(t), shown = t.candidates.slice();
  // A video the reviewer supplied by URL has no title yet; show it as its own card until the owner imports it.
  if (p && !shown.some(c => c.video_id === p.video_id)) shown.push({video_id: p.video_id, title: 'YouTube 影片 ' + p.video_id, channel: '待擁有者匯入時查證', channel_id: null, reasons: [], supplied: true});
  if (!shown.length) d.append(el('div', 'query', t.search === 'completed' ? '這次搜尋沒有候選影片。' : '這首尚未搜尋，請手動更新：貼上 YouTube 網址後核准。'));
  const grid = el('div', 'cands');
  shown.forEach(c => {
    const current = t.url && t.url.endsWith(c.video_id), mine = p && p.video_id === c.video_id, picked = p ? mine : current;
    const card = el('div', 'cand' + (picked ? ' pick' : '')), body = el('div', 'body'), chips = el('div', 'chips');
    const shot = link('https://www.youtube.com/watch?v=' + c.video_id, null); shot.append(thumb(c.video_id, '—'));
    if (c.manual) chips.append(el('span', 'chip', '手動加入'));
    if (c.supplied) chips.append(el('span', 'chip', '網址提出 · 匯入時查證'));
    if (!c.reasons.length && !picked && !c.supplied) chips.append(el('span', 'chip good', '符合規則'));
    c.reasons.forEach(r => chips.append(el('span', 'chip' + (c.rejected ? ' stop' : ''), r)));
    body.append(link('https://www.youtube.com/watch?v=' + c.video_id, c.title, 't'), c.channel_id ? link('https://www.youtube.com/channel/' + c.channel_id, c.channel, 'ch') : el('span', 'ch', c.channel), chips);
    if (mine) {
      const undo = el('button', 'act label', '撤回'); undo.type = 'button';
      undo.onclick = () => { SINK.revoke(t.position); saved(t.position); };
      body.append(el('div', 'act on label', '待匯出 · ' + (D.kinds.find(k => k[0] === p.source_type) || [, p.source_type])[1]), el('div', 'hint', p.note), undo);
    } else if (current) body.append(el('div', 'act on label', t.approved ? '已選用 · 人工核准' : '已選用'));
    else if (SINK) body.append(approveButton(t, c));
    card.append(shot, body); grid.append(card);
  });
  if (shown.length) d.append(grid);
  if (!SINK) { const hint = el('div', 'hint', '要在網頁上審核或更換影片，請在專案目錄執行 '); hint.append(el('code', null, 'python -m app serve "' + D.slug + '"')); d.append(hint); }
  return d;
}
function list() {
  const box = document.getElementById('list'); box.replaceChildren();
  const q = query.trim().toLowerCase();
  const shown = D.tracks.filter(t => hit(t, filter) && (!q || (t.artists + ' ' + t.original + ' ' + t.track).toLowerCase().includes(q)));
  if (!shown.length) { box.append(el('div', 'empty', '沒有符合的曲目')); return; }
  const row = t => {
    const s = state(t), item = el('div', 'item'), head = el('button', 'head'), song = el('div', 'song'), artist = el('div', 'artist', t.artists);
    item.id = 't' + t.position; head.type = 'button'; head.setAttribute('aria-expanded', 'false');
    const shot = thumb(t.thumb, '—');
    if (t.thumb && s !== 'matched') shot.append(el('span', 'badge label', '候選'));
    if (t.artists !== t.original) artist.append(el('small', null, '　' + t.original));
    song.append(el('div', 'title', t.track), artist);
    song.append(el('div', 'why', s === 'matched' ? t.source_type.replace(/_/g, ' ') + (t.approved ? ' · 人工核准' : '') : manual(t) ? '尚未搜尋 · 請手動更新' : t.reason + (t.candidates.length ? ' · ' + t.candidates.length + ' 個候選' : '')));
    if (pend(t)) { item.classList.add('queued'); song.append(el('div', 'why queued label', '待匯出的決定')); }
    head.append(el('div', 'serial', pad(t.position, 3)), shot, song, el('span', 'pill label p-' + s, LABEL[s]));
    head.onclick = () => {
      const was = item.classList.toggle('open'); head.setAttribute('aria-expanded', String(was));
      if (was) item.append(detail(t)); else item.lastChild.remove();
    };
    item.append(head); box.append(item);
  };
  // Unsearched tracks go last, under a note; every row keeps its playlist number.
  const rest = shown.filter(manual);
  shown.filter(t => !manual(t)).forEach(row);
  if (rest.length) box.append(el('div', 'byhand', '以下 ' + rest.length + ' 首尚未搜尋，請手動更新：展開曲目，貼上 YouTube 網址後核准。'));
  rest.forEach(row);
}
function open(position) {
  const item = document.getElementById('t' + position); if (!item) return;
  if (!item.classList.contains('open')) item.firstChild.click();
  item.scrollIntoView({block: 'start'});
}
draw();
if (SINK) document.getElementById('mode').textContent = SINK.mode || '審核模式 · 展開曲目即可核准或更換影片';
if (/^#t[0-9]+$/.test(location.hash)) open(Number(location.hash.slice(2)));
return {draw: draw, open: open};
}
if (window.UNSEAL) window.UNSEAL(boot); else boot(JSON.parse(document.getElementById('data').textContent));
</script>
</body>
</html>
"""


KINDS = {"official_music_video": "官方 MV", "official_performance": "官方表演影片", "official_live": "官方現場演出",
         "official_visualizer": "官方視覺化影片", "official_lyric_video": "官方歌詞影片", "official_audio": "官方音訊",
         "artist_official_other": "藝人官方頻道其他影片", "label_official_other": "唱片公司官方頻道其他影片", "topic_audio": "Topic 自動產生音訊"}


def suggest(candidate, rules):
    """Starting point for the reviewer's type choice; the person decides."""
    if candidate["source_type"] != "unknown":
        return candidate["source_type"]
    if candidate["channel_title"].endswith(" - Topic"):
        return "topic_audio"
    return next((kind for kind, pattern in rules["video_types"].items() if re.search(pattern, candidate["title"], re.I)), "artist_official_other")


def build(slug, data, mapped, candidates, artists, rules, generated_at):
    total = len(data["tracks"])
    search = [candidates["tracks"][str(t["position"])]["search_status"] for t in data["tracks"]]
    done, failed = search.count("completed"), search.count("failed")
    status = [r["status"] for r, s in zip(mapped["tracks"], search) if s == "completed"]
    matched, review, missing = status.count("matched"), status.count("review"), status.count("not_found")
    aliased = sum(any(a["search"] != n for a, n in zip(artists[t["position"]], t["artists"])) for t in data["tracks"]) if artists else 0
    approved = sum(r["approved"] for r in mapped["tracks"])
    steps = [
        {"name": "匯入 Spotify 歌單", "state": "done", "value": f"{total} 首", "note": "保留 Spotify 原始順序"},
        {"name": "藝人別名", "state": "done" if artists else "waiting", "value": f"{aliased} 首" if artists else "未套用",
         "note": "以已確認別名搜尋與比對" if artists else "缺少別名表或此歌單的 artist-inventory.json"},
        {"name": "搜尋 YouTube 候選", "state": "done" if done == total else "active" if done or failed else "waiting",
         "value": f"{done} / {total}", "note": f"尚未搜尋 {total - done - failed} 首" + (f"，失敗 {failed} 首（resume 會重試）" if failed else ""),
         "bar": [["ok", done], ["bad", failed]]},
        {"name": "登錄官方頻道", "state": "active" if rules["channels"] else "waiting", "value": f"{len(rules['channels'])} 個",
         "note": "附證據登錄於比對規則後才會自動配對"},
        {"name": "自動比對", "state": "done" if done == total and not review else "active" if matched else "waiting",
         "value": f"{matched - approved} 首", "note": f"已搜尋曲目中：待審核 {review}、找不到 {missing}",
         "bar": [["ok", matched], ["warn", review], ["bad", missing]]},
        {"name": "人工審核", "state": "done" if done == total and not review else "active" if approved else "waiting",
         "value": f"{approved} 首", "note": f"已核准；還有 {review} 首待審核"},
    ]
    tracks = []
    for t, row, state in zip(data["tracks"], mapped["tracks"], search):
        entry = candidates["tracks"][str(t["position"])]
        shown = sorted(row["assessments"], key=lambda c: (c["rejected"], len(c["reasons"])))
        manual = {c["video_id"] for c in entry.get("manual", [])}
        tracks.append({
            "position": t["position"], "spotify_track_id": t["spotify_track_id"], "track": t["track_name"], "original": "、".join(t["artists"]),
            "artists": "、".join(a["search"] for a in artists[t["position"]]) if artists else "、".join(t["artists"]),
            "search": state, "status": row["status"], "reason": row["reason"], "url": row["youtube_url"],
            "source_type": row["source_type"], "approved": row["approved"],
            # Thumbnail: the selected video, else the most plausible candidate still in play.
            "thumb": row["youtube_video_id"] or next((c["video_id"] for c in shown if not c["rejected"]), None),
            "queries": [q for q in (entry.get("query"), entry.get("fallback", {}).get("query")) if q],
            "candidates": [{"video_id": c["video_id"], "title": c["title"], "channel": c["channel_title"], "channel_id": c["channel_id"],
                            "source_type": c["source_type"], "reasons": c["reasons"], "rejected": c["rejected"],
                            "suggested": suggest(c, rules), "manual": c["video_id"] in manual} for c in shown]})
    return {"playlist": data["playlist_name"], "slug": slug, "generated_at": generated_at, "steps": steps, "tracks": tracks,
            "kinds": [[kind, KINDS[kind]] for kind in rules["priority"]]}


def embed(value):
    # Titles and channel names are untrusted: keep them inside JSON and out of the markup.
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def page(payload, remote=""):
    # Insert the extra markup first so text inside the data can never be taken for the placeholder.
    return PAGE.replace("__REMOTE__", remote).replace("__DATA__", payload)


def render(path, *args):
    write(path / "dashboard.html", page(embed(build(path.name, *args))))

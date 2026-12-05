"""Self-contained progress page for one playlist. Derived output only: never read back."""
import json

from .storage import write

PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>進度追蹤</title>
<style>
:root { --bg:#f6f5f1; --card:#fff; --ink:#1d1d1b; --mute:#6b6a65; --line:#e2e0d8; --ok:#1f7a4d; --okbg:#e3f3ea;
  --warn:#9a6200; --warnbg:#fbefd5; --bad:#a8322a; --badbg:#f9e3e0; --idle:#6b6a65; --idlebg:#ecebe5; --accent:#2b5fd9; }
@media (prefers-color-scheme: dark) { :root { --bg:#161614; --card:#201f1c; --ink:#eceae3; --mute:#a09e96; --line:#35332e;
  --ok:#6fd09c; --okbg:#173326; --warn:#e9b755; --warnbg:#3a2e12; --bad:#f08a80; --badbg:#3d1c19; --idle:#a09e96; --idlebg:#2b2a26; --accent:#8fb0ff; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.55 -apple-system,"PingFang TC","Noto Sans TC","Microsoft JhengHei",sans-serif; }
main { max-width:1080px; margin:0 auto; padding:28px 16px 64px; }
h1 { font-size:26px; margin:0 0 2px; } h2 { font-size:17px; margin:34px 0 12px; }
.sub { color:var(--mute); font-size:13px; }
.steps { display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:12px; margin-top:20px; }
.step { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
.step .top { display:flex; justify-content:space-between; align-items:center; gap:8px; }
.step .name { font-weight:600; } .step .big { font-size:24px; font-weight:700; margin:6px 0 2px; font-variant-numeric:tabular-nums; }
.step .note { color:var(--mute); font-size:13px; }
.tag { display:inline-block; padding:1px 9px; border-radius:99px; font-size:12px; font-weight:600; white-space:nowrap; }
.done,.matched,.completed { color:var(--ok); background:var(--okbg); } .active,.review { color:var(--warn); background:var(--warnbg); }
.failed,.not_found { color:var(--bad); background:var(--badbg); } .waiting,.pending { color:var(--idle); background:var(--idlebg); }
.bar { display:flex; height:10px; border-radius:99px; overflow:hidden; background:var(--idlebg); margin-top:10px; }
.bar i { display:block; height:100%; } .bar .b-ok { background:var(--ok); } .bar .b-warn { background:var(--warn); } .bar .b-bad { background:var(--bad); }
.tools { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:10px; }
.tools button, .tools input { font:inherit; color:inherit; background:var(--card); border:1px solid var(--line); border-radius:8px; padding:6px 12px; }
.tools button { cursor:pointer; } .tools button.on { border-color:var(--accent); color:var(--accent); font-weight:600; }
.tools input { flex:1; min-width:160px; }
.wrap { background:var(--card); border:1px solid var(--line); border-radius:12px; overflow-x:auto; }
table { width:100%; border-collapse:collapse; } th, td { text-align:left; padding:9px 12px; border-bottom:1px solid var(--line); vertical-align:top; }
th { font-size:12px; color:var(--mute); font-weight:600; white-space:nowrap; } tr.row { cursor:pointer; } tr.row:hover { background:var(--idlebg); }
td.n { color:var(--mute); font-variant-numeric:tabular-nums; width:1%; } .orig { color:var(--mute); font-size:12px; }
a { color:var(--accent); } .detail td { background:var(--bg); } .cand { padding:7px 0; border-bottom:1px dashed var(--line); } .cand:last-child { border:0; }
.cand .why { color:var(--mute); font-size:13px; } .empty { color:var(--mute); padding:18px; text-align:center; }
</style>
</head>
<body>
<main>
<h1 id="title"></h1>
<div class="sub" id="meta"></div>
<div class="steps" id="steps"></div>
<h2>逐首狀態</h2>
<div class="tools" id="tools"></div>
<div class="wrap"><table><thead><tr><th>#</th><th>藝人</th><th>歌曲</th><th>搜尋</th><th>比對</th><th>結果／原因</th></tr></thead><tbody id="rows"></tbody></table></div>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const LABEL = {done:'完成', active:'進行中', waiting:'尚未開始', matched:'已配對', review:'待審核', not_found:'找不到',
  completed:'已搜尋', pending:'未搜尋', failed:'失敗'};
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function link(href, text) { const a = el('a', null, text); a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a; }
document.title = D.playlist + ' — 進度追蹤';
document.getElementById('title').textContent = D.playlist + ' — 進度追蹤';
document.getElementById('meta').textContent = '共 ' + D.tracks.length + ' 首 · 更新於 ' + new Date(D.generated_at).toLocaleString('zh-TW') + ' · 重新整理頁面即可看到最新狀態';
const steps = document.getElementById('steps');
D.steps.forEach((s, i) => {
  const box = el('div', 'step'), top = el('div', 'top');
  top.append(el('span', 'name', (i + 1) + '. ' + s.name), el('span', 'tag ' + s.state, LABEL[s.state]));
  box.append(top, el('div', 'big', s.value), el('div', 'note', s.note));
  if (s.bar) { const bar = el('div', 'bar'); s.bar.forEach(([cls, n]) => { const part = el('i', 'b-' + cls); part.style.width = (100 * n / D.tracks.length) + '%'; bar.append(part); }); box.append(bar); }
  steps.append(box);
});
let filter = 'all', query = '';
const FILTERS = [['all', '全部'], ['matched', '已配對'], ['review', '待審核'], ['not_found', '找不到'], ['pending', '未搜尋']];
const tools = document.getElementById('tools');
function match(t, f) { return f === 'all' || (f === 'pending' ? t.search !== 'completed' : t.search === 'completed' && t.status === f); }
function draw() {
  tools.replaceChildren();
  FILTERS.forEach(([key, text]) => {
    const b = el('button', key === filter ? 'on' : '', text + ' ' + D.tracks.filter(t => match(t, key)).length);
    b.onclick = () => { filter = key; draw(); }; tools.append(b);
  });
  const input = el('input'); input.placeholder = '搜尋藝人或歌名'; input.value = query;
  input.oninput = () => { query = input.value; rows(); }; tools.append(input);
  rows();
}
function rows() {
  const body = document.getElementById('rows'); body.replaceChildren();
  const q = query.trim().toLowerCase();
  const shown = D.tracks.filter(t => match(t, filter) && (!q || (t.artists + ' ' + t.original + ' ' + t.track).toLowerCase().includes(q)));
  if (!shown.length) { const tr = el('tr'), td = el('td', 'empty', '沒有符合的曲目'); td.colSpan = 6; tr.append(td); body.append(tr); return; }
  shown.forEach(t => {
    const tr = el('tr', 'row'), artist = el('td', null, t.artists);
    if (t.original !== t.artists) artist.append(el('div', 'orig', t.original));
    const result = el('td');
    if (t.url) { result.append(link(t.url, t.source_type + (t.approved ? '（人工核准）' : ''))); } else { result.textContent = t.reason; }
    const s = el('td'), m = el('td');
    s.append(el('span', 'tag ' + t.search, LABEL[t.search]));
    if (t.search === 'completed') m.append(el('span', 'tag ' + t.status, LABEL[t.status]));
    tr.append(el('td', 'n', t.position), artist, el('td', null, t.track), s, m, result);
    tr.onclick = () => {
      if (tr.nextSibling && tr.nextSibling.className === 'detail') { tr.nextSibling.remove(); return; }
      const d = el('tr', 'detail'), td = el('td'); td.colSpan = 6;
      if (t.queries.length) td.append(el('div', 'sub', '查詢：' + t.queries.join(' ／ ')));
      if (!t.candidates.length) td.append(el('div', 'sub', t.search === 'completed' ? '沒有候選影片' : '尚未搜尋'));
      t.candidates.forEach(c => {
        const box = el('div', 'cand'), head = el('div');
        head.append(link('https://www.youtube.com/watch?v=' + c.video_id, c.title), document.createTextNode(' — '), link('https://www.youtube.com/channel/' + c.channel_id, c.channel));
        box.append(head, el('div', 'why', c.reasons.length ? c.reasons.join('；') : '符合規則（' + c.source_type + '）'));
        td.append(box);
      });
      d.append(td); tr.after(d);
    };
    body.append(tr);
  });
}
draw();
</script>
</body>
</html>
"""


def build(data, mapped, candidates, artists, rules, approvals, generated_at):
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
        tracks.append({
            "position": t["position"], "track": t["track_name"], "original": "、".join(t["artists"]),
            "artists": "、".join(a["search"] for a in artists[t["position"]]) if artists else "、".join(t["artists"]),
            "search": state, "status": row["status"], "reason": row["reason"], "url": row["youtube_url"],
            "source_type": row["source_type"], "approved": row["approved"],
            "queries": [q for q in (entry.get("query"), entry.get("fallback", {}).get("query")) if q],
            "candidates": [{"video_id": c["video_id"], "title": c["title"], "channel": c["channel_title"], "channel_id": c["channel_id"],
                            "source_type": c["source_type"], "reasons": c["reasons"]} for c in shown]})
    return {"playlist": data["playlist_name"], "generated_at": generated_at, "steps": steps, "tracks": tracks}


def render(path, *args):
    # Titles and channel names are untrusted: keep them inside JSON and out of the markup.
    payload = json.dumps(build(*args), ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    write(path / "dashboard.html", PAGE.replace("__DATA__", payload))

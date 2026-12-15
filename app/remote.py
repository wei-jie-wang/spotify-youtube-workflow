"""Review by other people: a password-protected static page out, a decision file back in.

The exported page carries the playlist data encrypted (PBKDF2-HMAC-SHA256 → AES-256-GCM, decrypted by the
browser's WebCrypto), records decisions in the reviewer's browser and downloads them as JSON. Nothing in the
page talks to a server. The owner checks and applies that file with import-review.
"""
import base64
import json
import os
import secrets
import unicodedata

from . import aliases, dashboard, validation, youtube
from .api import APIError
from .matching import load_rules
from .storage import digest, read, write
from .workflow import add_candidate, approve, folder, now, pool

ITERATIONS = 600000
MIN_PASSWORD = 12

REMOTE = """<style>
/* Sealed review page: the same black masthead world, shown as a lock screen until the password opens it. */
.seal { position:fixed; inset:0; z-index:10; background:var(--black); color:var(--white); overflow:auto; }
.seal .wrap { min-height:100%; display:flex; flex-direction:column; }
.seal h1 { font-size:clamp(56px,12vw,170px); }
.seal form { display:grid; gap:14px; max-width:520px; padding:34px 0 60px; }
.seal input { font:inherit; font-size:18px; padding:10px 0; background:none; color:var(--white); border:0; border-bottom:1px solid var(--white); }
.seal input::placeholder { color:var(--ash); }
.seal .act { justify-self:start; background:var(--black); color:var(--white); border-color:var(--white); }
.seal .act:hover { background:var(--white); color:var(--black); }
.seal .note { color:var(--fog); font-size:13px; }
.seal .msg { font-size:13px; }
.queued .serial { color:var(--blue); } .why.queued { color:var(--blue); margin-top:8px; }
.add .hint { flex-basis:100%; text-align:right; font-size:12px; }
.outbox { position:sticky; bottom:0; z-index:5; background:var(--black); color:var(--white); border-top:4px double var(--white); }
.outbox .wrap { display:flex; flex-wrap:wrap; align-items:center; gap:10px 22px; padding:14px 28px; }
.outbox b { font-family:var(--display); font-weight:400; font-size:28px; line-height:1; }
.outbox input { font:inherit; font-size:14px; padding:6px 0; min-width:180px; background:none; color:var(--white); border:0; border-bottom:1px solid var(--white); }
.outbox input::placeholder { color:var(--ash); }
.outbox .act { margin:0 0 0 auto; background:var(--white); color:var(--black); border-color:var(--white); }
.outbox .act:hover { background:var(--blue); border-color:var(--blue); color:var(--white); }
.outbox .msg { flex-basis:100%; color:var(--fog); min-height:0; }
</style>
<div class="seal mast" id="seal"><div class="wrap">
  <div class="bar label"><span>Spotify — YouTube · The Playlist Index</span><span>Private Review</span></div>
  <h1>Sealed</h1>
  <div class="deck"><em>審核頁已加密</em><span class="label">請輸入擁有者另外提供的密碼</span></div>
  <form id="unlock" autocomplete="off">
    <input type="password" id="password" placeholder="密碼" aria-label="密碼" autocomplete="current-password" required>
    <button class="act label" type="submit" id="open">解鎖</button>
    <div class="msg" id="sealmsg" role="alert"></div>
    <div class="note">密碼只在這台電腦的瀏覽器內用來解密，不會送出也不會保存。你的決定會留在此瀏覽器，重新整理後仍在；完成後按頁面底部的「匯出決定檔」，把下載的檔案交給擁有者。</div>
  </form>
</div></div>
<script>
(() => {
const ENVELOPE = JSON.parse(document.getElementById('data').textContent);
const bytes = s => Uint8Array.from(atob(s), ch => ch.charCodeAt(0));
async function unseal(password) {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(password.normalize('NFC')), 'PBKDF2', false, ['deriveKey']);
  const key = await crypto.subtle.deriveKey({name: 'PBKDF2', hash: 'SHA-256', salt: bytes(ENVELOPE.salt), iterations: ENVELOPE.iterations},
    base, {name: 'AES-GCM', length: 256}, false, ['decrypt']);
  return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name: 'AES-GCM', iv: bytes(ENVELOPE.nonce)}, key, bytes(ENVELOPE.ciphertext))));
}
// Same rules as app/youtube.py video_id: watch, youtu.be, shorts, embed, live, or a bare 11-character ID.
function videoId(value) {
  value = value.trim();
  if (/^[\\w-]{11}$/.test(value)) return value;
  let u; try { u = new URL(value); } catch (e) { return null; }
  const host = u.hostname.replace(/^(www|m|music)\\./, ''), web = u.protocol === 'http:' || u.protocol === 'https:', parts = u.pathname.replace(/^\\/+|\\/+$/g, '').split('/');
  let found = null;
  if (web && host === 'youtu.be') found = parts.join('/');
  else if (web && host === 'youtube.com') found = parts.length === 1 && parts[0] === 'watch' ? u.searchParams.get('v') : parts.length === 2 && ['shorts', 'embed', 'live'].includes(parts[0]) ? parts[1] : null;
  return found && /^[\\w-]{11}$/.test(found) ? found : null;
}
window.UNSEAL = boot => {
  const form = document.getElementById('unlock'), input = document.getElementById('password'), button = document.getElementById('open'), msg = document.getElementById('sealmsg');
  if (!window.crypto || !crypto.subtle) { msg.textContent = '這個瀏覽器無法在此頁使用 WebCrypto 解密。請用最新版 Chrome、Edge、Firefox 或 Safari 直接開啟檔案。'; button.disabled = true; return; }
  form.onsubmit = event => {
    event.preventDefault(); button.disabled = true; msg.textContent = '解密中…';
    unseal(input.value).then(D => {
      input.value = '';
      window.REVIEW_SINK = offlineSink(D);
      document.getElementById('seal').remove();
      const view = boot(D);
      window.REVIEW_SINK.attach(view);
    }).catch(e => { button.disabled = false; msg.textContent = e && e.name === 'OperationError' ? '密碼錯誤，請再試一次。' : '無法開啟：' + (e && e.message || e); input.select(); });
  };
  input.focus();
};
function offlineSink(D) {
  const KEY = 'spotify-youtube-review:' + D.export_id;
  let store = {reviewer: '', decisions: {}, videos: {}}, durable = true;
  try { store = Object.assign(store, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) { durable = false; }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { durable = false; } count(); };
  const bar = document.createElement('div'), wrap = document.createElement('div'), total = document.createElement('b'), what = document.createElement('span');
  const name = document.createElement('input'), go = document.createElement('button'), msg = document.createElement('div');
  bar.className = 'outbox'; wrap.className = 'wrap'; what.className = 'label'; go.className = 'act label'; go.type = 'button'; msg.className = 'msg';
  name.type = 'text'; name.maxLength = 100; name.placeholder = '審核者名稱（必填）'; name.setAttribute('aria-label', '審核者名稱'); name.value = store.reviewer;
  name.oninput = () => { store.reviewer = name.value; save(); };
  go.textContent = '匯出決定檔';
  wrap.append(total, what, name, go, msg); bar.append(wrap);
  function count() {
    const n = Object.keys(store.decisions).length;
    total.textContent = n; what.textContent = '筆待匯出的決定';
    msg.textContent = durable ? '決定保存在這個瀏覽器；清除瀏覽資料前請先匯出。' : '注意：這個瀏覽器無法保存決定，重新整理後會遺失，請盡快匯出。';
  }
  go.onclick = () => {
    const decisions = Object.values(store.decisions).sort((a, b) => a.position - b.position);
    if (!name.value.trim()) { msg.textContent = '請先填寫審核者名稱。'; name.focus(); return; }
    if (!decisions.length) { msg.textContent = '還沒有任何決定可以匯出。'; return; }
    const file = {export_id: D.export_id, source_hash: D.source_hash, reviewer: name.value.trim(), exported_at: new Date().toISOString(), decisions: decisions};
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(file, null, 2) + '\\n'], {type: 'application/json'}));
    a.download = 'review-decisions-' + D.export_id.slice(0, 8) + '.json';
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    msg.textContent = '已下載 ' + decisions.length + ' 筆決定。請把檔案交給擁有者匯入；此頁的決定仍保留，可繼續修改後再匯出。';
  };
  // YouTube's public oEmbed endpoint names a video without an API key. Only the video ID is sent.
  async function lookup(id) {
    if (store.videos[id]) return store.videos[id];
    let r;
    try {
      r = await fetch('https://www.youtube.com/oembed?format=json&url=' + encodeURIComponent('https://www.youtube.com/watch?v=' + id),
        {credentials: 'omit', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(10000)});
    } catch (e) { return null; }
    if (r.status === 400 || r.status === 404) throw new Error('YouTube 上找不到這支影片，請確認網址是否正確。');
    const info = r.ok ? await r.json().catch(() => null) : null;
    // A video that forbids embedding answers 401: it exists, but stays unnamed until the owner's import.
    if (!info || typeof info.title !== 'string' || !info.title) return null;
    store.videos[id] = {title: info.title, channel: String(info.author_name || '')}; save();
    return store.videos[id];
  }
  function decide(t, videoIdValue, kind, note, supplied) {
    if (!note || !note.trim()) throw new Error('核准需提供審核說明');
    // A video supplied by URL carries no type: the owner's import works it out once the video has been looked up.
    const decision = {position: t.position, spotify_track_id: t.spotify_track_id, video_id: videoIdValue, note: note.trim().slice(0, 500), supplied: supplied};
    if (kind) decision.source_type = kind;
    store.decisions[t.position] = decision;
    save();
  }
  return {
    offline: true,
    mode: '離線審核 · 決定留在此瀏覽器，完成後匯出決定檔',
    pending: position => store.decisions[position] || null,
    approve: (t, c, kind, note) => decide(t, c.video_id, kind, note, false),
    video: id => store.videos[id] || null,
    lookup: lookup,
    candidate: async (t, url, note) => {
      const found = videoId(url);
      if (!found) throw new Error('請提供 YouTube 影片網址，例如 https://www.youtube.com/watch?v=...');
      if (!note || !note.trim()) throw new Error('核准需提供審核說明');
      const listed = t.candidates.find(c => c.video_id === found);
      if (!listed) await lookup(found);
      decide(t, found, listed ? listed.suggested : null, note, !listed);
    },
    revoke: position => { delete store.decisions[position]; save(); },
    attach: () => { document.body.append(bar); count(); },
  };
}
})();
</script>
"""


def _crypto():
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    except ImportError:
        raise ValueError("匯出審核頁需要 cryptography 套件，請在專案目錄執行 python -m pip install -e .") from None
    return hashes, AESGCM, PBKDF2HMAC


def _key(password, salt, iterations):
    hashes, _, PBKDF2HMAC = _crypto()
    secret = unicodedata.normalize("NFC", password).encode("utf-8")
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations).derive(secret)


def check_password(password):
    if len(unicodedata.normalize("NFC", password or "")) < MIN_PASSWORD:
        raise ValueError(f"密碼至少需要 {MIN_PASSWORD} 個字元")


def seal(plaintext, password):
    """AES-256-GCM envelope; the 16-byte tag is appended to the ciphertext, as WebCrypto expects."""
    check_password(password)
    _, AESGCM, _ = _crypto()
    salt, nonce = os.urandom(16), os.urandom(12)
    sealed = AESGCM(_key(password, salt, ITERATIONS)).encrypt(nonce, plaintext, None)
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return {"v": 1, "kdf": "PBKDF2-HMAC-SHA256", "iterations": ITERATIONS, "cipher": "AES-256-GCM",
            "salt": b64(salt), "nonce": b64(nonce), "ciphertext": b64(sealed)}


def unseal(envelope, password):
    _, AESGCM, _ = _crypto()
    raw = {k: base64.b64decode(envelope[k]) for k in ("salt", "nonce", "ciphertext")}
    return AESGCM(_key(password, raw["salt"], envelope["iterations"])).decrypt(raw["nonce"], raw["ciphertext"], None)


def export(root, slug, rules_path, out, password, aliases_path=None):
    """Write <out>/index.html. Reads the playlist folder only; never writes to it."""
    check_password(password)
    _crypto()
    path = folder(root, slug)
    data = read(path / "spotify.json")
    if data is None:
        raise ValueError(f"找不到歌單：{slug}")
    validation.source(data)
    mapped, candidates = read(path / "youtube-mapping.json"), read(path / "youtube-candidates.json")
    if mapped is None or candidates is None:
        raise ValueError("請先執行 map-youtube 或 review")
    validation.mapping(data, mapped)
    validation.candidates(data, candidates)
    rules = load_rules(rules_path)
    artists = aliases.resolve(aliases_path or root / "data/artists/aliases.json", path / "artist-inventory.json", data)
    exported_at = now()
    payload = dict(dashboard.build(slug, data, mapped, candidates, artists, rules, exported_at),
                   export_id=secrets.token_urlsafe(16), source_hash=digest(data), exported_at=exported_at)
    envelope = seal(json.dumps(payload, ensure_ascii=False).encode("utf-8"), password)
    target = out / "index.html"
    write(target, dashboard.page(dashboard.embed(envelope), REMOTE))
    return target, payload["export_id"]


def import_review(root, slug, file, rules_path, aliases_path=None, overwrite=False, dry_run=False, video_fn=None):
    """Apply a reviewer's decision file. Returns [(outcome, position, message)], outcome in applied/same/skipped/failed.

    Each decision stands alone: one failure (bad video, quota error) does not stop the rest, and running the same
    file again resumes, because decisions already recorded count as "same".
    """
    try:
        doc = json.loads(file.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"決定檔不是有效的 JSON：{error}") from None
    validation.schema(doc, validation.DECISIONS)
    path = folder(root, slug)
    data = read(path / "spotify.json")
    if data is None:
        raise ValueError(f"找不到歌單：{slug}")
    validation.source(data)
    if doc["source_hash"] != digest(data):
        raise ValueError("決定檔的 Spotify 快照與目前歌單不同，整份拒絕")
    video_fn = video_fn or youtube.video
    reviewer = {"name": doc["reviewer"].strip(), "via": "import-review", "export_id": doc["export_id"]}
    results, seen = [], set()
    for d in doc["decisions"]:
        position, video = d["position"], d["video_id"]
        try:
            if position in seen:
                raise ValueError("同一首曲目在決定檔中出現多次")
            seen.add(position)
            if position > len(data["tracks"]):
                raise ValueError("position 超出範圍")
            if data["tracks"][position - 1]["spotify_track_id"] != d["spotify_track_id"]:
                raise ValueError("曲目 ID 與目前歌單的這個位置不符")
            note = d["note"].strip()
            existing = read(path / "approvals.json", {}).get(str(position))
            if existing:
                chosen = existing["selection"]
                if (chosen["youtube_video_id"], chosen["reason"]) == (video, note) and d.get("source_type") in (None, chosen["source_type"]):
                    results.append(("same", position, video))
                    continue
                if chosen["youtube_video_id"] != video and not overwrite:
                    results.append(("skipped", position, f"已有人工核准 {chosen['youtube_video_id']}，決定檔為 {video}（加 --overwrite 覆寫）"))
                    continue
            candidates = read(path / "youtube-candidates.json")
            validation.candidates(data, candidates)
            listed = any(c["video_id"] == video for c in pool(candidates["tracks"][str(position)]))
            if not listed and not d["supplied"]:
                raise ValueError("影片不在該曲目的候選池內")
            taken = next((r["position"] for r in read(path / "youtube-mapping.json")["tracks"]
                          if r["status"] == "matched" and r["youtube_video_id"] == video and r["position"] != position), None)
            if taken:
                raise ValueError(f"影片已配對給第 {taken} 首")
            if dry_run:
                results.append(("applied", position, video + ("（網址提出，匯入時以 1 單位配額查詢）" if not listed else "")))
                continue
            if not listed:
                add_candidate(root, slug, position, video_fn(youtube.video_id(video)), rules_path, aliases_path)
            kind = d.get("source_type")
            if kind is None:
                # The reviewer was not asked for a type; take the one worked out from the title and channel.
                rows = read(path / "youtube-mapping.json")["tracks"][position - 1]["assessments"]
                kind = dashboard.suggest(next(c for c in rows if c["video_id"] == video), load_rules(rules_path))
            approve(root, slug, position, video, kind, note, rules_path, aliases_path, reviewer=reviewer)
            results.append(("applied", position, video))
        except (ValueError, APIError, OSError, KeyError, TypeError) as error:
            results.append(("failed", position, str(error)))
    return results

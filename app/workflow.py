from contextlib import contextmanager
from datetime import datetime, timezone
import errno
import html
import os
import re
if os.name == "nt":
    import msvcrt
else:
    import fcntl
from . import aliases, dashboard, validation, youtube
from .matching import load_rules, match, text_match
from .storage import digest, read, write


def now():
    return datetime.now(timezone.utc).isoformat()


def md(value):
    return html.escape(str(value)).replace("|", "&#124;").replace("\n", " ").replace("\r", " ").replace("[", "&#91;").replace("]", "&#93;")


@contextmanager
def lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".workflow.lock").open("a+b") as handle:
        # Windows locks a byte range; keep a byte in the shared lock file.
        if os.name == "nt":
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
        try:
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise ValueError("另一個 workflow 正在執行。") from None
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def folder(root, slug):
    if not re.fullmatch(r"[\w-]+", slug):
        raise ValueError("playlist slug 只能含文字、數字、底線與連字號")
    return root / "data/playlists" / slug


def render_spotify(path, data):
    lines = [f"# {md(data['playlist_name'])}", "", "| # | Artist | Track | Album |", "|---|---|---|---|"]
    lines += [f"| {t['position']} | {md(', '.join(t['artists']))} | {md(t['track_name'])} | {md(t['album'])} |" for t in data["tracks"]]
    write(path / "spotify.md", "\n".join(lines) + "\n")


def import_source(root, data):
    validation.source(data)
    slug = (re.sub(r"[^\w-]+", "-", data["playlist_name"]).strip("-") or "playlist") + "-" + data["spotify_playlist_id"]
    path = folder(root, slug)
    old = read(path / "spotify.json")
    if old is not None and digest(old) != digest(data):
        raise ValueError("來源歌單已變動；為保留人工核准，請用不同 --root 匯入新快照。")
    write(path / "spotify.json", data)
    render_spotify(path, data)
    return slug


def pool(entry):
    """Search results plus videos a person supplied by URL (kept apart under "manual")."""
    seen = {c["video_id"] for c in entry["candidates"]}
    return entry["candidates"] + [c for c in entry.get("manual", []) if c["video_id"] not in seen]


def render(path, data, mapped, candidates):
    lines = [f"# {md(data['playlist_name'])} — YouTube Mapping", "", "| # | Artist | Track | YouTube | Type | Status | Confidence |", "|---|---|---|---|---|---|---|"]
    review = [f"# {md(data['playlist_name'])} — Review", ""]
    for row in mapped["tracks"]:
        link = f"[YouTube]({row['youtube_url']})" if row["youtube_url"] else "—"
        lines.append(f"| {row['position']} | {md(', '.join(row['artists']))} | {md(row['track'])} | {link} | {row['source_type']} | {row['status']} | {row['confidence']} |")
        if row["status"] == "review":
            review += [f"## #{row['position']} {md(', '.join(row['artists']))} — {md(row['track'])}", "",
                       f"Spotify: https://open.spotify.com/track/{row['spotify_track_id']}", "", f"Current status: review — {md(row['reason'])}", ""]
            entry = candidates["tracks"][str(row["position"])]
            if entry.get("query"):
                searched = [entry["query"]] + ([entry["fallback"]["query"]] if entry.get("fallback") else [])
                review += ["Search: " + md(" ／ ".join(searched)), ""]
            for c in row["assessments"]:
                review += [f"- {md(c['title'])}", f"  - Channel: {md(c['channel_title'])} ({c['channel_id']})",
                           f"  - Type: {c['source_type']}", f"  - URL: https://www.youtube.com/watch?v={c['video_id']}",
                           f"  - Reasons: {md('; '.join(c['reasons']))}"]
            review.append("")
    write(path / "youtube-mapping.md", "\n".join(lines) + "\n")
    write(path / "review.md", "\n".join(review).rstrip() + "\n")


def run(root, slug, rules_path, refresh=False, offline=False, search_fn=None, aliases_path=None):
    path = folder(root, slug)
    data = read(path / "spotify.json")
    validation.source(data)
    rules = load_rules(rules_path)
    source_hash = digest(data)
    candidates = read(path / "youtube-candidates.json", {"source_hash": source_hash, "tracks": {}})
    if candidates["source_hash"] != source_hash:
        raise ValueError("Candidates 與 Spotify 快照不同")
    for t in data["tracks"]:
        candidates["tracks"].setdefault(str(t["position"]), {"search_status": "pending", "candidates": []})
    cache_path = root / "cache/youtube-search.json"
    cache = read(cache_path, {})
    approvals = read(path / "approvals.json", {})
    validation.schema(approvals, validation.APPROVALS)
    history = read(path / "mapping-history.json", [])
    search_fn = search_fn or youtube.search
    # Confirmed aliases apply only when the playlist's inventory ties names to Spotify Artist IDs.
    artists = aliases.resolve(aliases_path or root / "data/artists/aliases.json", path / "artist-inventory.json", data)

    def names(t):
        return [a["names"] for a in artists[t["position"]]] if artists else None

    def persist():
        rows = []
        for t in data["tracks"]:
            entry = candidates["tracks"][str(t["position"])]
            row = match(t, pool(entry), rules, names(t))
            if entry["search_status"] != "completed":
                row.update(status="review", confidence="low", youtube_video_id=None, youtube_url=None,
                           source_type="unknown", reason="搜尋尚未完成：" + entry["search_status"])
            approval = approvals.get(str(t["position"]))
            if approval:
                if approval["track_hash"] != digest(t):
                    raise ValueError("人工核准的曲目與來源不同")
                row.update(approval["selection"], approved=True)
            rows.append(row)
        # Do not silently approve the same video for two distinct songs.
        video_tracks = {}
        for row in rows:
            if row["status"] == "matched":
                video_tracks.setdefault(row["youtube_video_id"], set()).add(row["spotify_track_id"])
        for row in rows:
            if len(video_tracks.get(row["youtube_video_id"], set())) > 1 and not row["approved"]:
                row.update(status="review", confidence="medium", youtube_video_id=None, youtube_url=None,
                           source_type="unknown", reason="不同歌曲指向同一影片")
        mapped = {"source_hash": source_hash, "rules_hash": digest(rules),
                  "aliases_hash": digest(artists) if artists else None, "tracks": rows}
        validation.mapping(data, mapped)
        validation.candidates(data, candidates)
        write(path / "youtube-candidates.json", candidates)
        write(path / "youtube-mapping.json", mapped)
        render(path, data, mapped, candidates)
        dashboard.render(path, data, mapped, candidates, artists, rules, now())
        return mapped

    persist()
    refreshed = set()

    def search(query):
        cache_key = digest({"query": query, "maxResults": 10, "type": "video", "version": 1})
        if cache_key not in cache or (refresh and cache_key not in refreshed):
            found = search_fn(query)
            validation.schema(found, {"type": "array", "items": validation.CANDIDATE})
            cache[cache_key] = {"query": query, "searched_at": now(), "candidates": found}
            write(cache_path, cache)
            refreshed.add(cache_key)
        return cache[cache_key]

    for t in data["tracks"]:
        key = str(t["position"])
        entry = candidates["tracks"][key]
        if offline or (entry["search_status"] == "completed" and not refresh):
            continue
        wanted = aliases.queries(t, artists[t["position"]] if artists else None)
        try:
            result = dict(search(wanted[0]))
            # Spend a second search on Spotify's original names only when the preferred
            # names found nothing naming both the track and all its artists.
            if len(wanted) > 1 and not any(all(text_match(t, c, names(t))) for c in result["candidates"]):
                extra = search(wanted[1])
                seen = {c["video_id"] for c in result["candidates"]}
                result["candidates"] = result["candidates"] + [c for c in extra["candidates"] if c["video_id"] not in seen]
                result["fallback"] = {"query": extra["query"], "searched_at": extra["searched_at"]}
            previous = entry.get("history", [])
            if entry["search_status"] == "completed":
                previous.append({k: v for k, v in entry.items() if k not in ("history", "manual")})
            candidates["tracks"][key] = dict(result, search_status="completed", history=previous)
            if entry.get("manual"):
                candidates["tracks"][key]["manual"] = entry["manual"]
        except Exception:
            entry["search_status"] = "failed"
            persist()
            raise
        persist()
    mapped = persist()
    if not history or digest(history[-1]["mapping"]) != digest(mapped):
        history.append({"at": now(), "mapping": mapped})
        write(path / "mapping-history.json", history)
    return mapped


def approve(root, slug, position, video_id, source_type, note, rules_path, aliases_path=None, reviewer=None):
    path = folder(root, slug)
    data = read(path / "spotify.json")
    validation.source(data)
    if position < 1 or position > len(data["tracks"]):
        raise ValueError("position 超出範圍")
    doc = read(path / "youtube-candidates.json")
    validation.candidates(data, doc)
    entry = doc["tracks"][str(position)]
    if not any(c["video_id"] == video_id for c in pool(entry)):
        raise ValueError("只能核准已保存的候選影片")
    track = data["tracks"][position - 1]
    selection = {"youtube_video_id": video_id, "youtube_url": "https://www.youtube.com/watch?v=" + video_id,
                 "source_type": source_type, "status": "matched", "confidence": "high", "reason": note}
    current = read(path / "youtube-mapping.json")
    current["tracks"][position - 1].update(selection, approved=True)
    validation.mapping(data, current)
    approvals = read(path / "approvals.json", {})
    prior = approvals.get(str(position))
    approvals[str(position)] = {"track_hash": digest(track), "selection": selection, "at": now(), "previous": prior}
    if reviewer:
        # Who decided, when the decision came from someone else's exported review page.
        approvals[str(position)]["reviewer"] = reviewer
    validation.schema(approvals, validation.APPROVALS)
    write(path / "approvals.json", approvals)
    return run(root, slug, rules_path, offline=True, aliases_path=aliases_path)


def add_candidate(root, slug, position, video, rules_path, aliases_path=None):
    """Record a video a person supplied by URL as a candidate. It still has to be approved."""
    path = folder(root, slug)
    data = read(path / "spotify.json")
    validation.source(data)
    if position < 1 or position > len(data["tracks"]):
        raise ValueError("position 超出範圍")
    validation.schema(video, validation.CANDIDATE)
    doc = read(path / "youtube-candidates.json")
    if doc is None:
        raise ValueError("請先執行 map-youtube 或 review")
    validation.candidates(data, doc)
    entry = doc["tracks"][str(position)]
    if not any(c["video_id"] == video["video_id"] for c in pool(entry)):
        entry.setdefault("manual", []).append(dict(video, added_at=now()))
        write(path / "youtube-candidates.json", doc)
    return run(root, slug, rules_path, offline=True, aliases_path=aliases_path)

"""Phase 2: write tracks into the one private playlist this tool created.

Matched tracks always; with --provisional also tracks still under review, using their most
plausible candidate. That choice lives only here and in youtube-playlist.json.

Only the playlist ID recorded in youtube-playlist.json is ever read or changed; there is
deliberately no lookup by name and no listing of the account's playlists.
"""
from math import ceil
import time
from . import validation
from .api import APIError
from .matching import plausible
from .storage import read, write
from .workflow import folder, now

COST = {"create": 50, "insert": 50, "delete": 50, "list": 1}
DAILY = 10000
QUOTA = {"quotaExceeded", "rateLimitExceeded", "dailyLimitExceeded", "userRateLimitExceeded"}
# Errors that concern one video only (removed, private, blocked); the run moves on.
UNAVAILABLE = {(404, "videoNotFound"), (403, "forbidden")}
# YouTube sometimes answers these for a write that did, or would, succeed: check, then retry.
TRANSIENT = {409, 500, 502, 503, 504}
PAUSE = 1  # Seconds before each write.
RETRY_WAITS = (5, 15, 45)  # Seconds before each check-and-retry.

INTERRUPTED = ("上次建立播放清單時中斷，無法確定 YouTube 上是否已建立（本工具不會列出帳號中的播放清單）。"
               "請到 YouTube Studio 確認：若已建立同名的私人清單，請手動刪除它；之後刪除 youtube-playlist.json 再重新執行。")


class Stop(ValueError):
    pass


def load(root, slug):
    path = folder(root, slug)
    data = read(path / "spotify.json")
    if data is None:
        raise ValueError("找不到 spotify.json；請確認 slug。")
    mapped = read(path / "youtube-mapping.json")
    if mapped is None:
        raise ValueError("找不到 youtube-mapping.json；請先執行 map-youtube 或 review。")
    validation.mapping(data, mapped)
    record = read(path / "youtube-playlist.json")
    if record is not None:
        validation.playlist(data, record)
    return path, data, mapped, record


def new_record(title):
    return {"playlist_id": None, "title": title, "created_at": None, "items": {}, "failed": {}, "pending": None}


def choose(mapped, items, provisional):
    """{key: the video a track should have in the playlist}; no video is given to a second, provisional track."""
    picks, used, options = {}, set(), {}
    for row in mapped["tracks"]:
        key = str(row["position"])
        if row["status"] == "matched":
            picks[key] = {"video_id": row["youtube_video_id"], "title": None, "provisional": False}
            used.add(row["youtube_video_id"])
        elif row["status"] == "review" and (provisional or items.get(key, {}).get("provisional")):
            options[key] = plausible(row["assessments"])
    # Videos already in the playlist come first, so a mere change in ranking never swaps them.
    for written in (True, False):
        for key, candidates in options.items():
            current = items.get(key, {}).get("video_id")
            found = next((c for c in candidates if c["video_id"] not in used and (not written or c["video_id"] == current)), None)
            if key not in picks and found:
                picks[key] = {"video_id": found["video_id"], "title": found["title"], "provisional": True}
                used.add(found["video_id"])
    return picks


def plan(mapped, record, provisional=False):
    """What --write would do, from local files only. Every step has the row, written item, chosen video and reason.

    Without provisional no new review track is added, but the ones already written stay.
    """
    record = record or new_record("")
    picks = choose(mapped, record["items"], provisional)
    steps = {k: [] for k in ("add", "replace", "remove", "promote", "demote", "kept", "failed", "skipped")}
    for row in mapped["tracks"]:
        key = str(row["position"])
        item, pick, failed = record["items"].get(key), picks.get(key), record["failed"].get(key)
        before = bool(item and item.get("provisional"))
        if not pick:
            kind = "remove" if item else "skipped"
        elif not item:
            # Retry a failed video only when a different one is chosen now.
            kind = "failed" if failed and failed["video_id"] == pick["video_id"] else "add"
        elif item["video_id"] != pick["video_id"]:
            kind = "replace"
        elif before != pick["provisional"]:
            kind = "demote" if pick["provisional"] else "promote"
        elif before:
            kind = "kept"
        else:
            continue
        steps[kind].append({"row": row, "item": item, "pick": pick,
                            "why": None if pick else skip_reason(row, provisional or before)})
    return steps


def cost(steps, record):
    listing = 1 + max(1, ceil(len(record["items"]) / 50)) if record and record["playlist_id"] else 0
    return ((0 if record and record["playlist_id"] else COST["create"]) + listing
            + COST["insert"] * len(steps["add"]) + (COST["delete"] + COST["insert"]) * len(steps["replace"])
            + COST["delete"] * len(steps["remove"]))


def skip_reason(row, provisional=False):
    usable = plausible(row["assessments"])
    if row["reason"].startswith("搜尋尚未完成") and not usable:
        return "未搜尋"
    if usable:
        return "可用的候選影片都已用於其他曲目" if provisional else row["status"]
    return row["status"] + ("：候選全部被排除" if row["assessments"] else "：沒有候選")


def label(row, pick=None):
    text = f"#{row['position']} {row['track']} — {', '.join(row['artists'])}"
    return text + (f"〔暫定〕{pick['title']}（{pick['video_id']}）" if pick and pick["provisional"] else "")


def out_of_quota(error):
    return isinstance(error, APIError) and (error.status == 429 or error.reason in QUOTA)


def quota_message(provisional):
    return ("今日配額用完，明天下午 4 點（台灣時間）後重跑同一指令可接續（配額每天約下午 4 點重置；若現在還沒到，今天 4 點後即可）"
            + again(provisional))


def again(provisional):
    return "。重跑時請同樣加上 --provisional" if provisional else ""


def listing(api, playlist_id):
    items, token = [], None
    while True:
        params = {"part": "snippet", "playlistId": playlist_id, "maxResults": 50}
        if token:
            params["pageToken"] = token
        page = api("GET", "playlistItems", params)
        items += [{"id": i["id"], "video_id": i["snippet"]["resourceId"].get("videoId"), "index": i["snippet"].get("position")}
                  for i in page.get("items", [])]
        token = page.get("nextPageToken")
        if not token:
            return sorted(items, key=lambda i: (i["index"] is None, i["index"]))


def reconcile(api, record):
    """Check the recorded playlist against YouTube and settle a write whose checkpoint was lost.

    Returns (record, notes). Raises Stop for anything this tool must not touch on its own.
    """
    pending = record["pending"]
    if not record["playlist_id"]:
        raise Stop(INTERRUPTED)
    found = api("GET", "playlists", {"part": "status", "id": record["playlist_id"]}).get("items", [])
    if not found:
        raise Stop(f"記錄的播放清單 {record['playlist_id']} 已不存在或無法讀取；不會自動重建。請確認後再決定是否刪除 youtube-playlist.json。")
    if found[0].get("status", {}).get("privacyStatus") != "private":
        raise Stop(f"記錄的播放清單 {record['playlist_id']} 已不是私人清單；不會自動改回，請到 YouTube Studio 確認後再執行。")
    notes, items = [], dict(record["items"])
    by_id = {item["playlist_item_id"]: key for key, item in items.items()}
    live = listing(api, record["playlist_id"])
    unknown = []
    for entry in live:
        key = by_id.get(entry["id"])
        if key is not None and items[key]["video_id"] == entry["video_id"]:
            continue
        if (key is None and pending and pending["action"] == "insert" and str(pending["position"]) not in items
                and entry["video_id"] == pending["video_id"]):
            # The insert succeeded but the process stopped before recording it.
            items[str(pending["position"])] = {"position": pending["position"], "spotify_track_id": pending["spotify_track_id"],
                                               "video_id": entry["video_id"], "playlist_item_id": entry["id"], "written_at": now(),
                                               "provisional": pending.get("provisional", False)}
            by_id[entry["id"]] = str(pending["position"])
            notes.append(f"補記上次已寫入但未記錄的項目：#{pending['position']}")
            continue
        unknown.append(entry)
    if unknown:
        listed = "、".join(f"第 {e['index'] + 1 if e['index'] is not None else '?'} 項（影片 {e['video_id']}）" for e in unknown)
        raise Stop(f"播放清單中有 {len(unknown)} 個不是本工具記錄的項目：{listed}。不會刪除；請到 YouTube 移除或確認後再執行。")
    present = {e["id"] for e in live}
    for key in [k for k, item in items.items() if item["playlist_item_id"] not in present]:
        if not (pending and pending["action"] == "delete" and pending["playlist_item_id"] == items[key]["playlist_item_id"]):
            notes.append(f"#{key} 記錄的項目已不在 YouTube 清單中，"
                         + ("帶 --provisional 時會重新加入（暫定）" if items[key].get("provisional") else "將重新加入"))
        del items[key]
    order = [int(by_id[e["id"]]) for e in live if e["id"] in by_id and by_id[e["id"]] in items]
    if order != sorted(order):
        raise Stop("YouTube 上的播放清單順序已被調整，與歌單原始順序不同；請在 YouTube 恢復順序（或刪除被移動的項目）後再執行。")
    return dict(record, items=items, pending=None), notes


def preview(root, slug, title=None, api=None, provisional=False):
    """Read-only. Returns printable lines; never writes a file or calls a write API."""
    path, data, mapped, record = load(root, slug)
    lines = ["預覽：未寫入任何檔案、未對 YouTube 做任何寫入。確認後加上 --write 才會實際執行。"]
    if record and record["playlist_id"]:
        lines.append(f"播放清單：沿用已記錄的私人播放清單「{record['title']}」（{record['playlist_id']}）")
        if title and title != record["title"]:
            lines.append("注意：已有記錄的播放清單，--title 不會改名。")
    else:
        lines.append(f"播放清單：將建立私人播放清單「{title or default_title(data)}」")
    if record and not record["playlist_id"]:
        lines.append("注意：" + INTERRUPTED)
    if api is None:
        lines.append("YouTube 核對：尚未登入，只依本機檔案預覽，無法與 YouTube 核對；--write 前請先執行 youtube-login。")
    elif record:
        record, notes = reconcile(api, record)
        lines += ["YouTube 核對：與記錄一致。"] + notes
    steps = plan(mapped, record, provisional)

    def section(heading, chosen, text):
        lines.append(f"{heading} {len(chosen)} 首" + ("：" if chosen else ""))
        lines.extend("  " + text(s) for s in chosen)

    def named(s):
        return label(s["row"], s["pick"])

    section("將加入（已配對，依歌單原始順序）", [s for s in steps["add"] if not s["pick"]["provisional"]], named)
    if provisional:
        section("將加入（暫定，尚待審核）", [s for s in steps["add"] if s["pick"]["provisional"]], named)
    section("將更換", steps["replace"], lambda s: f"{named(s)}：{s['item']['video_id']} → {s['pick']['video_id']}")
    section("將移除", steps["remove"], lambda s: f"{label(s['row'])}（{s['why']}）")
    section("將由暫定轉為正式（影片相同，不花配額）", steps["promote"], named)
    if steps["demote"]:
        section("將由正式轉為暫定（已不再是 matched，影片保留，不花配額）", steps["demote"], named)
    if steps["kept"]:
        lines.append(f"有 {len(steps['kept'])} 首暫定曲目仍在清單中，維持不動" + ("。" if provisional else "（沒有加 --provisional 也不會移除）："))
        if not provisional:
            lines += ["  " + named(s) for s in steps["kept"]]
    if steps["failed"]:
        section("先前加入失敗、影片未改選，略過", steps["failed"], lambda s: f"{named(s)}：{record['failed'][str(s['row']['position'])]['reason']}")
    groups = {}
    for s in steps["skipped"]:
        groups.setdefault(s["why"], []).append(s["row"])
    lines.append(f"略過 {len(steps['skipped'])} 首" + ("（" + "、".join(f"{k} {len(v)}" for k, v in groups.items()) + "）：" if groups else ""))
    for reason, rows in groups.items():
        lines += [f"  [{reason}] " + label(r) for r in rows]
    units = cost(steps, record)
    lines.append(f"預估配額：{units} 單位（建立清單 50、每加入 50、每更換 100、每移除 50、核對每頁 1）；"
                 f"以每日 {DAILY:,} 單位估計需要 {max(1, ceil(units / DAILY))} 天（與以網址查影片共用每日配額）。")
    return lines


def default_title(data):
    return f"{data['playlist_name'][:140]}（YouTube 測試）"


def stopping(error):
    return isinstance(error, APIError) and not (error.status, error.reason) in UNAVAILABLE


def run(root, slug, api, title=None, provisional=False):
    """--write. Returns (lines, failures, error); every finished write is already checkpointed."""
    path, data, mapped, record = load(root, slug)
    target = path / "youtube-playlist.json"
    lines = []

    def save():
        validation.playlist(data, record)
        write(target, record)

    if title is not None and (not title.strip() or len(title) > 150):
        raise ValueError("--title 需為 1–150 個字元")
    if record is None:
        record = new_record(title or default_title(data))
        record["pending"] = {"action": "create", "at": now()}
        save()
        try:
            created = api("POST", "playlists", {"part": "snippet,status"},
                          {"snippet": {"title": record["title"]}, "status": {"privacyStatus": "private"}})
        except APIError as error:
            if not error.status:
                raise ValueError("建立播放清單時連線中斷。" + INTERRUPTED) from None
            # YouTube answered with an error, so nothing was created; start clean next time.
            target.unlink()
            raise ValueError("尚未建立播放清單。" + (quota_message(provisional) + "。" if out_of_quota(error) else str(error) + "之後重跑即可。")) from None
        record.update(playlist_id=created["id"], created_at=now(), pending=None)
        save()
        lines.append(f"已建立私人播放清單「{record['title']}」（{record['playlist_id']}）")
    else:
        if title and title != record["title"]:
            lines.append("注意：已有記錄的播放清單，--title 不會改名。")
        try:
            record, notes = reconcile(api, record)
        except APIError as error:
            if out_of_quota(error):
                raise ValueError(quota_message(provisional) + "。") from None
            raise
        save()
        lines += notes
    steps = plan(mapped, record, provisional)
    for kind, text in (("promote", "已由暫定轉為正式 "), ("demote", "已由正式轉為暫定 ")):
        for s in steps[kind]:
            record["items"][str(s["row"]["position"])]["provisional"] = s["pick"]["provisional"]
            lines.append(text + label(s["row"], s["pick"]))
    save()
    work = [(action, s) for action in ("remove", "replace", "add") for s in steps[action]]
    done, failures = 0, []

    def settled():
        """After an unclear answer: did the pending write happen? Raises Stop when YouTube's list cannot tell."""
        nonlocal record
        pending = record["pending"]
        key = str(pending["position"])
        try:
            found, _ = reconcile(api, record)
        except APIError as error:
            if out_of_quota(error):
                raise
            # The check failed, not the write; never read its status as the write's result.
            raise Stop(f"核對播放清單時失敗：{error}") from None
        if set(record["items"]) - set(found["items"]) - {key}:
            # Probably a stale list; retrying on it could add a duplicate.
            raise Stop("YouTube 回傳的清單缺少已寫入的曲目，無法確認這一筆是否成功")
        if (key in found["items"]) != (pending["action"] == "insert"):
            return False
        record = found
        save()
        return True

    def attempt(*request):
        """Send the pending write. Returns None when a check shows an earlier try had succeeded."""
        time.sleep(PAUSE)
        problem = None
        for wait in (None,) + tuple(RETRY_WAITS):
            try:
                if wait is not None:
                    time.sleep(wait)
                    if settled():
                        return None
                return api(*request)
            except Stop as error:
                problem = error
            except APIError as error:
                if error.status not in TRANSIENT:
                    raise
                problem = error
        raise problem

    def delete(row, item):
        key = str(row["position"])
        record["pending"] = {"action": "delete", "position": row["position"], "playlist_item_id": item["playlist_item_id"], "at": now()}
        save()
        try:
            attempt("DELETE", "playlistItems", {"id": item["playlist_item_id"]})
        except APIError as error:
            if error.status != 404:
                raise
        record["items"].pop(key, None)
        record["pending"] = None
        save()

    def insert(row, pick):
        key = str(row["position"])
        index = sum(1 for k in record["items"] if int(k) < row["position"])
        record["pending"] = {"action": "insert", "position": row["position"], "spotify_track_id": row["spotify_track_id"],
                             "video_id": pick["video_id"], "provisional": pick["provisional"], "at": now()}
        save()
        try:
            added = attempt("POST", "playlistItems", {"part": "snippet"}, {"snippet": {
                "playlistId": record["playlist_id"], "position": index,
                "resourceId": {"kind": "youtube#video", "videoId": pick["video_id"]}}})
        except APIError as error:
            if stopping(error):
                raise
            record["failed"][key] = {"position": row["position"], "spotify_track_id": row["spotify_track_id"],
                                     "video_id": pick["video_id"], "reason": f"HTTP {error.status} {error.reason}", "at": now()}
            record["pending"] = None
            save()
            failures.append((row, ("〔暫定〕" if pick["provisional"] else "") + record["failed"][key]["reason"]))
            return False
        if added:
            record["items"][key] = {"position": row["position"], "spotify_track_id": row["spotify_track_id"], "video_id": pick["video_id"],
                                    "playlist_item_id": added["id"], "written_at": now(), "provisional": pick["provisional"]}
        record["failed"].pop(key, None)
        record["pending"] = None
        save()
        return True

    try:
        for action, s in work:
            if action in ("remove", "replace"):
                delete(s["row"], s["item"])
            written = action == "remove" or insert(s["row"], s["pick"])
            done += 1
            if written:
                lines.append({"remove": "已移除 ", "replace": "已更換 ", "add": "已加入 "}[action] + label(s["row"], s["pick"]))
    except (APIError, Stop) as error:
        progress = f"已完成 {done} 筆、剩餘 {len(work) - done} 筆，進度已保存"
        if out_of_quota(error):
            return lines, failures, f"{quota_message(provisional)}。{progress}。"
        if isinstance(error, Stop) or error.status in TRANSIENT:
            cause = f"YouTube 暫時無法完成寫入，已等待並核對 {len(RETRY_WAITS)} 次仍未成功（{str(error).rstrip('。')}）"
        else:
            cause = str(error).rstrip("。")
        return lines, failures, f"{cause}。{progress}；之後重跑同一指令會從剩下的繼續{again(provisional)}。"
    return lines, failures, None

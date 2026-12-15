"""Phase 2: write matched tracks into the one private playlist this tool created.

Only the playlist ID recorded in youtube-playlist.json is ever read or changed; there is
deliberately no lookup by name and no listing of the account's playlists.
"""
from math import ceil
from . import validation
from .api import APIError
from .storage import read, write
from .workflow import folder, now

COST = {"create": 50, "insert": 50, "delete": 50, "list": 1}
DAILY = 10000
QUOTA = {"quotaExceeded", "rateLimitExceeded", "dailyLimitExceeded", "userRateLimitExceeded"}
# Errors that concern one video only (removed, private, blocked); the run moves on.
UNAVAILABLE = {(404, "videoNotFound"), (403, "forbidden")}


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


def plan(mapped, record):
    """What --write would do, from local files only. Keys are Spotify positions."""
    record = record or new_record("")
    wanted = {r["position"]: r for r in mapped["tracks"] if r["status"] == "matched"}
    steps = {"add": [], "replace": [], "remove": [], "failed": [], "skipped": []}
    for key, item in sorted(record["items"].items(), key=lambda kv: int(kv[0])):
        row = mapped["tracks"][int(key) - 1]
        if int(key) not in wanted:
            steps["remove"].append((row, item))
        elif wanted[int(key)]["youtube_video_id"] != item["video_id"]:
            steps["replace"].append((row, item))
    for row in mapped["tracks"]:
        key = str(row["position"])
        if row["position"] in wanted and key not in record["items"]:
            failed = record["failed"].get(key)
            # Retry a failed video only when the mapping now points at a different one.
            steps["failed" if failed and failed["video_id"] == row["youtube_video_id"] else "add"].append(row)
        elif row["status"] != "matched" and key not in record["items"]:
            steps["skipped"].append(row)
    return steps


def cost(steps, record):
    listing = 1 + max(1, ceil(len(record["items"]) / 50)) if record and record["playlist_id"] else 0
    return ((0 if record and record["playlist_id"] else COST["create"]) + listing
            + COST["insert"] * len(steps["add"]) + (COST["delete"] + COST["insert"]) * len(steps["replace"])
            + COST["delete"] * len(steps["remove"]))


def skip_reason(row):
    if row.get("reason", "").startswith("搜尋尚未完成"):
        return "未搜尋"
    return row["status"]


def label(row):
    return f"#{row['position']} {row['track']} — {', '.join(row['artists'])}"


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
                                               "video_id": entry["video_id"], "playlist_item_id": entry["id"], "written_at": now()}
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
            notes.append(f"#{key} 記錄的項目已不在 YouTube 清單中，將重新加入")
        del items[key]
    order = [int(by_id[e["id"]]) for e in live if e["id"] in by_id and by_id[e["id"]] in items]
    if order != sorted(order):
        raise Stop("YouTube 上的播放清單順序已被調整，與歌單原始順序不同；請在 YouTube 恢復順序（或刪除被移動的項目）後再執行。")
    return dict(record, items=items, pending=None), notes


def preview(root, slug, title=None, api=None):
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
    steps = plan(mapped, record)
    lines.append(f"將加入 {len(steps['add'])} 首（依歌單原始順序）：")
    lines += ["  " + label(r) for r in steps["add"]]
    lines.append(f"將更換 {len(steps['replace'])} 首：")
    lines += [f"  {label(row)}：{item['video_id']} → {row['youtube_video_id']}" for row, item in steps["replace"]]
    lines.append(f"將移除 {len(steps['remove'])} 首（不再是 matched）：")
    lines += [f"  {label(row)}（目前 {row['status']}）" for row, _ in steps["remove"]]
    if steps["failed"]:
        lines.append(f"先前加入失敗、影片未改選，略過 {len(steps['failed'])} 首：")
        lines += [f"  {label(r)}：{record['failed'][str(r['position'])]['reason']}" for r in steps["failed"]]
    groups = {}
    for row in steps["skipped"]:
        groups.setdefault(skip_reason(row), []).append(row)
    lines.append("略過 " + "、".join(f"{k} {len(v)}" for k, v in groups.items()) + " 首：" if groups else "略過 0 首")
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


def run(root, slug, api, title=None):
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
            quota = error.status == 429 or error.reason in QUOTA
            raise ValueError(("YouTube 配額已用完，" if quota else str(error) + "；") + "尚未建立播放清單，之後重跑即可。") from None
        record.update(playlist_id=created["id"], created_at=now(), pending=None)
        save()
        lines.append(f"已建立私人播放清單「{record['title']}」（{record['playlist_id']}）")
    else:
        if title and title != record["title"]:
            lines.append("注意：已有記錄的播放清單，--title 不會改名。")
        record, notes = reconcile(api, record)
        save()
        lines += notes
    steps = plan(mapped, record)
    work = [("remove", row, item) for row, item in steps["remove"]] + [("replace", row, item) for row, item in steps["replace"]]
    work += [("add", row, None) for row in steps["add"]]
    done, failures = 0, []

    def delete(row, item):
        record["pending"] = {"action": "delete", "position": row["position"], "playlist_item_id": item["playlist_item_id"], "at": now()}
        save()
        try:
            api("DELETE", "playlistItems", {"id": item["playlist_item_id"]})
        except APIError as error:
            if error.status != 404:
                raise
        del record["items"][str(row["position"])]
        record["pending"] = None
        save()

    def insert(row):
        key = str(row["position"])
        index = sum(1 for k in record["items"] if int(k) < row["position"])
        record["pending"] = {"action": "insert", "position": row["position"], "spotify_track_id": row["spotify_track_id"],
                             "video_id": row["youtube_video_id"], "at": now()}
        save()
        try:
            added = api("POST", "playlistItems", {"part": "snippet"}, {"snippet": {
                "playlistId": record["playlist_id"], "position": index,
                "resourceId": {"kind": "youtube#video", "videoId": row["youtube_video_id"]}}})
        except APIError as error:
            if stopping(error):
                raise
            record["failed"][key] = {"position": row["position"], "spotify_track_id": row["spotify_track_id"],
                                     "video_id": row["youtube_video_id"], "reason": f"HTTP {error.status} {error.reason}", "at": now()}
            record["pending"] = None
            save()
            failures.append((row, record["failed"][key]["reason"]))
            return
        record["items"][key] = {"position": row["position"], "spotify_track_id": row["spotify_track_id"],
                                "video_id": row["youtube_video_id"], "playlist_item_id": added["id"], "written_at": now()}
        record["failed"].pop(key, None)
        record["pending"] = None
        save()

    try:
        for action, row, item in work:
            if action in ("remove", "replace"):
                delete(row, item)
            if action in ("replace", "add"):
                insert(row)
            done += 1
            lines.append({"remove": "已移除 ", "replace": "已更換 ", "add": "已加入 "}[action] + label(row))
    except APIError as error:
        quota = error.status == 429 or error.reason in QUOTA
        cause = "YouTube 配額已用完（每日於太平洋時間午夜重置，約台灣時間下午 4 點）" if quota else str(error)
        return lines, failures, f"{cause}。已完成 {done} 筆、剩餘 {len(work) - done} 筆，進度已保存；之後重跑同一指令會從剩下的繼續。"
    return lines, failures, None

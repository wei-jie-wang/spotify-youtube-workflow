from jsonschema import Draft202012Validator
from .matching import TYPES
from .storage import digest

TEXT = {"type": "string", "minLength": 1, "pattern": r"\S"}
TRACK = {"type": "object", "required": ["position", "track_name", "artists", "album", "spotify_track_id", "spotify_url"],
         "properties": {"position": {"type": "integer", "minimum": 1}, "track_name": TEXT,
                        "artists": {"type": "array", "minItems": 1, "items": TEXT}, "album": TEXT,
                        "spotify_track_id": {"type": "string", "pattern": "^[A-Za-z0-9]{22}$"}, "spotify_url": TEXT}}
SOURCE = {"type": "object", "required": ["playlist_name", "spotify_playlist_id", "spotify_url", "track_count", "tracks"],
          "properties": {"playlist_name": TEXT, "spotify_playlist_id": {"type": "string", "pattern": "^[A-Za-z0-9]{22}$"},
                         "spotify_url": TEXT, "track_count": {"type": "integer", "minimum": 0},
                         "tracks": {"type": "array", "items": TRACK}}}
ROW = {"type": "object", "required": ["position", "spotify_track_id", "track", "artists", "status", "confidence", "source_type", "approved", "youtube_video_id", "youtube_url"],
       "properties": {"position": {"type": "integer", "minimum": 1}, "spotify_track_id": TEXT,
                      "track": TEXT, "artists": {"type": "array", "minItems": 1, "items": TEXT},
                      "status": {"enum": ["matched", "review", "not_found"]}, "confidence": {"enum": ["high", "medium", "low"]},
                      "source_type": {"enum": TYPES}, "approved": {"type": "boolean"},
                      "youtube_video_id": {"type": ["string", "null"]}, "youtube_url": {"type": ["string", "null"]}}}
CANDIDATE = {"type": "object", "required": ["video_id", "title", "channel_id", "channel_title"], "properties": {
    "video_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{11}$"}, "title": TEXT,
    "channel_id": {"type": "string", "pattern": "^UC[A-Za-z0-9_-]{22}$"}, "channel_title": TEXT}}

SELECTION = {"type": "object", "required": ["youtube_video_id", "youtube_url", "source_type", "status", "confidence", "reason"],
             "properties": {"youtube_video_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{11}$"}, "source_type": {"enum": TYPES}}}
# approvals.json: one human decision per position. "reviewer" is present only for decisions applied by import-review.
APPROVALS = {"type": "object", "additionalProperties": {
    "type": "object", "required": ["track_hash", "selection", "at"],
    "properties": {"track_hash": {"type": "string"}, "selection": SELECTION, "at": TEXT, "previous": {"type": ["object", "null"]},
                   "reviewer": {"type": "object", "required": ["name", "via", "export_id"], "additionalProperties": False,
                                "properties": {"name": TEXT, "via": {"enum": ["import-review"]}, "export_id": TEXT}}}}}
# The file an exported review page downloads.
DECISIONS = {"type": "object", "required": ["export_id", "source_hash", "reviewer", "exported_at", "decisions"], "properties": {
    "export_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{8,64}$"}, "source_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "reviewer": dict(TEXT, maxLength=100), "exported_at": TEXT,
    "decisions": {"type": "array", "items": {
        "type": "object", "required": ["position", "spotify_track_id", "video_id", "source_type", "note", "supplied"], "additionalProperties": False,
        "properties": {"position": {"type": "integer", "minimum": 1}, "spotify_track_id": {"type": "string", "pattern": "^[A-Za-z0-9]{22}$"},
                       "video_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{11}$"}, "source_type": {"enum": [t for t in TYPES if t != "unknown"]},
                       "note": dict(TEXT, maxLength=500), "supplied": {"type": "boolean"}}}}}}


def schema(value, specification):
    errors = sorted(Draft202012Validator(specification).iter_errors(value), key=lambda e: str(e.path))
    if errors:
        error = errors[0]
        raise ValueError(f"資料驗證 {list(error.path)}: {error.message}")


def source(data):
    schema(data, SOURCE)
    if data["track_count"] != len(data["tracks"]) or [t["position"] for t in data["tracks"]] != list(range(1, len(data["tracks"]) + 1)):
        raise ValueError("Spotify track_count 或 position 不連續")
    for t in data["tracks"]:
        if t["spotify_url"] != "https://open.spotify.com/track/" + t["spotify_track_id"]:
            raise ValueError("Spotify track URL / ID 不一致")


def mapping(data, mapped):
    source(data)
    if mapped["source_hash"] != digest(data) or len(mapped["tracks"]) != len(data["tracks"]):
        raise ValueError("Mapping 來源或曲目數不一致")
    seen = {}
    for track, row in zip(data["tracks"], mapped["tracks"]):
        schema(row, ROW)
        if (row["position"], row["spotify_track_id"], row["track"], row["artists"]) != (track["position"], track["spotify_track_id"], track["track_name"], track["artists"]):
            raise ValueError("Mapping 曲目順序或資訊被改變")
        if row["approved"] and row["status"] != "matched":
            raise ValueError("人工核准必須 matched")
        if row["status"] == "matched":
            import re
            video = row["youtube_video_id"]
            if not video or not re.fullmatch(r"[\w-]{11}", video) or row["youtube_url"] != "https://www.youtube.com/watch?v=" + video or row["confidence"] != "high" or row["source_type"] == "unknown":
                raise ValueError("matched 缺少有效 video ID、URL、source_type 或 high confidence")
            if video in seen and seen[video] != track["spotify_track_id"]:
                raise ValueError(f"不同歌曲重複使用影片：{video}")
            seen[video] = track["spotify_track_id"]
        elif row["youtube_video_id"] is not None or row["youtube_url"] is not None:
            raise ValueError("未 matched 的項目不得包含已選影片")


def candidates(data, document):
    if document["source_hash"] != digest(data):
        raise ValueError("Candidates 來源不一致")
    expected = {str(t["position"]) for t in data["tracks"]}
    if set(document["tracks"]) != expected:
        raise ValueError("Candidates 曲目集合不完整")
    for entry in document["tracks"].values():
        if entry["search_status"] not in ("pending", "completed", "failed"):
            raise ValueError("無效 search_status")
        schema(entry["candidates"], {"type": "array", "items": CANDIDATE})
        schema(entry.get("manual", []), {"type": "array", "items": CANDIDATE})

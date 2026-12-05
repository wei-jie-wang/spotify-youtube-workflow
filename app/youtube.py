import html
import re
from urllib.parse import parse_qs, urlparse
from .api import request
from .storage import require_env


def search(query):
    result = request("https://www.googleapis.com/youtube/v3/search", {
        "part": "snippet", "type": "video", "maxResults": 10, "q": query,
        "key": require_env("YOUTUBE_API_KEY")})
    return [{"video_id": item["id"]["videoId"], "title": html.unescape(item["snippet"]["title"]),
             "channel_id": item["snippet"]["channelId"], "channel_title": html.unescape(item["snippet"]["channelTitle"]),
             "description": html.unescape(item["snippet"].get("description", ""))} for item in result["items"]]


def video_id(value):
    """Video ID from a YouTube URL (watch, youtu.be, shorts, embed, live) or a bare ID."""
    value = value.strip()
    if re.fullmatch(r"[\w-]{11}", value):
        return value
    parsed = urlparse(value)
    host = re.sub(r"^(www|m|music)\.", "", parsed.hostname or "")
    found = None
    if parsed.scheme in ("http", "https") and host == "youtu.be":
        found = parsed.path.strip("/")
    elif parsed.scheme in ("http", "https") and host == "youtube.com":
        parts = parsed.path.strip("/").split("/")
        found = parse_qs(parsed.query).get("v", [None])[0] if parts == ["watch"] else parts[1] if len(parts) == 2 and parts[0] in ("shorts", "embed", "live") else None
    if not found or not re.fullmatch(r"[\w-]{11}", found):
        raise ValueError("請提供 YouTube 影片網址，例如 https://www.youtube.com/watch?v=...")
    return found


def video(identity):
    """One video's candidate record. Costs 1 quota unit (a search costs 100)."""
    result = request("https://www.googleapis.com/youtube/v3/videos", {
        "part": "snippet", "id": identity, "key": require_env("YOUTUBE_API_KEY")})
    if not result["items"]:
        raise ValueError("找不到這支影片，可能已下架或設為私人")
    snippet = result["items"][0]["snippet"]
    return {"video_id": identity, "title": html.unescape(snippet["title"]), "channel_id": snippet["channelId"],
            "channel_title": html.unescape(snippet["channelTitle"]), "description": html.unescape(snippet.get("description", ""))[:500]}

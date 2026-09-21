import html
from .api import request
from .storage import require_env


def search(query):
    result = request("https://www.googleapis.com/youtube/v3/search", {
        "part": "snippet", "type": "video", "maxResults": 10, "q": query,
        "key": require_env("YOUTUBE_API_KEY")})
    return [{"video_id": item["id"]["videoId"], "title": html.unescape(item["snippet"]["title"]),
             "channel_id": item["snippet"]["channelId"], "channel_title": html.unescape(item["snippet"]["channelTitle"]),
             "description": html.unescape(item["snippet"].get("description", ""))} for item in result["items"]]

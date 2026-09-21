import base64
import hashlib
import os
import re
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

from .api import APIError, request
from .storage import read, require_env, write

TOKEN_URL = "https://accounts.spotify.com/api/token"


def playlist_id(value):
    parsed = urlparse(value)
    match = re.fullmatch(r"/playlist/([A-Za-z0-9]{22})/?", parsed.path)
    if parsed.scheme != "https" or parsed.hostname != "open.spotify.com" or not match:
        raise ValueError("請提供 https://open.spotify.com/playlist/<22字元ID> URL")
    return match.group(1)


def save_token(path, token):
    token["expires_at"] = time.time() + token["expires_in"] - 60
    write(path, token, private=True)


def login(root):
    client = require_env("SPOTIFY_CLIENT_ID")
    redirect = os.environ.get("SPOTIFY_REDIRECT_URI") or "http://127.0.0.1:8888/callback"
    uri = urlparse(redirect)
    if uri.scheme != "http" or uri.hostname != "127.0.0.1" or not uri.port or uri.query or uri.fragment:
        raise ValueError("MVP callback 必須使用 http://127.0.0.1:<port>/callback")
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            query = parse_qs(urlparse(self.path).query)
            valid = urlparse(self.path).path == uri.path and secrets.compare_digest(query.get("state", [""])[0], state)
            self.send_response(200 if valid else 400)
            self.end_headers()
            self.wfile.write(b"Return to your terminal." if valid else b"Invalid callback.")
            if valid:
                result.update(query)

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", uri.port), Handler) as server:
        server.timeout = 1
        print("請在瀏覽器開啟以下 Spotify 授權網址：\n" + "https://accounts.spotify.com/authorize?" + urlencode({
            "client_id": client, "response_type": "code", "redirect_uri": redirect,
            "scope": "playlist-read-private playlist-read-collaborative", "state": state,
            "code_challenge_method": "S256", "code_challenge": challenge}))
        deadline = time.time() + 300
        while not result and time.time() < deadline:
            server.handle_request()
    if "code" not in result:
        raise ValueError("Spotify 授權取消或逾時；請重新 login。")
    token = request(TOKEN_URL, form={"grant_type": "authorization_code", "code": result["code"][0],
                    "redirect_uri": redirect, "client_id": client, "code_verifier": verifier})
    save_token(root / "tokens/spotify.json", token)


class Spotify:
    def __init__(self, root):
        self.path = root / "tokens/spotify.json"

    def token(self, force=False):
        token = read(self.path)
        if not token:
            raise ValueError("請先執行 python -m app login")
        if force or token["expires_at"] <= time.time():
            refreshed = request(TOKEN_URL, form={"grant_type": "refresh_token", "refresh_token": token["refresh_token"],
                                "client_id": require_env("SPOTIFY_CLIENT_ID")})
            refreshed.setdefault("refresh_token", token["refresh_token"])
            save_token(self.path, refreshed)
            token = refreshed
        return token["access_token"]

    def get(self, path, params=None):
        url = "https://api.spotify.com/v1/" + path
        try:
            return request(url, params, {"Authorization": "Bearer " + self.token()})
        except APIError as e:
            if e.status != 401:
                raise
            return request(url, params, {"Authorization": "Bearer " + self.token(True)})

    def playlist(self, identity):
        meta = self.get(f"playlists/{identity}")
        tracks, offset, expected = [], 0, None
        while True:
            page = self.get(f"playlists/{identity}/items", {"limit": 50, "offset": offset})
            if expected is None:
                expected = page["total"]
            if page["total"] != expected:
                raise ValueError("Spotify 歌單在匯入期間變動；請重試。")
            for item in page["items"]:
                track = item.get("item", item.get("track"))
                position = len(tracks) + 1
                if not track or track.get("type") != "track" or item.get("is_local") or track.get("is_local") or not track.get("id"):
                    raise ValueError(f"第 {position} 項是本機、不可用或非歌曲項目；未略過，匯入停止。")
                tracks.append({"position": position, "track_name": track["name"],
                               "artists": [a["name"] for a in track["artists"]], "album": track["album"]["name"],
                               "spotify_track_id": track["id"], "spotify_url": "https://open.spotify.com/track/" + track["id"]})
            offset += len(page["items"])
            if not page.get("next"):
                break
            if not page["items"]:
                raise ValueError("Spotify 分頁未前進。")
        after = self.get(f"playlists/{identity}")
        if after.get("snapshot_id") != meta.get("snapshot_id") or len(tracks) != expected:
            raise ValueError("Spotify 歌單變動或曲目數不一致；請重試。")
        return {"playlist_name": meta["name"], "spotify_playlist_id": identity,
                "spotify_url": "https://open.spotify.com/playlist/" + identity,
                "snapshot_id": meta.get("snapshot_id"), "track_count": len(tracks), "tracks": tracks}

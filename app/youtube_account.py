"""OAuth for writing to the user's own YouTube account (Phase 2). The read-only API key is not enough."""
import base64
import hashlib
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

from .api import APIError, request
from .storage import read, write

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://youtube.googleapis.com/youtube/v3/"
# The narrowest scope that allows playlists.insert and playlistItems.insert / delete.
SCOPE = "https://www.googleapis.com/auth/youtube"
RELOGIN = "請重新執行 python -m app youtube-login（OAuth 同意畫面在「測試中」時，授權約 7 天就會過期）。"


def client(root):
    """The Desktop-app OAuth client the user downloaded. Values are never printed."""
    doc = read(root / "tokens/youtube-client.json")
    if doc is None:
        raise ValueError("找不到 tokens/youtube-client.json；請從 Google Cloud 下載「電腦版應用程式」OAuth 用戶端設定檔放到 tokens/。")
    installed = doc.get("installed") if isinstance(doc, dict) else None
    if not isinstance(installed, dict):
        raise ValueError("tokens/youtube-client.json 不是「電腦版應用程式」類型的 OAuth 用戶端設定檔。")
    if not all(isinstance(installed.get(k), str) and installed[k] for k in ("client_id", "client_secret")):
        raise ValueError("tokens/youtube-client.json 缺少 client_id 或 client_secret。")
    return installed


def save_token(path, token, previous=None):
    kept = {"access_token": token["access_token"], "expires_at": time.time() + int(token.get("expires_in", 3600)) - 60,
            "refresh_token": token.get("refresh_token") or (previous or {}).get("refresh_token"),
            "scope": token.get("scope") or (previous or {}).get("scope", "")}
    if not kept["refresh_token"]:
        raise ValueError("Google 沒有回傳 refresh token；" + RELOGIN)
    write(path, kept, private=True)
    return kept


def login(root, open_browser=None, timeout=300):
    settings = client(root)
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            valid = parsed.path == "/" and secrets.compare_digest(query.get("state", [""])[0], state)
            self.send_response(200 if valid else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("已收到，請回到終端機。".encode() if valid else b"Invalid callback.")
            if valid:
                result.update(query)

        def log_message(self, *args):
            pass  # The default log line would print the authorization code.

    # Loopback only, on a port the OS picks; Desktop-app clients accept any loopback port.
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        redirect = f"http://127.0.0.1:{server.server_port}"
        url = AUTH_URL + "?" + urlencode({
            "client_id": settings["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
            "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            "access_type": "offline", "prompt": "consent"})
        if open_browser is None:
            import webbrowser
            open_browser = webbrowser.open
        print("請在瀏覽器登入要寫入播放清單的 YouTube 帳號並同意。若瀏覽器沒有自動開啟，請手動開啟以下網址：\n" + url, flush=True)
        open_browser(url)
        server.timeout = 1
        deadline = time.time() + timeout
        while not result and time.time() < deadline:
            server.handle_request()
    if "error" in result:
        raise ValueError("YouTube 授權被取消或拒絕；需要時請重新執行 youtube-login。")
    if "code" not in result:
        raise ValueError("YouTube 授權逾時；請重新執行 youtube-login。")
    try:
        token = request(TOKEN_URL, form={"grant_type": "authorization_code", "code": result["code"][0], "redirect_uri": redirect,
                                         "client_id": settings["client_id"], "client_secret": settings["client_secret"],
                                         "code_verifier": verifier}, retries=1)
    except APIError as error:
        raise ValueError(f"無法以授權碼換取 token（HTTP {error.status}{'，' + error.reason if error.reason else ''}）；請重新執行 youtube-login。") from None
    if SCOPE not in str(token.get("scope", SCOPE)).split():
        raise ValueError("授權時未勾選「管理你的 YouTube 帳戶」權限，無法寫入播放清單；請重新執行 youtube-login 並勾選。")
    save_token(root / "tokens/youtube.json", token)


class Account:
    def __init__(self, root):
        self.root = root
        self.path = root / "tokens/youtube.json"

    def logged_in(self):
        return self.path.exists()

    def token(self, force=False):
        token = read(self.path)
        if not token:
            raise ValueError("尚未登入 YouTube；請先執行 python -m app youtube-login。")
        if force or token["expires_at"] <= time.time():
            settings = client(self.root)
            try:
                refreshed = request(TOKEN_URL, form={"grant_type": "refresh_token", "refresh_token": token["refresh_token"],
                                                     "client_id": settings["client_id"], "client_secret": settings["client_secret"]})
            except APIError as error:
                if error.status in (400, 401):
                    raise ValueError(f"YouTube 授權已過期或被撤銷（{error.reason or 'HTTP ' + str(error.status)}）；" + RELOGIN) from None
                raise
            token = save_token(self.path, refreshed, token)
        return token["access_token"]

    def call(self, method, path, params=None, body=None):
        for attempt in range(2):
            try:
                return request(API + path, params, {"Authorization": "Bearer " + self.token(force=attempt == 1)},
                               method=method, body=body, retries=3 if method == "GET" else 1)
            except APIError as error:
                # A 401 means the request was not carried out, so retrying a write once is safe.
                if error.status != 401 or attempt:
                    raise

"""Local review server: serves one playlist's dashboard and records human decisions."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets

from . import youtube
from .api import APIError
from .matching import TYPES
from .workflow import add_candidate, approve, folder, lock, run


def create(root, slug, rules_path, aliases_path=None, port=8765):
    """Build the server (not yet serving). Loopback only; writes need the per-run token."""
    path = folder(root, slug)
    with lock(root):
        run(root, slug, rules_path, offline=True, aliases_path=aliases_path)
    token = secrets.token_urlsafe(24)

    def decide(route, body):
        position = body.get("position")
        if type(position) is not int:
            raise ValueError("position 必須為整數")
        with lock(root):
            if route == "/api/approve":
                note, kind = body.get("note"), body.get("source_type")
                if not isinstance(note, str) or not note.strip():
                    raise ValueError("核准需提供審核說明")
                if kind not in TYPES or kind == "unknown":
                    raise ValueError("請選擇影片類型")
                approve(root, slug, position, str(body.get("video_id")), kind, note.strip(), rules_path, aliases_path)
            elif route == "/api/candidate":
                found = youtube.video(youtube.video_id(str(body.get("url", ""))))
                add_candidate(root, slug, position, found, rules_path, aliases_path)
            else:
                raise ValueError("未知的操作")

    class Handler(BaseHTTPRequestHandler):
        def local(self):
            # Refuse other Host names so a foreign page cannot reach this server by DNS rebinding.
            return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

        def reply(self, status, body, kind):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.local() or self.path.split("?")[0] != "/":
                return self.reply(404, "Not found", "text/plain")
            page = (path / "dashboard.html").read_text(encoding="utf-8")
            self.reply(200, page.replace("</head>", f"<script>window.REVIEW_TOKEN={json.dumps(token)}</script></head>", 1), "text/html")

        def do_POST(self):
            if not self.local() or not secrets.compare_digest(self.headers.get("X-Review-Token", ""), token):
                return self.reply(403, json.dumps({"error": "審核頁已過期，請重新整理"}), "application/json")
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 10000:
                    raise ValueError("請求內容無效")
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError("請求內容無效")
                decide(self.path, body)
            except (ValueError, APIError, OSError, KeyError, TypeError) as error:
                return self.reply(400, json.dumps({"error": str(error)}, ensure_ascii=False), "application/json")
            self.reply(200, json.dumps({"ok": True}), "application/json")

        def log_message(self, *args):
            pass

    return HTTPServer(("127.0.0.1", port), Handler), token

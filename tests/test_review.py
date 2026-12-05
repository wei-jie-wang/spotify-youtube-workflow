import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from app import validation, youtube
from app.server import create
from app.storage import read
from app.workflow import add_candidate, approve, folder, import_source, run

RULES = Path(__file__).resolve().parents[1] / "rules/youtube-matching.yaml"
CHANNEL = "UC" + "a" * 22


def track(position=1, name="Song A", identity="a" * 22):
    return dict(position=position, track_name=name, artists=["Artist A"], album="Album", spotify_track_id=identity,
                spotify_url="https://open.spotify.com/track/" + identity)


def source(tracks):
    return dict(playlist_name="少年遊", spotify_playlist_id="p" * 22, spotify_url="https://open.spotify.com/playlist/" + "p" * 22,
                track_count=len(tracks), tracks=tracks)


def candidate(title="Artist A - Song A", video="a" * 11):
    return dict(video_id=video, title=title, channel_id=CHANNEL, channel_title="Artist A")


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.slug = import_source(self.root, source([track(), track(2, "Song B", "b" * 22)]))
        run(self.root, self.slug, RULES, search_fn=lambda q: [candidate()])
        self.path = folder(self.root, self.slug)

    def test_video_id_from_urls(self):
        for url in ("https://www.youtube.com/watch?v=abcdefghijk&t=3", "https://youtu.be/abcdefghijk?si=x", "https://music.youtube.com/watch?v=abcdefghijk",
                    "https://m.youtube.com/shorts/abcdefghijk", "https://www.youtube.com/embed/abcdefghijk", "abcdefghijk"):
            self.assertEqual(youtube.video_id(url), "abcdefghijk")
        for url in ("https://evil.example/watch?v=abcdefghijk", "https://www.youtube.com/channel/UCabc", "javascript:alert(1)", ""):
            with self.assertRaises(ValueError):
                youtube.video_id(url)

    def test_supplied_video_is_kept_apart_approved_and_survives_refresh(self):
        supplied = candidate("Fan upload of Song A", "m" * 11)
        mapped = add_candidate(self.root, self.slug, 1, supplied, RULES)
        self.assertEqual(mapped["tracks"][0]["status"], "review")
        entry = read(self.path / "youtube-candidates.json")["tracks"]["1"]
        self.assertEqual([c["video_id"] for c in entry["candidates"]], ["a" * 11])
        self.assertEqual([c["video_id"] for c in entry["manual"]], ["m" * 11])
        add_candidate(self.root, self.slug, 1, supplied, RULES)
        self.assertEqual(len(read(self.path / "youtube-candidates.json")["tracks"]["1"]["manual"]), 1)
        approve(self.root, self.slug, 1, "m" * 11, "artist_official_other", "checked", RULES)
        # A person may later change their mind; the earlier decision is kept.
        approve(self.root, self.slug, 1, "a" * 11, "official_audio", "better version", RULES)
        self.assertEqual(read(self.path / "approvals.json")["1"]["previous"]["selection"]["youtube_video_id"], "m" * 11)
        mapped = run(self.root, self.slug, RULES, refresh=True, search_fn=lambda q: [])
        self.assertEqual(mapped["tracks"][0]["youtube_video_id"], "a" * 11)
        doc = read(self.path / "youtube-candidates.json")
        self.assertEqual([c["video_id"] for c in doc["tracks"]["1"]["manual"]], ["m" * 11])
        validation.candidates(read(self.path / "spotify.json"), doc)
        with self.assertRaises(ValueError):
            add_candidate(self.root, self.slug, 1, dict(supplied, video_id="bad"), RULES)

    def test_server_requires_token_and_records_decisions(self):
        server, token = create(self.root, self.slug, RULES, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join()))
        base = f"http://127.0.0.1:{server.server_port}"

        def post(route, body, headers):
            request = Request(base + route, data=json.dumps(body).encode(), headers=dict({"Content-Type": "application/json"}, **headers))
            try:
                with urlopen(request, timeout=10) as response:
                    return response.status, json.load(response)
            except HTTPError as error:
                return error.code, json.load(error)

        with urlopen(base + "/", timeout=10) as response:
            page = response.read().decode("utf-8")
        self.assertIn("window.REVIEW_TOKEN=" + json.dumps(token), page)
        self.assertNotIn("REVIEW_TOKEN=", (self.path / "dashboard.html").read_text(encoding="utf-8"))
        decision = {"position": 1, "video_id": "a" * 11, "source_type": "official_audio", "note": "checked"}
        self.assertEqual(post("/api/approve", decision, {})[0], 403)
        self.assertEqual(post("/api/approve", decision, {"X-Review-Token": token, "Host": "evil.example"})[0], 403)
        self.assertFalse((self.path / "approvals.json").exists())
        auth = {"X-Review-Token": token}
        self.assertEqual(post("/api/approve", dict(decision, note=" "), auth)[0], 400)
        self.assertEqual(post("/api/approve", dict(decision, source_type="unknown"), auth)[0], 400)
        self.assertEqual(post("/api/approve", dict(decision, video_id="z" * 11), auth)[0], 400)
        self.assertEqual(post("/api/approve", decision, auth), (200, {"ok": True}))
        self.assertTrue(read(self.path / "youtube-mapping.json")["tracks"][0]["approved"])
        # The same video cannot be approved for a different song.
        status, body = post("/api/approve", dict(decision, position=2), auth)
        self.assertEqual(status, 400)
        self.assertIn("error", body)
        with patch("app.youtube.video", return_value=candidate("Song B elsewhere", "n" * 11)) as lookup:
            self.assertEqual(post("/api/candidate", {"position": 2, "url": "https://youtu.be/" + "n" * 11}, auth)[0], 200)
            lookup.assert_called_once_with("n" * 11)
            self.assertEqual(post("/api/candidate", {"position": 2, "url": "https://example.com/x"}, auth)[0], 400)
        self.assertEqual(read(self.path / "youtube-candidates.json")["tracks"]["2"]["manual"][0]["video_id"], "n" * 11)
        self.assertIn("n" * 11, (self.path / "dashboard.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

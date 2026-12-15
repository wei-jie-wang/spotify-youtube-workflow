from contextlib import redirect_stdout
import io
import json
import os
import threading
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen
from app import publish, validation
from app.api import APIError, request
from app.storage import read, write
from app.workflow import approve, folder, import_source, run
from app.youtube_account import Account, login

RULES = Path(__file__).resolve().parents[1] / "rules/youtube-matching.yaml"
CHANNEL = "UC" + "a" * 22
SECRET = "SECRET-client-value"
TOKEN = "ya29.ACCESS-token-value"


def track(position):
    identity = chr(ord("a") + position - 1) * 22
    return dict(position=position, track_name=f"Song {position}", artists=["Artist A"], album="Album",
                spotify_track_id=identity, spotify_url="https://open.spotify.com/track/" + identity)


def video(position, variant="v"):
    return (variant + str(position)).ljust(11, "x")


class FakeYouTube:
    """Only what publish uses: one playlist resource and its items, with YouTube's 0-based positions."""

    def __init__(self, quota=None, missing=()):
        self.playlists, self.calls, self.quota, self.missing, self.counter = {}, [], quota, set(missing), 0

    def __call__(self, method, path, params=None, body=None):
        self.calls.append((method, path))
        if method != "GET":
            if self.quota is not None:
                if self.quota <= 0:
                    raise APIError(403, "API HTTP 403（quotaExceeded）", "quotaExceeded")
                self.quota -= 1
        self.counter += 1
        if (method, path) == ("POST", "playlists"):
            identity = "PLtest" + str(self.counter)
            self.playlists[identity] = {"privacy": body["status"]["privacyStatus"], "title": body["snippet"]["title"], "items": []}
            return {"id": identity}
        if (method, path) == ("GET", "playlists"):
            found = self.playlists.get(params["id"])
            return {"items": [{"id": params["id"], "status": {"privacyStatus": found["privacy"]}}] if found else []}
        if (method, path) == ("GET", "playlistItems"):
            items = self.playlists[params["playlistId"]]["items"]
            return {"items": [{"id": i["id"], "snippet": {"position": n, "resourceId": {"kind": "youtube#video", "videoId": i["video"]}}}
                              for n, i in enumerate(items)]}
        if (method, path) == ("POST", "playlistItems"):
            snippet = body["snippet"]
            if snippet["resourceId"]["videoId"] in self.missing:
                raise APIError(404, "API HTTP 404（videoNotFound）", "videoNotFound")
            item = {"id": "item" + str(self.counter), "video": snippet["resourceId"]["videoId"]}
            self.playlists[snippet["playlistId"]]["items"].insert(snippet["position"], item)
            return {"id": item["id"]}
        if (method, path) == ("DELETE", "playlistItems"):
            for playlist in self.playlists.values():
                playlist["items"] = [i for i in playlist["items"] if i["id"] != params["id"]]
            return {}
        raise AssertionError((method, path))

    def videos(self):
        return [i["video"] for p in self.playlists.values() for i in p["items"]]

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.slug = import_source(self.root, dict(playlist_name="測試歌單", spotify_playlist_id="p" * 22,
                                                  spotify_url="https://open.spotify.com/playlist/" + "p" * 22,
                                                  track_count=5, tracks=[track(n) for n in range(1, 6)]))
        self.path = folder(self.root, self.slug)
        run(self.root, self.slug, RULES, search_fn=lambda q: [])
        # Tracks 1, 3, 5 matched; 2 and 4 left for review.
        for n in (1, 3, 5):
            self.set_matched(n, video(n))

    def set_matched(self, position, identity):
        doc = read(self.path / "youtube-candidates.json")
        entry = doc["tracks"][str(position)]
        if not any(c["video_id"] == identity for c in entry["candidates"] + entry.get("manual", [])):
            entry.setdefault("manual", []).append(dict(video_id=identity, title="x", channel_id=CHANNEL, channel_title="Artist A"))
            write(self.path / "youtube-candidates.json", doc)
        approve(self.root, self.slug, position, identity, "official_audio", "checked", RULES)

    def unmatch(self, position):
        approvals = read(self.path / "approvals.json")
        del approvals[str(position)]
        write(self.path / "approvals.json", approvals)
        run(self.root, self.slug, RULES, offline=True)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.path.iterdir()}

    def test_preview_writes_nothing_and_lists_skips(self):
        before = self.snapshot()
        lines = "\n".join(publish.preview(self.root, self.slug))
        self.assertEqual(before, self.snapshot())
        self.assertIn("將建立私人播放清單「測試歌單（YouTube 測試）」", lines)
        self.assertIn("將加入 3 首", lines)
        self.assertIn("#2 Song 2", lines)
        self.assertIn("無法與 YouTube 核對", lines)
        self.assertIn("預估配額：200 單位", lines)
        fake = FakeYouTube()
        publish.preview(self.root, self.slug, api=fake)
        self.assertEqual(fake.writes(), [])

    def test_first_write_creates_private_playlist_in_order(self):
        guarded = {name: (self.path / name).read_bytes() for name in ("spotify.json", "youtube-candidates.json", "youtube-mapping.json", "approvals.json")}
        fake = FakeYouTube()
        lines, failures, problem = publish.run(self.root, self.slug, fake)
        self.assertIsNone(problem)
        self.assertEqual(failures, [])
        (playlist,) = fake.playlists.values()
        self.assertEqual(playlist["privacy"], "private")
        self.assertEqual(playlist["title"], "測試歌單（YouTube 測試）")
        self.assertEqual(fake.videos(), [video(1), video(3), video(5)])
        record = read(self.path / "youtube-playlist.json")
        validation.playlist(read(self.path / "spotify.json"), record)
        self.assertEqual(sorted(record["items"]), ["1", "3", "5"])
        self.assertIsNone(record["pending"])
        self.assertEqual(guarded, {name: (self.path / name).read_bytes() for name in guarded})
        # A second run changes nothing and only reads.
        fake.calls.clear()
        publish.run(self.root, self.slug, fake)
        self.assertEqual(fake.writes(), [])

    def test_quota_stop_resumes_without_duplicates(self):
        fake = FakeYouTube(quota=2)
        lines, failures, problem = publish.run(self.root, self.slug, fake)
        self.assertIn("配額", problem)
        self.assertIn("已完成 1 筆、剩餘 2 筆", problem)
        self.assertEqual(len(read(self.path / "youtube-playlist.json")["items"]), 1)
        fake.quota = None
        self.assertIsNone(publish.run(self.root, self.slug, fake)[2])
        self.assertEqual(fake.videos(), [video(1), video(3), video(5)])

    def test_lost_checkpoint_is_adopted_not_duplicated(self):
        fake = FakeYouTube()
        real_write = publish.write

        def crash_after_insert(path, value, private=False):
            # Simulate the process dying right after YouTube accepted track 3.
            if value.get("items", {}).get("3"):
                raise KeyboardInterrupt
            real_write(path, value, private)

        with patch("app.publish.write", side_effect=crash_after_insert):
            with self.assertRaises(KeyboardInterrupt):
                publish.run(self.root, self.slug, fake)
        self.assertEqual(read(self.path / "youtube-playlist.json")["pending"]["video_id"], video(3))
        lines, _, problem = publish.run(self.root, self.slug, fake)
        self.assertIsNone(problem)
        self.assertTrue(any("補記" in line for line in lines))
        self.assertEqual(fake.videos(), [video(1), video(3), video(5)])

    def test_new_match_is_inserted_at_its_original_position(self):
        fake = FakeYouTube()
        publish.run(self.root, self.slug, fake)
        self.set_matched(4, video(4))
        self.set_matched(2, video(2))
        self.assertIn("將加入 2 首", "\n".join(publish.preview(self.root, self.slug, api=fake)))
        publish.run(self.root, self.slug, fake)
        self.assertEqual(fake.videos(), [video(n) for n in range(1, 6)])

    def test_changed_video_is_replaced_in_place_and_unmatched_removed(self):
        fake = FakeYouTube()
        publish.run(self.root, self.slug, fake)
        self.set_matched(3, video(3, "w"))
        self.unmatch(5)
        preview = "\n".join(publish.preview(self.root, self.slug, api=fake))
        self.assertIn("將更換 1 首", preview)
        self.assertIn("將移除 1 首", preview)
        publish.run(self.root, self.slug, fake)
        self.assertEqual(fake.videos(), [video(1), video(3, "w")])
        self.assertEqual(sorted(read(self.path / "youtube-playlist.json")["items"]), ["1", "3"])

    def test_unavailable_video_fails_alone(self):
        fake = FakeYouTube(missing={video(3)})
        lines, failures, problem = publish.run(self.root, self.slug, fake)
        self.assertIsNone(problem)
        self.assertEqual([row["position"] for row, _ in failures], [3])
        self.assertEqual(fake.videos(), [video(1), video(5)])
        self.assertIn("先前加入失敗", "\n".join(publish.preview(self.root, self.slug)))
        fake.calls.clear()
        publish.run(self.root, self.slug, fake)
        self.assertEqual(fake.writes(), [])

    def test_unrecorded_item_stops_without_deleting(self):
        fake = FakeYouTube()
        publish.run(self.root, self.slug, fake)
        (playlist,) = fake.playlists.values()
        playlist["items"].append({"id": "someone-else", "video": "zzzzzzzzzzz"})
        self.set_matched(2, video(2))
        fake.calls.clear()
        with self.assertRaises(publish.Stop) as caught:
            publish.run(self.root, self.slug, fake)
        self.assertIn("不是本工具記錄", str(caught.exception))
        self.assertEqual(fake.writes(), [])
        self.assertEqual(len(playlist["items"]), 4)

    def test_missing_or_public_playlist_stops(self):
        fake = FakeYouTube()
        publish.run(self.root, self.slug, fake)
        identity = next(iter(fake.playlists))
        fake.playlists[identity]["privacy"] = "public"
        with self.assertRaises(publish.Stop):
            publish.run(self.root, self.slug, fake)
        del fake.playlists[identity]
        fake.calls.clear()
        with self.assertRaises(publish.Stop) as caught:
            publish.run(self.root, self.slug, fake)
        self.assertIn("不會自動重建", str(caught.exception))
        self.assertEqual(fake.writes(), [])

    def test_validation_rejects_tampered_record(self):
        publish.run(self.root, self.slug, FakeYouTube())
        record = read(self.path / "youtube-playlist.json")
        record["items"]["1"]["spotify_track_id"] = "z" * 22
        with self.assertRaises(ValueError):
            validation.playlist(read(self.path / "spotify.json"), record)


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        write(self.root / "tokens/youtube-client.json", {"installed": {"client_id": "id.apps.googleusercontent.com", "client_secret": SECRET}}, private=True)
        write(self.root / "tokens/youtube.json", {"access_token": TOKEN, "refresh_token": "1//REFRESH-value",
                                                   "expires_at": time.time() - 1, "scope": ""}, private=True)

    def test_expired_token_is_refreshed_and_kept_private(self):
        with patch("app.youtube_account.request", return_value={"access_token": "new-token", "expires_in": 3599}) as send:
            self.assertEqual(Account(self.root).token(), "new-token")
        form = send.call_args.kwargs["form"]
        self.assertEqual((form["grant_type"], form["refresh_token"]), ("refresh_token", "1//REFRESH-value"))
        saved = read(self.root / "tokens/youtube.json")
        self.assertEqual(saved["refresh_token"], "1//REFRESH-value")
        if os.name != "nt":
            self.assertEqual((self.root / "tokens/youtube.json").stat().st_mode & 0o777, 0o600)

    def test_revoked_refresh_asks_to_log_in_without_secrets(self):
        body = io.BytesIO(json.dumps({"error": "invalid_grant", "error_description": "Token has been expired or revoked."}).encode())
        error = HTTPError("https://oauth2.googleapis.com/token", 400, "Bad Request", {}, body)
        with patch("app.api.urlopen", side_effect=error):
            with self.assertRaises(ValueError) as caught:
                Account(self.root).token()
        message = str(caught.exception)
        self.assertIn("youtube-login", message)
        self.assertIn("invalid_grant", message)
        for secret in (SECRET, TOKEN, "REFRESH-value"):
            self.assertNotIn(secret, message)

    def test_api_error_hides_token_and_reports_reason(self):
        write(self.root / "tokens/youtube.json", dict(read(self.root / "tokens/youtube.json"), expires_at=time.time() + 3600), private=True)
        body = io.BytesIO(json.dumps({"error": {"code": 403, "errors": [{"reason": "quotaExceeded"}]}}).encode())
        error = HTTPError("https://youtube.googleapis.com/youtube/v3/playlistItems?x=" + TOKEN, 403, "Forbidden", {}, body)
        with patch("app.api.urlopen", side_effect=error) as send:
            with self.assertRaises(APIError) as caught:
                Account(self.root).call("POST", "playlistItems", {"part": "snippet"}, {"snippet": {}})
        self.assertEqual(caught.exception.reason, "quotaExceeded")
        self.assertEqual(send.call_count, 1)
        for secret in (SECRET, TOKEN):
            self.assertNotIn(secret, str(caught.exception))

    def test_loopback_login_checks_state_and_prints_no_secret(self):
        (self.root / "tokens/youtube.json").unlink()
        seen = []

        def browser(url):
            query = parse_qs(urlparse(url).query)
            seen.append(query)

            def visit():
                redirect = query["redirect_uri"][0]
                for state in ("forged", query["state"][0]):
                    try:
                        urlopen(redirect + "/?" + urlencode({"code": "AUTH-CODE-value", "state": state}), timeout=10).read()
                    except HTTPError:
                        pass
            threading.Thread(target=visit, daemon=True).start()
            return True

        output = io.StringIO()
        with patch("app.youtube_account.request", return_value={"access_token": TOKEN, "refresh_token": "1//REFRESH-value", "expires_in": 3599,
                                                               "scope": "https://www.googleapis.com/auth/youtube"}) as send:
            with redirect_stdout(output):
                login(self.root, open_browser=browser, timeout=20)
        query = seen[0]
        self.assertTrue(query["redirect_uri"][0].startswith("http://127.0.0.1:"))
        self.assertEqual((query["code_challenge_method"][0], query["access_type"][0], query["scope"][0]),
                         ("S256", "offline", "https://www.googleapis.com/auth/youtube"))
        form = send.call_args.kwargs["form"]
        self.assertEqual(form["code"], "AUTH-CODE-value")
        self.assertEqual(form["redirect_uri"], query["redirect_uri"][0])
        self.assertTrue(form["code_verifier"])
        self.assertEqual(read(self.root / "tokens/youtube.json")["access_token"], TOKEN)
        for secret in (SECRET, TOKEN, "REFRESH-value", "AUTH-CODE-value"):
            self.assertNotIn(secret, output.getvalue())

    def test_empty_delete_response(self):
        with patch("app.api.urlopen", return_value=io.BytesIO(b"")):
            self.assertEqual(request("https://example.test", method="DELETE"), {})


if __name__ == "__main__":
    unittest.main()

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
        # One entry per playlistItems write: None works, "lost" is carried out but answers 409, "refused" only answers 409.
        self.trouble = []

    def __call__(self, method, path, params=None, body=None):
        trouble = self.trouble.pop(0) if self.trouble and method != "GET" and path == "playlistItems" else None
        if trouble != "refused":
            result = self.answer(method, path, params, body)
        else:
            self.calls.append((method, path))
        if trouble:
            raise APIError(409, "API HTTP 409（SERVICE_UNAVAILABLE）", "SERVICE_UNAVAILABLE")
        return result

    def answer(self, method, path, params=None, body=None):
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
        for name, value in (("PAUSE", 0), ("RETRY_WAITS", (0, 0, 0))):
            patcher = patch("app.publish." + name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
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

    def set_candidates(self, position, *found):
        """found: (video ID, title); a title with the artist and song has the fewest doubts, "karaoke" is rejected."""
        doc = read(self.path / "youtube-candidates.json")
        doc["tracks"][str(position)]["candidates"] = [dict(video_id=i, title=t, channel_id=CHANNEL, channel_title="Someone") for i, t in found]
        write(self.path / "youtube-candidates.json", doc)
        run(self.root, self.slug, RULES, offline=True)

    def publish(self, fake, provisional=False):
        return publish.run(self.root, self.slug, fake, provisional=provisional)

    def preview(self, fake=None, provisional=False):
        return "\n".join(publish.preview(self.root, self.slug, api=fake, provisional=provisional))

    def items(self):
        return read(self.path / "youtube-playlist.json")["items"]

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.path.iterdir()}

    def test_preview_writes_nothing_and_lists_skips(self):
        before = self.snapshot()
        lines = "\n".join(publish.preview(self.root, self.slug))
        self.assertEqual(before, self.snapshot())
        self.assertIn("將建立私人播放清單「測試歌單（YouTube 測試）」", lines)
        self.assertIn("將加入（已配對，依歌單原始順序） 3 首", lines)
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
        self.assertIn("將加入（已配對，依歌單原始順序） 2 首", "\n".join(publish.preview(self.root, self.slug, api=fake)))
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

    def test_provisional_adds_best_review_candidate_in_order(self):
        self.set_candidates(2, (video(2, "a"), "Artist A Song 2 karaoke"), (video(2, "b"), "Unclear"), (video(2, "c"), "Artist A Song 2"))
        self.set_candidates(4, (video(4), "Artist A Song 4 karaoke"))
        guarded = self.snapshot()
        text = self.preview(provisional=True)
        self.assertIn("將加入（已配對，依歌單原始順序） 3 首", text)
        self.assertIn("將加入（暫定，尚待審核） 1 首", text)
        self.assertIn(f"〔暫定〕Artist A Song 2（{video(2, 'c')}）", text)
        self.assertIn("[not_found：候選全部被排除] #4", text)
        self.assertNotIn("〔暫定〕", self.preview())
        fake = FakeYouTube()
        lines, failures, problem = self.publish(fake, True)
        self.assertIsNone(problem)
        self.assertEqual(fake.videos(), [video(1), video(2, "c"), video(3), video(5)])
        self.assertEqual({k: v["provisional"] for k, v in self.items().items()}, {"1": False, "2": True, "3": False, "5": False})
        self.assertTrue(any("〔暫定〕" in line for line in lines))
        after = self.snapshot()
        after.pop("youtube-playlist.json")
        self.assertEqual(guarded, after)

    def test_no_candidates_is_skipped_with_reason(self):
        self.assertIn("[not_found：沒有候選] #2", self.preview(provisional=True))

    def test_provisional_never_reuses_a_video(self):
        self.set_candidates(2, (video(5), "Artist A Song 2"), (video(2), "Unclear"))  # First choice belongs to matched track 5.
        self.set_candidates(4, (video(2), "Artist A Song 4"))  # Its only candidate is taken by track 2.
        self.assertIn("[可用的候選影片都已用於其他曲目] #4", self.preview(provisional=True))
        fake = FakeYouTube()
        self.publish(fake, True)
        self.assertEqual(fake.videos(), [video(1), video(2), video(3), video(5)])

    def test_matched_later_takes_the_video_from_a_provisional_track(self):
        self.set_candidates(2, (video(2), "Artist A Song 2"), (video(2, "w"), "Unclear"))
        fake = FakeYouTube()
        self.publish(fake, True)
        self.set_matched(4, video(2))
        self.publish(fake)
        self.assertEqual(fake.videos(), [video(1), video(2, "w"), video(3), video(2), video(5)])

    def test_approving_the_provisional_video_only_changes_the_flag(self):
        self.set_candidates(2, (video(2), "Artist A Song 2"))
        fake = FakeYouTube()
        self.publish(fake, True)
        self.set_matched(2, video(2))
        self.assertIn("將由暫定轉為正式（影片相同，不花配額） 1 首", self.preview(fake))
        fake.calls.clear()
        lines, _, problem = self.publish(fake)
        self.assertIsNone(problem)
        self.assertEqual(fake.writes(), [])
        self.assertFalse(self.items()["2"]["provisional"])

    def test_approving_another_video_replaces_the_provisional_one(self):
        self.set_candidates(2, (video(2), "Artist A Song 2"))
        fake = FakeYouTube()
        self.publish(fake, True)
        self.set_matched(2, video(2, "w"))
        self.publish(fake)
        self.assertEqual(fake.videos(), [video(1), video(2, "w"), video(3), video(5)])
        self.assertFalse(self.items()["2"]["provisional"])

    def test_provisional_tracks_stay_without_the_flag_or_when_ranking_changes(self):
        self.set_candidates(2, (video(2), "Unclear"))
        fake = FakeYouTube()
        self.publish(fake, True)
        self.set_candidates(2, (video(2, "w"), "Artist A Song 2"), (video(2), "Unclear"))
        self.set_candidates(4, (video(4), "Artist A Song 4"))
        fake.calls.clear()
        text = self.preview(fake)
        self.assertIn("有 1 首暫定曲目仍在清單中", text)
        self.assertIn("將移除 0 首", text)
        self.publish(fake)
        self.assertEqual(fake.writes(), [])
        self.publish(fake, True)
        self.assertEqual(fake.videos(), [video(1), video(2), video(3), video(4), video(5)])

    def test_unusable_provisional_video_is_replaced_or_removed(self):
        self.set_candidates(2, (video(2), "Artist A Song 2"))
        self.set_candidates(4, (video(4), "Artist A Song 4"))
        fake = FakeYouTube()
        self.publish(fake, True)
        self.set_candidates(2, (video(2), "Artist A Song 2 karaoke"), (video(2, "w"), "Unclear"))
        self.set_candidates(4, (video(4), "Artist A Song 4 karaoke"))
        self.assertIn("將移除 1 首", self.preview(fake))
        self.publish(fake)
        self.assertEqual(fake.videos(), [video(1), video(2, "w"), video(3), video(5)])
        self.assertTrue(self.items()["2"]["provisional"])

    def test_no_longer_matched_is_kept_as_provisional_only_with_the_flag(self):
        self.set_candidates(5, (video(5), "Artist A Song 5"))
        fake = FakeYouTube()
        self.publish(fake)
        self.unmatch(5)
        self.assertIn("將移除 1 首", self.preview(fake))
        fake.calls.clear()
        self.publish(fake, True)
        self.assertEqual(fake.writes(), [])
        self.assertTrue(self.items()["5"]["provisional"])

    def test_record_without_provisional_field_still_works(self):
        fake = FakeYouTube()
        self.publish(fake)
        record = read(self.path / "youtube-playlist.json")
        for item in record["items"].values():
            del item["provisional"]
        write(self.path / "youtube-playlist.json", record)
        validation.playlist(read(self.path / "spotify.json"), record)
        fake.calls.clear()
        self.assertIsNone(self.publish(fake, True)[2])
        self.assertEqual(fake.writes(), [])

    def test_409_that_had_succeeded_is_not_added_twice(self):
        self.set_candidates(2, (video(2), "Artist A Song 2"))
        fake = FakeYouTube()
        fake.trouble = [None, "lost"]
        self.assertIsNone(self.publish(fake, True)[2])
        self.assertEqual(fake.videos(), [video(1), video(2), video(3), video(5)])
        self.assertEqual(fake.calls.count(("POST", "playlistItems")), 4)
        self.assertTrue(self.items()["2"]["provisional"])

    def test_409_that_had_failed_is_retried(self):
        fake = FakeYouTube()
        fake.trouble = [None, "refused", "refused"]
        self.assertIsNone(self.publish(fake)[2])
        self.assertEqual(fake.videos(), [video(1), video(3), video(5)])
        self.assertEqual(fake.calls.count(("POST", "playlistItems")), 5)

    def test_409_on_delete_is_checked_too(self):
        for trouble in ("lost", "refused"):
            fake = FakeYouTube()
            (self.path / "youtube-playlist.json").unlink(missing_ok=True)
            self.set_matched(3, video(3))
            self.publish(fake)
            self.set_matched(3, video(3, "w"))
            fake.trouble, fake.calls = [trouble], []
            self.assertIsNone(self.publish(fake)[2])
            self.assertEqual(fake.videos(), [video(1), video(3, "w"), video(5)])
            self.assertEqual(fake.calls.count(("DELETE", "playlistItems")), 1 if trouble == "lost" else 2)

    def test_repeated_409_stops_and_keeps_progress(self):
        fake = FakeYouTube()
        fake.trouble = [None] + ["refused"] * 4
        _, _, problem = self.publish(fake, True)
        self.assertIn("409", problem)
        self.assertIn("已完成 1 筆、剩餘 2 筆", problem)
        self.assertIn("--provisional", problem)
        self.assertEqual(fake.calls.count(("POST", "playlistItems")), 5)
        self.assertEqual(sorted(self.items()), ["1"])
        self.assertIsNone(self.publish(fake)[2])
        self.assertEqual(fake.videos(), [video(1), video(3), video(5)])

    def test_last_retry_that_had_succeeded_is_adopted_next_time(self):
        fake = FakeYouTube()
        fake.trouble = ["refused"] * 3 + ["lost"]
        self.assertIsNotNone(self.publish(fake)[2])
        self.assertIsNone(self.publish(fake)[2])
        self.assertEqual(fake.videos(), [video(1), video(3), video(5)])

    def test_stale_list_after_409_never_leads_to_another_insert(self):
        fake = FakeYouTube()
        fake.trouble = [None, "lost"]

        def stale(method, path, params=None, body=None):
            result = fake(method, path, params, body)
            return {"items": []} if (method, path) == ("GET", "playlistItems") else result

        _, _, problem = self.publish(stale)
        self.assertIn("無法確認", problem)
        self.assertEqual(fake.calls.count(("POST", "playlistItems")), 2)
        self.assertIsNone(self.publish(fake)[2])
        self.assertEqual(fake.videos(), [video(1), video(3), video(5)])

    def test_quota_error_is_not_retried(self):
        fake = FakeYouTube(quota=2)
        _, _, problem = self.publish(fake, True)
        self.assertIn("今日配額用完，明天下午 4 點（台灣時間）後重跑同一指令可接續", problem)
        self.assertIn("--provisional", problem)
        self.assertEqual(fake.calls.count(("POST", "playlistItems")), 2)
        self.assertNotIn("--provisional", self.publish(fake)[2])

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

import copy
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch
from app import validation
from app.matching import load_rules, match
from app.spotify import Spotify, playlist_id
from app.storage import read, write
from app.workflow import approve, folder, import_source, lock, run

RULES = Path(__file__).resolve().parents[1] / "rules/youtube-matching.yaml"
CHANNEL = "UC" + "a" * 22


def track(position=1, name="Song A", identity="a" * 22):
    return dict(position=position, track_name=name, artists=["Artist A"], album="Album", spotify_track_id=identity,
                spotify_url="https://open.spotify.com/track/" + identity)


def candidate(title="Artist A - Song A (Official Music Video)", video="a" * 11):
    return dict(video_id=video, title=title, channel_id=CHANNEL, channel_title="Artist A")


def source(tracks=None):
    tracks = [track()] if tracks is None else tracks
    return dict(playlist_name="少年遊", spotify_playlist_id="p" * 22, spotify_url="https://open.spotify.com/playlist/" + "p" * 22,
                track_count=len(tracks), tracks=tracks)


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.rules = load_rules(RULES)
        self.rules["channels"][CHANNEL] = {"kind": "artist", "artists": ["Artist A"], "evidence": "https://artist.example"}

    def test_official_and_unverified(self):
        self.assertEqual(match(track(), [candidate()], self.rules)["status"], "matched")
        self.rules["channels"] = {}
        self.assertEqual(match(track(), [candidate()], self.rules)["status"], "review")

    def test_versions_rejected(self):
        for version in ("Live", "Remix", "Acoustic", "Radio Edit", "Extended Mix", "Remastered", "Cover", "Instrumental", "Karaoke", "Deluxe", "Slowed", "Reaction"):
            with self.subTest(version=version):
                self.assertNotEqual(match(track(), [candidate("Artist A Song A " + version)], self.rules)["status"], "matched")

    def test_exact_version_and_feature(self):
        self.assertEqual(match(track(name="Song A Live"), [candidate("Artist A Song A Live")], self.rules)["status"], "matched")
        t = track()
        t["artists"].append("Guest")
        self.assertEqual(match(t, [candidate()], self.rules)["status"], "review")

    def test_substring_and_ambiguity(self):
        self.assertEqual(match(track(name="Song"), [candidate("Artist A Songs Music Video")], self.rules)["status"], "review")
        self.assertEqual(match(track(), [candidate(), candidate(video="b" * 11)], self.rules)["status"], "review")

    def test_priority_not_search_order(self):
        result = match(track(), [candidate("Artist A Song A Official Audio", "b" * 11), candidate()], self.rules)
        self.assertEqual(result["youtube_video_id"], "a" * 11)

    def test_topic_requires_evidence(self):
        c = candidate("Artist A Song A")
        c["channel_title"] = "Artist A - Topic"
        self.rules["channels"] = {}
        self.assertEqual(match(track(), [c], self.rules)["status"], "review")
        self.rules["allow_topic_channel"] = False
        self.assertEqual(match(track(), [c], self.rules)["status"], "not_found")

    def test_topic_channel_name_credits_artist(self):
        # Topic uploads are titled with the song only; the artist is in the channel name.
        c = dict(candidate("Song A"), channel_title="Artist A - Topic")
        self.rules["channels"][CHANNEL]["kind"] = "topic"
        result = match(track(), [c], self.rules)
        self.assertEqual((result["status"], result["source_type"]), ("matched", "topic_audio"))
        # An official video for the same song still outranks Topic audio.
        official = "UC" + "b" * 22
        self.rules["channels"][official] = {"kind": "artist", "artists": ["Artist A"], "evidence": "https://artist.example"}
        video = dict(candidate(video="b" * 11), channel_id=official)
        self.assertEqual(match(track(), [c, video], self.rules)["youtube_video_id"], "b" * 11)
        # Other artists' Topic channels, and non-Topic channel names, do not credit the artist.
        self.assertEqual(match(track(), [dict(c, channel_title="Artist B - Topic")], self.rules)["status"], "review")
        self.assertEqual(match(track(), [dict(c, channel_title="Artist A")], self.rules)["status"], "review")
        # Every credited artist is still required.
        t = track()
        t["artists"].append("Guest")
        self.assertEqual(match(t, [c], self.rules)["status"], "review")
        self.assertEqual(match(t, [dict(c, title="Song A (feat. Guest)")], self.rules)["status"], "matched")
        # Without registered evidence a Topic channel is never matched automatically.
        self.rules["channels"] = {}
        self.assertEqual(match(track(), [c], self.rules)["status"], "review")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_lock_blocks_another_process_and_releases(self):
        code = "from pathlib import Path; import sys; from app.workflow import lock\ntry:\n with lock(Path(sys.argv[1])): pass\nexcept ValueError:\n sys.exit(2)\n"
        command = [sys.executable, "-c", code, str(self.root)]
        with lock(self.root):
            blocked = subprocess.run(command, cwd=RULES.parent.parent, capture_output=True, text=True)
            self.assertEqual(blocked.returncode, 2, blocked.stderr)
        released = subprocess.run(command, cwd=RULES.parent.parent, capture_output=True, text=True)
        self.assertEqual(released.returncode, 0, released.stderr)

    def test_lock_releases_after_error(self):
        with self.assertRaises(RuntimeError):
            with lock(self.root):
                raise RuntimeError("interrupted")
        with lock(self.root):
            pass

    def test_resume_after_failure_and_cache(self):
        slug = import_source(self.root, source([track(), track(2, "Song B", "b" * 22)]))
        calls = []
        def search(query):
            calls.append(query)
            if len(calls) == 2:
                raise RuntimeError("quota")
            return [candidate()]
        with self.assertRaises(RuntimeError):
            run(self.root, slug, RULES, search_fn=search)
        doc = read(folder(self.root, slug) / "youtube-candidates.json")
        self.assertEqual(doc["tracks"]["1"]["search_status"], "completed")
        self.assertEqual(doc["tracks"]["2"]["search_status"], "failed")
        with patch("app.youtube.search", return_value=[]) as search_mock:
            run(self.root, slug, RULES)
            self.assertEqual(search_mock.call_count, 1)
            run(self.root, slug, RULES)
            self.assertEqual(search_mock.call_count, 1)
        with patch("app.youtube.search", side_effect=AssertionError("network")):
            run(self.root, slug, RULES, offline=True)

    def test_approval_survives_refresh(self):
        slug = import_source(self.root, source())
        run(self.root, slug, RULES, search_fn=lambda q: [candidate()])
        approve(self.root, slug, 1, "a" * 11, "official_music_video", "Checked artist website", RULES)
        result = run(self.root, slug, RULES, refresh=True, search_fn=lambda q: [])
        self.assertTrue(result["tracks"][0]["approved"])
        self.assertEqual(result["tracks"][0]["youtube_video_id"], "a" * 11)
        self.assertEqual(len(read(folder(self.root, slug) / "youtube-candidates.json")["tracks"]["1"]["history"]), 1)

    def test_duplicate_track_cache(self):
        slug = import_source(self.root, source([track(), track(2)]))
        with patch("app.youtube.search", return_value=[]) as search_mock:
            run(self.root, slug, RULES)
            self.assertEqual(search_mock.call_count, 1)
            run(self.root, slug, RULES, refresh=True)
            self.assertEqual(search_mock.call_count, 2)

    def test_import_change_protected(self):
        import_source(self.root, source())
        changed = source([track(name="Changed")])
        with self.assertRaises(ValueError):
            import_source(self.root, changed)

    def test_order_and_schema_validation(self):
        data = source([track(), track(2, "Song B", "b" * 22)])
        slug = import_source(self.root, data)
        mapped = run(self.root, slug, RULES, search_fn=lambda q: [])
        mapped["tracks"].reverse()
        with self.assertRaises(ValueError):
            validation.mapping(data, mapped)
        bad = copy.deepcopy(data)
        bad["tracks"][0]["artists"] = [" "]
        with self.assertRaises(ValueError):
            validation.source(bad)

    def test_cross_song_duplicate_approval_blocked(self):
        slug = import_source(self.root, source([track(), track(2, "Song B", "b" * 22)]))
        run(self.root, slug, RULES, search_fn=lambda q: [candidate()])
        approve(self.root, slug, 1, "a" * 11, "official_audio", "verified", RULES)
        with self.assertRaises(ValueError):
            approve(self.root, slug, 2, "a" * 11, "official_audio", "verified", RULES)
        self.assertNotIn("2", read(folder(self.root, slug) / "approvals.json"))


class SpotifyTests(unittest.TestCase):
    def test_url(self):
        self.assertEqual(playlist_id("https://open.spotify.com/playlist/" + "a" * 22 + "?si=test"), "a" * 22)
        with self.assertRaises(ValueError):
            playlist_id("https://evil.example/playlist/" + "a" * 22)

    def test_pagination_current_and_legacy_fields(self):
        raw = dict(id="a" * 22, name="Song A", type="track", artists=[{"name": "Artist A"}], album={"name": "Album"})
        meta = {"name": "Playlist", "snapshot_id": "1"}
        client = Spotify(Path("."))
        with patch.object(client, "get", side_effect=[meta, {"total": 2, "items": [{"item": raw}], "next": "next"},
                                                       {"total": 2, "items": [{"track": raw}], "next": None}, meta]):
            data = client.playlist("p" * 22)
        self.assertEqual([t["position"] for t in data["tracks"]], [1, 2])

    def test_unavailable_and_snapshot_change(self):
        client = Spotify(Path("."))
        with patch.object(client, "get", side_effect=[{"name": "P", "snapshot_id": "1"}, {"total": 1, "items": [{"item": None}], "next": None}]):
            with self.assertRaises(ValueError):
                client.playlist("p" * 22)
        with patch.object(client, "get", side_effect=[{"name": "P", "snapshot_id": "1"}, {"total": 0, "items": [], "next": None}, {"snapshot_id": "2"}]):
            with self.assertRaises(ValueError):
                client.playlist("p" * 22)


if __name__ == "__main__":
    unittest.main()

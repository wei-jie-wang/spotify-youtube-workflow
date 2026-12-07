import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from app import remote
from app.api import APIError
from app.storage import digest, read
from app.workflow import approve, folder, import_source, run

RULES = Path(__file__).resolve().parents[1] / "rules/youtube-matching.yaml"
CHANNEL = "UC" + "a" * 22
PASSWORD = "correct horse battery"


def track(position, name, identity):
    return dict(position=position, track_name=name, artists=["Secret Singer"], album="Album", spotify_track_id=identity,
                spotify_url="https://open.spotify.com/track/" + identity)


def candidate(title, video):
    return dict(video_id=video, title=title, channel_id=CHANNEL, channel_title="Channel Z")


class RemoteReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        tracks = [track(1, "Hidden Melody", "a" * 22), track(2, "Quiet Harbor", "b" * 22)]
        self.data = dict(playlist_name="祕密歌單", spotify_playlist_id="p" * 22, spotify_url="https://open.spotify.com/playlist/" + "p" * 22,
                         track_count=2, tracks=tracks)
        self.slug = import_source(self.root, self.data)
        found = {"Hidden Melody": [candidate("Hidden Melody clip", "a" * 11), candidate("Hidden Melody other", "c" * 11)],
                 "Quiet Harbor": [candidate("Quiet Harbor clip", "b" * 11)]}
        run(self.root, self.slug, RULES, search_fn=lambda q: next(v for k, v in found.items() if k in q))
        self.path = folder(self.root, self.slug)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.path.iterdir()}

    def export(self, password=PASSWORD):
        return remote.export(self.root, self.slug, RULES, self.root / "out", password)

    def decisions(self, items, **overrides):
        doc = dict(export_id="x" * 22, source_hash=digest(self.data), reviewer="Alice", exported_at="2026-12-06T00:00:00Z", decisions=items)
        doc.update(overrides)
        file = self.root / "decisions.json"
        file.write_text(json.dumps(doc), encoding="utf-8")
        return file

    def decision(self, position=1, video="c" * 11, supplied=False, **overrides):
        return dict(dict(position=position, spotify_track_id=("a" if position == 1 else "b") * 22, video_id=video,
                         source_type="official_music_video", note="looked right", supplied=supplied), **overrides)

    def test_export_encrypts_and_leaves_playlist_untouched(self):
        before = self.snapshot()
        target, export_id = self.export()
        self.assertEqual(before, self.snapshot())
        page = target.read_text(encoding="utf-8")
        for secret in ("Hidden Melody", "Quiet Harbor", "Secret Singer", "祕密歌單", self.slug, "p" * 22, "a" * 22, "Channel Z", "clip"):
            self.assertNotIn(secret, page)
        envelope = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page).group(1))
        self.assertGreaterEqual(envelope["iterations"], 600000)
        payload = json.loads(remote.unseal(envelope, PASSWORD))
        self.assertEqual((payload["export_id"], payload["source_hash"], payload["slug"]), (export_id, digest(self.data), self.slug))
        self.assertEqual([t["track"] for t in payload["tracks"]], ["Hidden Melody", "Quiet Harbor"])
        self.assertEqual(payload["tracks"][0]["spotify_track_id"], "a" * 22)
        with self.assertRaises(Exception):
            remote.unseal(envelope, PASSWORD + "x")
        # Each export uses fresh salt and nonce.
        self.assertNotEqual(envelope["salt"], json.loads(re.search(r'application/json">(.*?)</script>', self.export()[0].read_text(encoding="utf-8")).group(1))["salt"])

    def test_short_password_rejected(self):
        with self.assertRaises(ValueError):
            self.export("short pass")
        self.assertFalse((self.root / "out").exists())

    def test_cli_reads_password_from_environment_only(self):
        environment = dict(os.environ, REVIEW_PASSWORD=PASSWORD)
        result = subprocess.run([sys.executable, "-m", "app", "--root", str(self.root), "export-review", self.slug, "--out", str(self.root / "cli")],
                                cwd=Path(__file__).resolve().parents[1], env=environment, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
        self.assertNotIn(PASSWORD.encode(), result.stdout + result.stderr + (self.root / "cli/index.html").read_bytes())

    def test_import_applies_with_reviewer_and_is_resumable(self):
        file = self.decisions([self.decision()])
        self.assertEqual(remote.import_review(self.root, self.slug, file, RULES), [("applied", 1, "c" * 11)])
        entry = read(self.path / "approvals.json")["1"]
        self.assertEqual(entry["reviewer"], {"name": "Alice", "via": "import-review", "export_id": "x" * 22})
        self.assertEqual(entry["selection"]["youtube_video_id"], "c" * 11)
        self.assertEqual(remote.import_review(self.root, self.slug, file, RULES), [("same", 1, "c" * 11)])
        # A local approval does not carry a reviewer.
        approve(self.root, self.slug, 2, "b" * 11, "official_audio", "local", RULES)
        self.assertNotIn("reviewer", read(self.path / "approvals.json")["2"])

    def test_import_rejects_other_snapshot(self):
        with self.assertRaisesRegex(ValueError, "快照"):
            remote.import_review(self.root, self.slug, self.decisions([self.decision()], source_hash="0" * 64), RULES)
        with self.assertRaises(ValueError):
            remote.import_review(self.root, self.slug, self.decisions([dict(self.decision(), extra=1)]), RULES)

    def test_import_failures_are_per_decision(self):
        file = self.decisions([self.decision(spotify_track_id="z" * 22), self.decision(2, "q" * 11), self.decision(9, "c" * 11, spotify_track_id="c" * 22)])
        outcomes = remote.import_review(self.root, self.slug, file, RULES)
        self.assertEqual([o[0] for o in outcomes], ["failed", "failed", "failed"])
        self.assertIn("曲目 ID", outcomes[0][2])
        self.assertIn("候選池", outcomes[1][2])
        self.assertFalse((self.path / "approvals.json").exists())

    def test_conflict_skipped_unless_overwrite(self):
        approve(self.root, self.slug, 1, "a" * 11, "official_audio", "owner chose", RULES)
        file = self.decisions([self.decision()])
        outcomes = remote.import_review(self.root, self.slug, file, RULES)
        self.assertEqual(outcomes[0][0], "skipped")
        self.assertEqual(read(self.path / "approvals.json")["1"]["selection"]["youtube_video_id"], "a" * 11)
        self.assertEqual(remote.import_review(self.root, self.slug, file, RULES, overwrite=True)[0][0], "applied")
        entry = read(self.path / "approvals.json")["1"]
        self.assertEqual((entry["selection"]["youtube_video_id"], entry["previous"]["selection"]["youtube_video_id"]), ("c" * 11, "a" * 11))

    def test_dry_run_writes_nothing_and_spends_nothing(self):
        before = self.snapshot()
        file = self.decisions([self.decision(), self.decision(2, "s" * 11, supplied=True)])
        with patch("app.youtube.video", side_effect=AssertionError("no lookups in dry-run")):
            outcomes = remote.import_review(self.root, self.slug, file, RULES, dry_run=True)
        self.assertEqual([o[0] for o in outcomes], ["applied", "applied"])
        self.assertEqual(before, self.snapshot())

    def test_supplied_video_without_a_type_gets_one_on_import(self):
        item = self.decision(2, "s" * 11, supplied=True)
        del item["source_type"]
        file = self.decisions([item])
        lookup = lambda identity: candidate("Quiet Harbor (Official Audio)", identity)
        self.assertEqual(remote.import_review(self.root, self.slug, file, RULES, video_fn=lookup), [("applied", 2, "s" * 11)])
        self.assertEqual(read(self.path / "approvals.json")["2"]["selection"]["source_type"], "official_audio")
        # Running the same file again changes nothing.
        self.assertEqual(remote.import_review(self.root, self.slug, file, RULES, video_fn=lookup), [("same", 2, "s" * 11)])

    def test_supplied_video_goes_through_add_candidate(self):
        file = self.decisions([self.decision(2, "s" * 11, supplied=True)])
        calls = []

        def lookup(identity):
            calls.append(identity)
            if len(calls) == 1:
                raise APIError(429, "API HTTP 429")
            return candidate("Quiet Harbor (official)", identity)

        failed = remote.import_review(self.root, self.slug, file, RULES, video_fn=lookup)
        self.assertEqual(failed[0][0], "failed")
        self.assertIn("429", failed[0][2])
        self.assertFalse((self.path / "approvals.json").exists())
        self.assertEqual(remote.import_review(self.root, self.slug, file, RULES, video_fn=lookup), [("applied", 2, "s" * 11)])
        self.assertEqual(calls, ["s" * 11, "s" * 11])
        self.assertEqual(read(self.path / "youtube-candidates.json")["tracks"]["2"]["manual"][0]["video_id"], "s" * 11)
        self.assertEqual(read(self.path / "approvals.json")["2"]["selection"]["youtube_video_id"], "s" * 11)
        # Already in the pool now: a rerun neither looks it up again nor changes anything.
        self.assertEqual(remote.import_review(self.root, self.slug, file, RULES, video_fn=lookup), [("same", 2, "s" * 11)])
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()

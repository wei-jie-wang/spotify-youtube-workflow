from pathlib import Path
import tempfile
import unittest
from app import aliases
from app.matching import load_rules, match
from app.storage import digest, read, write
from app.workflow import folder, import_source, run

RULES = Path(__file__).resolve().parents[1] / "rules/youtube-matching.yaml"
CHANNEL = "UC" + "a" * 22
ARTIST, OTHER = "A" * 22, "B" * 22


def track(position=1, name="Song A", identity="a" * 22, artists=("Zhang San",)):
    return dict(position=position, track_name=name, artists=list(artists), album="Album", spotify_track_id=identity,
                spotify_url="https://open.spotify.com/track/" + identity)


def source(tracks):
    return dict(playlist_name="少年遊", spotify_playlist_id="p" * 22, spotify_url="https://open.spotify.com/playlist/" + "p" * 22,
                track_count=len(tracks), tracks=tracks)


def candidate(title, video="a" * 11):
    return dict(video_id=video, title=title, channel_id=CHANNEL, channel_title="Channel")


def alias(identity=ARTIST, name="Zhang San", confirmed=("張三",), preferred="張三", status="confirmed", candidates=()):
    return dict(spotify_artist_id=identity, source_names=[name], preferred_search_name=preferred,
                confirmed_aliases=list(confirmed), candidate_aliases=list(candidates), status=status)


class AliasTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.table = self.root / "data/artists/aliases.json"

    def prepare(self, data, entries, credits):
        """credits: {artist id: [positions]}; names come from the alias entries."""
        slug = import_source(self.root, data)
        write(self.table, {"artists": {e["spotify_artist_id"]: e for e in entries}})
        names = {e["spotify_artist_id"]: e["source_names"] for e in entries}
        write(folder(self.root, slug) / "artist-inventory.json", {"source_hash": digest(data), "artists": [
            {"spotify_artist_id": identity, "source_names": names[identity],
             "tracks": [{"position": p, "spotify_track_id": data["tracks"][p - 1]["spotify_track_id"]} for p in positions]}
            for identity, positions in credits.items()]})
        return slug

    def test_confirmed_alias_matches_title_and_channel(self):
        rules = load_rules(RULES)
        rules["channels"][CHANNEL] = {"kind": "artist", "artists": ["張三"], "evidence": "https://artist.example"}
        video = candidate("張三 - Song A (Official Music Video)")
        self.assertEqual(match(track(), [video], rules)["status"], "review")
        self.assertEqual(match(track(), [video], rules, [["Zhang San", "張三"]])["status"], "matched")
        # Every credited artist still has to be named.
        both = track(artists=("Zhang San", "Guest"))
        self.assertEqual(match(both, [video], rules, [["Zhang San", "張三"], ["Guest"]])["status"], "review")

    def test_preferred_query_and_no_fallback_when_named(self):
        slug = self.prepare(source([track()]), [alias()], {ARTIST: [1]})
        calls = []
        def search(query):
            calls.append(query)
            return [candidate("張三 Song A")]
        mapped = run(self.root, slug, RULES, search_fn=search)
        self.assertEqual(calls, ["張三 Song A"])
        self.assertIsNotNone(mapped["aliases_hash"])
        self.assertNotIn("藝人或 featuring 資訊未完整吻合", mapped["tracks"][0]["assessments"][0]["reasons"])
        self.assertIn("Search: 張三 Song A", (folder(self.root, slug) / "review.md").read_text(encoding="utf-8"))

    def test_dashboard_reports_progress_and_escapes_titles(self):
        import json, re
        data = source([track(), track(2, "Song B", "b" * 22)])
        slug = self.prepare(data, [alias()], {ARTIST: [1, 2]})
        def search(query):
            if "Song B" in query:
                raise RuntimeError("quota")
            return [candidate("張三 Song A </script><script>alert(1)</script>")]
        with self.assertRaises(RuntimeError):
            run(self.root, slug, RULES, search_fn=search)
        page = (folder(self.root, slug) / "dashboard.html").read_text(encoding="utf-8")
        self.assertEqual(page.count("</script>"), 2)
        shown = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S).group(1))
        self.assertEqual([t["search"] for t in shown["tracks"]], ["completed", "failed"])
        self.assertEqual(shown["steps"][2]["value"], "1 / 2")
        self.assertEqual(shown["tracks"][0]["artists"], "張三")
        self.assertIn("alert(1)", shown["tracks"][0]["candidates"][0]["title"])

    def test_fallback_to_source_name_merges_and_resumes_from_cache(self):
        slug = self.prepare(source([track()]), [alias()], {ARTIST: [1]})
        calls = []
        def search(query):
            calls.append(query)
            if len(calls) == 2:
                raise RuntimeError("quota")
            return [candidate("Unrelated"), candidate("Zhang San Song A", "b" * 11)] if "Zhang" in query else [candidate("Unrelated")]
        with self.assertRaises(RuntimeError):
            run(self.root, slug, RULES, search_fn=search)
        doc = folder(self.root, slug) / "youtube-candidates.json"
        self.assertEqual(read(doc)["tracks"]["1"]["search_status"], "failed")
        run(self.root, slug, RULES, search_fn=search)
        self.assertEqual(calls, ["張三 Song A", "Zhang San Song A", "Zhang San Song A"])
        entry = read(doc)["tracks"]["1"]
        self.assertEqual([c["video_id"] for c in entry["candidates"]], ["a" * 11, "b" * 11])
        self.assertEqual(entry["fallback"]["query"], "Zhang San Song A")

    def test_unconfirmed_names_are_not_used(self):
        entries = [alias(status="needs_review", confirmed=(), preferred="Zhang San", candidates=("張三",))]
        slug = self.prepare(source([track()]), entries, {ARTIST: [1]})
        calls = []
        mapped = run(self.root, slug, RULES, search_fn=lambda q: calls.append(q) or [candidate("張三 Song A")])
        self.assertEqual(calls, ["Zhang San Song A"])
        self.assertIn("藝人或 featuring 資訊未完整吻合", mapped["tracks"][0]["assessments"][0]["reasons"])
        with self.assertRaises(ValueError):
            aliases.validate({"artists": {ARTIST: alias(status="needs_review", confirmed=(), candidates=("張三",))}})

    def test_same_name_different_ids_stay_separate(self):
        data = source([track(), track(2, "Song B", "b" * 22)])
        entries = [alias(), alias(OTHER, confirmed=("李四",), preferred="李四")]
        slug = self.prepare(data, entries, {ARTIST: [1], OTHER: [2]})
        resolved = aliases.resolve(self.table, folder(self.root, slug) / "artist-inventory.json", data)
        self.assertEqual([resolved[p][0]["search"] for p in (1, 2)], ["張三", "李四"])

    def test_missing_inventory_keeps_source_names(self):
        slug = import_source(self.root, source([track()]))
        write(self.table, {"artists": {ARTIST: alias()}})
        calls = []
        mapped = run(self.root, slug, RULES, search_fn=lambda q: calls.append(q) or [])
        self.assertEqual(calls, ["Zhang San Song A"])
        self.assertIsNone(mapped["aliases_hash"])

    def test_stale_or_incomplete_inventory_fails(self):
        data = source([track(artists=("Zhang San", "Guest"))])
        slug = self.prepare(data, [alias()], {ARTIST: [1]})
        with self.assertRaises(ValueError):
            run(self.root, slug, RULES, offline=True)
        inventory = folder(self.root, slug) / "artist-inventory.json"
        write(inventory, dict(read(inventory), source_hash="0" * 64))
        with self.assertRaises(ValueError):
            run(self.root, slug, RULES, offline=True)


if __name__ == "__main__":
    unittest.main()

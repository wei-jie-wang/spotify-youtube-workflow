from . import validation
from .storage import digest, read

ID = {"type": "string", "pattern": "^[A-Za-z0-9]{22}$"}
NAMES = {"type": "array", "items": validation.TEXT}
TABLE = {"type": "object", "required": ["artists"], "properties": {"artists": {"type": "object", "additionalProperties": {
    "type": "object", "required": ["spotify_artist_id", "source_names", "preferred_search_name", "confirmed_aliases", "status"],
    "properties": {"spotify_artist_id": ID, "source_names": dict(NAMES, minItems=1), "preferred_search_name": validation.TEXT,
                   "confirmed_aliases": NAMES, "status": {"enum": ["confirmed", "source_only", "needs_review"]}}}}}}
INVENTORY = {"type": "object", "required": ["source_hash", "artists"], "properties": {"artists": {"type": "array", "items": {
    "type": "object", "required": ["spotify_artist_id", "source_names", "tracks"],
    "properties": {"spotify_artist_id": ID, "source_names": dict(NAMES, minItems=1), "tracks": {"type": "array", "items": {
        "type": "object", "required": ["position", "spotify_track_id"]}}}}}}}


def validate(table):
    validation.schema(table, TABLE)
    for identity, entry in table["artists"].items():
        if entry["spotify_artist_id"] != identity:
            raise ValueError(f"別名表 Artist ID 與鍵不一致：{identity}")
        # Only confirmed entries may contribute aliases; the search name must be evidenced.
        allowed = entry["source_names"] + (entry["confirmed_aliases"] if entry["status"] == "confirmed" else [])
        if entry["preferred_search_name"] not in allowed:
            raise ValueError(f"別名表優先搜尋名稱缺少已確認依據：{identity}")


def resolve(aliases_path, inventory_path, data):
    """Per-position artist names, or None when aliases cannot be tied to Spotify Artist IDs.

    Returns {position: [{"names": [source, *confirmed aliases], "search": name}, ...]} in
    the track's artist order. Names are never matched across different Artist IDs.
    """
    table, inventory = read(aliases_path), read(inventory_path)
    if table is None or inventory is None:
        return None
    validate(table)
    validation.schema(inventory, INVENTORY)
    if inventory["source_hash"] != digest(data):
        raise ValueError("artist-inventory 與 Spotify 快照不同")
    tracks = {t["position"]: t for t in data["tracks"]}
    credited = {}
    for artist in inventory["artists"]:
        entry = table["artists"].get(artist["spotify_artist_id"])
        if entry is None or not set(artist["source_names"]) <= set(entry["source_names"]):
            raise ValueError(f"別名表未涵蓋 Artist ID：{artist['spotify_artist_id']}")
        for item in artist["tracks"]:
            track = tracks.get(item["position"])
            if track is None or track["spotify_track_id"] != item["spotify_track_id"]:
                raise ValueError("artist-inventory 的曲目與來源不同")
            credited.setdefault(item["position"], []).append((artist["source_names"], entry))
    resolved = {}
    for position, track in tracks.items():
        pool, artists = credited.get(position, []), []
        for name in track["artists"]:
            found = next((pair for pair in pool if name in pair[0]), None)
            if found is None:
                raise ValueError(f"artist-inventory 未涵蓋第 {position} 首的藝人")
            pool.remove(found)
            entry = found[1]
            confirmed = entry["status"] == "confirmed"
            names = [name] + [a for a in (entry["confirmed_aliases"] if confirmed else []) if a != name]
            artists.append({"names": names, "search": entry["preferred_search_name"] if confirmed else name})
        resolved[position] = artists
    return resolved


def queries(track, artists):
    """Search queries in order: preferred names first, then Spotify's original names."""
    original = " ".join(track["artists"]) + " " + track["track_name"]
    if not artists:
        return [original]
    preferred = " ".join(a["search"] for a in artists) + " " + track["track_name"]
    return [preferred] if preferred == original else [preferred, original]

import re
import unicodedata
import yaml

TYPES = ["official_music_video", "official_performance", "official_live", "official_visualizer",
         "official_lyric_video", "official_audio", "artist_official_other", "label_official_other", "topic_audio", "unknown"]


def norm(value):
    return re.sub(r"[^\w]+", " ", unicodedata.normalize("NFKC", value).casefold()).strip()


def contains(text, phrase):
    return bool(phrase) and (" " + phrase + " ") in (" " + text + " ")


def load_rules(path):
    try:
        rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"Matching Rules YAML 格式錯誤：{error}") from None
    if not isinstance(rules, dict) or set(rules.get("priority", [])) != set(TYPES) - {"unknown"} or len(rules["priority"]) != len(TYPES) - 1:
        raise ValueError("rules.priority 必須包含所有 source_type（不含 unknown），且不可重複")
    for key in ("allow_topic_channel", "allow_live_when_original_not_live", "allow_remix_when_original_not_remix"):
        if type(rules.get(key)) is not bool:
            raise ValueError(f"rules.{key} 必須為 boolean")
    for key in ("version_patterns", "video_types", "channels"):
        if not isinstance(rules.get(key), dict):
            raise ValueError(f"rules.{key} 必須為 mapping")
    if not isinstance(rules.get("reject_patterns"), list):
        raise ValueError("rules.reject_patterns 必須為 list")
    for pattern in list(rules["version_patterns"].values()) + list(rules["video_types"].values()) + rules["reject_patterns"]:
        re.compile(pattern, re.I)
    if not set(rules["video_types"]) <= set(TYPES):
        raise ValueError("未知 video_types")
    for channel, relation in rules["channels"].items():
        if not re.fullmatch(r"UC[\w-]{22}", channel) or relation.get("kind") not in ("artist", "label", "topic") or not relation.get("artists") or not relation.get("evidence"):
            raise ValueError("channels 必須提供有效 channel ID、kind、artists 與 evidence")
    return rules


TOPIC = " - Topic"


def text_match(track, candidate, names=None):
    """Whether the candidate names the track and every credited artist (by any accepted name).

    Auto-generated Topic videos are titled with the song only and carry the artist in the
    channel name, so there the channel name also counts towards naming the artists.
    """
    title = norm(candidate["title"])
    channel = candidate["channel_title"]
    credit = title + " " + norm(channel[:-len(TOPIC)]) if channel.endswith(TOPIC) else title
    groups = names or [[a] for a in track["artists"]]
    return (contains(title, norm(track["track_name"])),
            all(any(contains(credit, norm(n)) for n in group) for group in groups))


def assess(track, candidate, rules, names=None):
    # names: per-artist accepted names (Spotify name plus confirmed aliases), in artist order.
    names = names or [[a] for a in track["artists"]]
    title = candidate["title"]
    named, credited = text_match(track, candidate, names)
    reasons = []
    rejected = any(re.search(p, title, re.I) for p in rules["reject_patterns"])
    if rejected:
        reasons.append("禁止的影片類型")
    if not named:
        reasons.append("曲名未完整吻合")
    if not credited:
        reasons.append("藝人或 featuring 資訊未完整吻合")
    for version, pattern in rules["version_patterns"].items():
        source = bool(re.search(pattern, track["track_name"], re.I))
        target = bool(re.search(pattern, title, re.I))
        allowed = version in ("live", "remix") and rules[f"allow_{version}_when_original_not_{version}"] and not source
        if source != target and not allowed:
            reasons.append(f"版本不符：{version}")
            rejected = True
    relation = rules["channels"].get(candidate["channel_id"], {})
    official = bool(relation) and bool({norm(n) for n in names[0]} & {norm(a) for a in relation["artists"]})
    topic = candidate["channel_title"].endswith(TOPIC) or relation.get("kind") == "topic"
    source_type = "unknown"
    if topic:
        source_type = "topic_audio"
        if not rules["allow_topic_channel"]:
            rejected = True
            reasons.append("Topic 已停用")
    elif official:
        source_type = next((key for key, pattern in rules["video_types"].items() if re.search(pattern, title, re.I)),
                           "label_official_other" if relation["kind"] == "label" else "artist_official_other")
    if not official:
        reasons.append("官方頻道與藝人關係尚未驗證")
    return dict(candidate, source_type=source_type, reasons=reasons, rejected=rejected,
                confidence="high" if not reasons else "low" if rejected else "medium")


def match(track, candidates, rules, names=None):
    assessments = [assess(track, c, rules, names) for c in candidates]
    high = [c for c in assessments if c["confidence"] == "high" and not c["rejected"]]
    high.sort(key=lambda c: rules["priority"].index(c["source_type"]))
    ambiguous = len(high) > 1 and high[0]["source_type"] == high[1]["source_type"]
    selected = high[0] if high and not ambiguous else None
    status = "matched" if selected else "review" if any(not c["rejected"] for c in assessments) else "not_found"
    return {"position": track["position"], "spotify_track_id": track["spotify_track_id"],
            "track": track["track_name"], "artists": track["artists"], "status": status,
            "confidence": "high" if selected else "medium" if status == "review" else "low",
            "youtube_video_id": selected["video_id"] if selected else None,
            "youtube_url": "https://www.youtube.com/watch?v=" + selected["video_id"] if selected else None,
            "source_type": selected["source_type"] if selected else "unknown", "approved": False,
            "reason": "多個同優先度候選，需人工確認" if ambiguous else "依規則比對", "assessments": assessments}


def ranked(assessments):
    """Candidates as people see them: still in play first, then the fewest doubts."""
    return sorted(assessments, key=lambda c: (c["rejected"], len(c["reasons"])))


def plausible(assessments):
    """Ranked candidates still in play; the first is the thumbnail and the provisional choice in publish."""
    return [c for c in ranked(assessments) if not c["rejected"]]

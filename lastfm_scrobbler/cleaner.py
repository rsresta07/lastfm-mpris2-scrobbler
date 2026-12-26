import re
from typing import Any, List, Optional, Tuple

# Patterns to strip from titles (e.g. YouTube video fluff)
FLUFF_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\s*[\(\[\{]\s*(?:official\s+(?:music\s+)?video|official\s+audio|official\s+lyric\s+video|official\s+visualizer|official|music\s+video|audio|lyric\s+video|lyrics|visualizer|clip\s+officiel)\s*[\)\]\}]",
        r"\s*[\(\[\{]\s*(?:hd|hq|4k|1080p|720p|remastered\s+video)\s*[\)\]\}]",
        r"\s*[\(\[\{]\s*(?:audio\s+only|album\s+version|full\s+song)\s*[\)\]\}]",
        r"\s*\|.*$",  # Pipes like "Song Title | Official Music Video"
    )
]

GENERIC_ARTISTS = {
    "",
    "unknown",
    "unknown artist",
    "youtube",
    "firefox",
    "chromium",
    "google chrome",
    "chrome",
    "vlc",
    "vlc media player",
    "mpv",
    "spotify",
}


def clean_artist(artist_input: Any) -> str:
    if isinstance(artist_input, (list, tuple)):
        # Join multiple artists with comma, or take the first non-empty
        valid = [str(a).strip() for a in artist_input if str(a).strip()]
        artist = ", ".join(valid)
    elif isinstance(artist_input, str):
        artist = artist_input.strip()
    else:
        artist = ""
    return artist


def clean_title(title_input: Any) -> str:
    if not title_input:
        return ""
    title = str(title_input).strip()

    # Remove enclosing quotes if any
    if (title.startswith('"') and title.endswith('"')) or (title.startswith("'") and title.endswith("'")):
        title = title[1:-1].strip()

    # Remove video / audio fluff patterns
    for pat in FLUFF_PATTERNS:
        title = pat.sub("", title)

    # Clean double spaces
    title = re.sub(r"\s+", " ", title).strip()
    return title


def parse_and_clean_metadata(
    raw_artist: Any,
    raw_title: Any,
    raw_album: Any = "",
    raw_album_artist: Any = "",
    clean_fluff: bool = True,
) -> Tuple[str, str, str, str]:
    artist = clean_artist(raw_artist)
    title = str(raw_title or "").strip()
    album = str(raw_album or "").strip()
    album_artist = clean_artist(raw_album_artist)

    # Check if artist is empty or generic, or if title contains "Artist - Title"
    if (not artist or artist.lower() in GENERIC_ARTISTS) and " - " in title:
        parts = title.split(" - ", 1)
        artist = parts[0].strip()
        title = parts[1].strip()
    elif not artist and " – " in title:  # En-dash
        parts = title.split(" – ", 1)
        artist = parts[0].strip()
        title = parts[1].strip()

    if clean_fluff:
        title = clean_title(title)

    return artist, title, album, album_artist

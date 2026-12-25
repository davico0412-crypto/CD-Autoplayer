"""Spotify-Fortsetzung: Seed bestimmen, Radio-Queue bauen, Overrides."""
import re

import spotipy

import config


def split_override(track_name: str) -> tuple[str, str | None]:
    """Trennt einen Marker '//n' vom Tracknamen.

    Rückgabe: (sauberer Name, Marker oder None).
    """
    match = re.search(config.OVERRIDE_MARKER_PATTERN, track_name)
    if match:
        marker = f"//{match.group(1)}"
        clean = track_name[: match.start()].strip()
        return clean, marker
    return track_name, None


def override_uri(marker: str) -> str | None:
    """Hartkodierter Spotify-Link für einen Marker, falls vorhanden."""
    return config.OVERRIDES.get(marker)


def search_track(sp: spotipy.Spotify, artist: str, title: str) -> str | None:
    """Track bei Spotify suchen, Track-URI zurückgeben."""
    query = f"artist:{artist} track:{title}"
    try:
        res = sp.search(q=query, type="track", limit=1)
        items = res["tracks"]["items"]
        return items[0]["uri"] if items else None
    except (spotipy.SpotifyException, KeyError, IndexError):
        return None


def radio_queue(sp: spotipy.Spotify, seed_track_uri: str) -> list[str]:
    """Recommendations anhand eines Seed-Tracks als Radio-Queue."""
    track_id = seed_track_uri.split(":")[-1]
    try:
        recs = sp.recommendations(
            seed_tracks=[track_id], limit=config.RADIO_QUEUE_SIZE
        )
        return [t["uri"] for t in recs["tracks"] if t["uri"] != seed_track_uri]
    except spotipy.SpotifyException:
        return []

"""Spotify-Fortsetzung: Seed bestimmen, Radio-Queue bauen, Overrides."""
import re

import spotipy

import config


def artist_catalog(sp: spotipy.Spotify, seed_track_uri: str,
                   offset_start: int = 0) -> list[str]:
    """Weitere Tracks des Seed-Kuenstlers (Suche, seitenweise, ab Offset)."""
    try:
        t = sp.track(seed_track_uri)
        artist_name = t["artists"][0]["name"]
    except (spotipy.SpotifyException, KeyError, IndexError):
        return []
    uris = []
    for offset in range(offset_start, offset_start + 200, 10):
        try:
            res = sp.search(q=f"artist:{artist_name}", type="track",
                            limit=10, offset=offset)
        except spotipy.SpotifyException:
            break
        uris.extend(i["uri"] for i in res["tracks"]["items"])
        if res["tracks"].get("next") is None:
            break
    return uris


def split_override(track_name: str) -> tuple[str, str | None]:
    """Trennt einen Marker '//n' vom Tracknamen.

    Rueckgabe: (sauberer Name, Marker oder None).
    """
    match = re.search(config.OVERRIDE_MARKER_PATTERN, track_name)
    if match:
        marker = f"//{match.group(1)}"
        clean = track_name[: match.start()].strip()
        return clean, marker
    return track_name, None


def override_uri(marker: str) -> str | None:
    """Hartkodierter Spotify-Link fuer einen Marker, falls vorhanden."""
    return config.OVERRIDES.get(marker)


def search_track(sp: spotipy.Spotify, artist: str, title: str) -> str | None:
    """Track bei Spotify suchen, Track-URI zurueckgeben.

    Nimmt bis zu 10 Kandidaten und waehlt den besten verfuegbaren
    Treffer (spielbar im eigenen Markt), statt blind den ersten.
    """
    # Ohne bekannten Kuenstler nur nach dem Titel suchen
    # (artist:'?' oder '' findet garantiert nichts).
    if not artist or artist in ("?", "unknown", "Unknown Artist"):
        query = f"track:{title}"
    else:
        query = f"artist:{artist} track:{title}"
    try:
        res = sp.search(q=query, type="track", limit=10)
        items = res["tracks"]["items"]
    except (spotipy.SpotifyException, KeyError, IndexError):
        return None
    if not items:
        return None
    # Bevorzugt: erster in DE verfuegbarer Treffer.
    for item in items:
        markets = item.get("available_markets") or []
        if "DE" in markets:
            return item["uri"]
    # Notfalls der erste Treffer overall.
    return items[0]["uri"]


def radio_queue(sp: spotipy.Spotify, seed_track_uris) -> list[str]:
    """Radio-Queue anhand von bis zu 5 Seed-Tracks.

    Akzeptiert einen einzelnen Seed (str/URI) oder eine Liste.
    1. Recommendations aus allen Seeds zusammen
       (versagt bei Apps im Dev-Mode mit 404).
    2. Fallback: Katalog des ersten Seed-Kuenstlers, nach Popularitaet
       sortiert (Suche ist auch im Dev-Mode erlaubt).
    """
    import logging
    log = logging.getLogger("cd-radio-win")
    if isinstance(seed_track_uris, str):
        seed_track_uris = [seed_track_uris]
    seed_uris = list(dict.fromkeys(seed_track_uris))[:5]
    if not seed_uris:
        return []
    seed_ids = [u.split(":")[-1] for u in seed_uris]
    tracks = []
    try:
        recs = sp.recommendations(
            seed_tracks=seed_ids,
            limit=config.RADIO_QUEUE_SIZE,
            market="from_token",
        )
        tracks = recs["tracks"]
    except spotipy.SpotifyException:
        tracks = []
    if tracks:
        return [t["uri"] for t in tracks if t["uri"] not in seed_uris]

    # Fallback: Kuenstler-Katalog des ersten Seeds per Suche.
    track_id = seed_ids[0]
    try:
        t = sp.track(track_id)
        artist_name = t["artists"][0]["name"]
        items = []
        # Dev-Mode-Apps: Such-Limit ist auf 10 begrenzt -> seitenweise lesen.
        for offset in range(0, 60, 10):
            res = sp.search(q=f"artist:{artist_name}", type="track",
                            limit=10, offset=offset)
            items.extend(res["tracks"]["items"])
            if res["tracks"].get("next") is None:
                break
        items.sort(key=lambda i: i.get("popularity", 0), reverse=True)
        queue = [i["uri"] for i in items if i["uri"] not in seed_uris]
        log.info("Radio-Queue aus dem Katalog von '%s' (%d Tracks).",
                 artist_name, len(queue))
        return queue[:config.RADIO_QUEUE_SIZE]
    except (spotipy.SpotifyException, KeyError, IndexError) as e:
        log.warning("Katalog-Fallback fehlgeschlagen: %s", e)
        return []

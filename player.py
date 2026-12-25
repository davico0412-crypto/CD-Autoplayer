"""Linux-Version: Wiedergabe per aplay (ALSA), Spotify per Web-API gegen librespot."""
import logging
import subprocess
import time

import spotipy
from spotipy.oauth2 import SpotifyOAuth

import config

log = logging.getLogger("cd-radio")

# Track-Nummer (1-basiert), der zuletzt gestartet wurde. None = unbekannt.
LAST_TRACK = None


def make_spotify_client() -> spotipy.Spotify:
    auth = SpotifyOAuth(
        client_id=config.SPOTIPY_CLIENT_ID,
        client_secret=config.SPOTIPY_CLIENT_SECRET,
        redirect_uri=config.SPOTIFY_REDIRECT_URI,
        scope=config.SPOTIFY_SCOPES,
    )
    return spotipy.Spotify(auth_manager=auth)


def play_local(wav_path: str, stop_event=None, skip_event=None) -> bool:
    """WAV per ALSA abspielen, blockiert bis Trackende, Stop oder Skip.

    Rueckgabe: True = zu Ende gespielt ODER uebersprungen (skip_event),
    False = per stop_event abgebrochen.
    """
    proc = subprocess.Popen(
        ["aplay", "-q", "-D", config.ALSA_DEVICE, wav_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        while proc.poll() is None:
            if skip_event is not None and skip_event.is_set():
                proc.terminate()
                return True
            if stop_event is not None and stop_event.is_set():
                proc.terminate()
                return False
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        return True
    finally:
        if proc.poll() is None:
            proc.terminate()


def find_librespot_device(sp: spotipy.Spotify, retries: int = 30) -> str | None:
    """Auf das Geraet warten, bis es in Spotify Connect auftaucht."""
    seen_names = set()
    for attempt in range(retries):
        try:
            devices = sp.devices().get("devices", [])
            for d in devices:
                name = d.get("name")
                seen_names.add(str(name))
                if name == config.LIBRESPOT_DEVICE_NAME:
                    return d["id"]
        except spotipy.SpotifyException:
            pass
        if attempt == 9 and seen_names:  # nach ~10 s einmal die Namen melden
            log.info("Verfuegbare Spotify-Geraete: %s",
                     ", ".join(sorted(seen_names)))
        time.sleep(1)
    if seen_names:
        log.warning("Geraet '%s' nicht gefunden. Gefunden: %s",
                    config.LIBRESPOT_DEVICE_NAME, ", ".join(sorted(seen_names)))
    return None


def play_spotify(sp: spotipy.Spotify, device_id: str, uri: str,
                 queue: list | None = None):
    """Track oder Playlist starten; queue (Track-URIs) wird angehaengt."""
    if uri.startswith("spotify:playlist:"):
        sp.start_playback(device_id=device_id, context_uri=uri)
    else:
        sp.start_playback(device_id=device_id, uris=[uri])
    if queue:
        for u in queue:
            try:
                sp.add_to_queue(u, device_id=device_id)
            except spotipy.SpotifyException:
                pass


def play_radio(sp: spotipy.Spotify, device_id: str, seed_uri: str,
               queue: list) -> bool:
    """Radio starten: nur aehnliche Tracks, nie der Seed selbst.

    Startet den ersten aehnlichen Track und haengt den Rest an.
    Leere Queue oder fehlgeschlagener Start -> False, der Aufrufer
    (main) probiert dann den naechsten Seed.
    """
    if not queue:
        return False
    try:
        sp.start_playback(device_id=device_id, uris=[queue[0]])
    except spotipy.SpotifyException:
        return False
    for u in queue[1:]:
        try:
            sp.add_to_queue(u, device_id=device_id)
        except spotipy.SpotifyException:
            pass
    return True


def pause(sp: spotipy.Spotify):
    try:
        sp.pause_playback()
    except spotipy.SpotifyException:
        pass

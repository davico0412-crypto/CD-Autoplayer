"""Wiedergabe: lokal per aplay, Spotify per Web-API gegen librespot."""
import subprocess
import time

import spotipy
from spotipy.oauth2 import SpotifyOAuth

import config


def make_spotify_client() -> spotipy.Spotify:
    auth = SpotifyOAuth(
        client_id=config.SPOTIPY_CLIENT_ID,
        client_secret=config.SPOTIPY_CLIENT_SECRET,
        redirect_uri=config.SPOTIFY_REDIRECT_URI,
        scope=config.SPOTIFY_SCOPES,
    )
    return spotipy.Spotify(auth_manager=auth)


def play_local(wav_path: str, stop_event=None):
    """WAV-Datei per ALSA abspielen, blockiert bis Trackende."""
    proc = subprocess.Popen(
        ["aplay", "-D", config.ALSA_DEVICE, wav_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        while proc.poll() is None:
            if stop_event is not None and stop_event.is_set():
                proc.terminate()
                break
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
    finally:
        if proc.poll() is None:
            proc.terminate()


def find_librespot_device(sp: spotipy.Spotify, retries: int = 30) -> str | None:
    """Auf das librespot-Gerät warten, bis es in Connect auftaucht."""
    for _ in range(retries):
        devices = sp.devices().get("devices", [])
        for d in devices:
            if d.get("name") == config.LIBRESPOT_DEVICE_NAME:
                return d["id"]
        time.sleep(1)
    return None


def play_spotify(sp: spotipy.Spotify, device_id: str, uri: str, queue: list | None = None):
    """Track oder Playlist starten; queue (Track-URIs) wird angehängt."""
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


def pause(sp: spotipy.Spotify):
    try:
        sp.pause_playback()
    except spotipy.SpotifyException:
        pass

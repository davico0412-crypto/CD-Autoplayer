"""Zentrale Einstellungen für das CD-Radio-Projekt."""
import os

# CD-Laufwerk (Blockgerät). Auf dem Pi meist /dev/sr0 oder /dev/cdrom.
CD_DEVICE = "/dev/cdrom"
# Disc-ID-Laufwerksnummer für discid (0 = Default-Laufwerk).
DISCID_DRIVE = None

# Arbeitsverzeichnis für gerippte Tracks.
WORKDIR = "/tmp/cd-radio"

# ALSA-Ausgabegerät für lokale CD-Wiedergabe.
ALSA_DEVICE = "plughw:1,0"

# Name des librespot-Geräts, wie es in Spotify Connect erscheint.
LIBRESPOT_DEVICE_NAME = "CD-Radio Pi"

# Spotify-Credentials (aus der Developer Console).
SPOTIPY_CLIENT_ID = os.environ["SPOTIPY_CLIENT_ID"]
SPOTIPY_CLIENT_SECRET = os.environ["SPOTIPY_CLIENT_SECRET"]
SPOTIFY_REDIRECT_URI = "http://127.0.0.1:8888/callback"
SPOTIFY_SCOPES = (
    "user-modify-playback-state "
    "user-read-playback-state "
    "user-read-currently-playing"
)

# Marker-Syntax im Tracknamen: "//1", "//2", ... zeigt auf einen
# festen Spotify-Link, der statt des Radio-Algorithmus abgespielt wird.
OVERRIDE_MARKER_PATTERN = r"//(\d+)"

# Hart kodierte Spotify-Links pro Marker.
OVERRIDES = {
    "//1": "spotify:track:0VjIjW4GlmUBY7mU8d0m0Z",
    "//2": "spotify:playlist:37i9dQZF1DXcBWIGzeRPWS",
}

# Wenn weder MusicBrainz noch Shazam ein Ergebnis liefern.
DEFAULT_SEED = "Pink Floyd Wish You Were Here"

# Anzahl der Radio-Tracks, die vorab in die Queue gelegt werden.
RADIO_QUEUE_SIZE = 50

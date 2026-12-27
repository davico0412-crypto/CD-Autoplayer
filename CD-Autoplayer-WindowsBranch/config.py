"""Zentrale Einstellungen, Windows-Version."""
import os

# CD-Laufwerksbuchstabe (mit Doppelpunkt).
CD_DRIVE = "G:"

# Name des Geraets, wie es in Spotify Connect erscheint.
# Die Web-API meldet den Namen ggf. anders als die App (hier: PC-Name).
LIBRESPOT_DEVICE_NAME = "DESKTOP-22SNQO7"

# Spotify-Credentials (aus der Developer Console).
SPOTIPY_CLIENT_ID = os.environ.get("SPOTIPY_CLIENT_ID", "2c700add20414202b2b287557ee5233d")
SPOTIPY_CLIENT_SECRET = os.environ.get("SPOTIPY_CLIENT_SECRET", "48cc4053afd54dc5a0003091dcda3d31")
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

# Shazam-Sample: Laenge und Wartezeit nach Trackbeginn.
SHAZAM_SECONDS = 15
SHAZAM_WARMUP = 5

# Shazam-Fallback: Nur im Notfall (kein Name funktioniert) UND nur wenn
# hier True steht. Aus: kein Loopback-Recording waehrend der CD.
# Achtung: Loopback-Geraet muss erst repariert/getestet werden
# ("Kein oeffnbares Loopback-Geraet gefunden" im Log).
SHAZAM_ENABLED = False

# Sample-Rate der WASAPI-Loopback-Aufnahme.
LOOPBACK_RATE = 48000

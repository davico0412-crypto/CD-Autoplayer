"""Zentrale Einstellungen, Linux-Version."""
import os

# CD-Laufwerk (Blockgeraet). Auf dem Pi meist /dev/sr0 oder /dev/cdrom.
CD_DEVICE = "/dev/cdrom"
# Disc-ID-Laufwerksnummer fuer discid (None = Default-Laufwerk).
DISCID_DRIVE = None

# Arbeitsverzeichnis fuer gerippte Tracks.
WORKDIR = "/tmp/cd-radio"

# ALSA-Ausgabegeraet fuer lokale CD-Wiedergabe ("default" = Systemdefault).
ALSA_DEVICE = "default"

# Name des Geraets, wie es in Spotify Connect erscheint (librespot --name).
LIBRESPOT_DEVICE_NAME = "CD-Radio Pi"

# Spotify-Credentials (aus der Developer Console). Koennen per
# Umgebungsvariablen SPOTIPY_CLIENT_ID / SPOTIPY_CLIENT_SECRET
# ueberschrieben werden.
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

# Shazam-Fallback: Sample-Laenge und Wartezeit nach Trackbeginn.
SHAZAM_SECONDS = 15
SHAZAM_WARMUP = 5

# Shazam nur im Notfall (kein Kuenstler bzw. Tracknamen fehlen).
# Auf Linux wird der gerippte Track erkannt, kein Loopback noetig.
SHAZAM_ENABLED = True

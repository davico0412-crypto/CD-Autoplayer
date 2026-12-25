"""Audio-CD erkennen: TOC -> MusicBrainz, plus Rippen der Tracks."""
import os
import subprocess
from dataclasses import dataclass

import discid
import musicbrainzngs

import config

musicbrainzngs.set_useragent("cd-radio", "1.0", "pi@localhost")


@dataclass
class DiscInfo:
    album: str
    artist: str
    tracks: list  # list[str], Tracknamen in CD-Reihenfolge


def has_disc() -> bool:
    """True, wenn ein Datenträger im Laufwerk liegt."""
    try:
        with open(config.CD_DEVICE, "rb"):
            return True
    except OSError:
        return False


def eject():
    subprocess.run(["eject", config.CD_DEVICE], check=False)


def read_disc() -> DiscInfo | None:
    """TOC lesen und bei MusicBrainz nachschlagen. None bei keinem Treffer."""
    try:
        disc = discid.read(config.DISCID_DRIVE)
    except discid.DiscError:
        return None

    try:
        result = musicbrainzngs.get_releases_by_discid(
            disc.id, includes=["recordings", "artist-credits"]
        )
    except musicbrainzngs.ResponseError:
        return None

    try:
        medium = result["disc"]["release-list"][0]["medium-list"][0]
        artist = result["disc"]["release-list"][0]["artist-credit-phrase"]
        album = result["disc"]["release-list"][0]["title"]
    except (KeyError, IndexError):
        return None

    tracks = []
    for t in medium["track-list"]:
        rec = t.get("recording", {})
        title = rec.get("title") or t.get("title", "")
        tracks.append(title)

    if not tracks:
        return None
    return DiscInfo(album=album, artist=artist, tracks=tracks)


def rip_track(n: int, stop_event=None) -> str | None:
    """Track n (1-basiert) als WAV rippen. Pfad zurückgeben."""
    os.makedirs(config.WORKDIR, exist_ok=True)
    path = os.path.join(config.WORKDIR, f"track{n:02d}.wav")
    cmd = ["cdparanoia", "-d", config.CD_DEVICE, "-w", str(n), path]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while proc.poll() is None:
            if stop_event is not None and stop_event.is_set():
                proc.terminate()
                return None
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
    finally:
        if proc.poll() is None:
            proc.terminate()
    if proc.returncode != 0:
        return None
    return path

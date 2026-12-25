"""Linux-Version: Disc erkennen (discid + MusicBrainz), Tracks rippen (cdparanoia)."""
import logging
import os
import subprocess
from dataclasses import dataclass

import discid
import musicbrainzngs

import config

musicbrainzngs.set_useragent("cd-radio", "1.0", "pi@localhost")

log = logging.getLogger("cd-radio")


@dataclass
class DiscInfo:
    album: str
    artist: str
    tracks: list  # list[str], Tracknamen in CD-Reihenfolge


def has_disc() -> bool:
    """True, wenn ein Datentraeger im Laufwerk liegt."""
    try:
        with open(config.CD_DEVICE, "rb"):
            return True
    except OSError:
        return False


def eject():
    subprocess.run(["eject", config.CD_DEVICE], check=False)


def toc_track_count() -> int:
    """Track-Anzahl der Audio-CD per discid (TOC). 0 bei keinem Treffer."""
    try:
        disc = discid.read(config.DISCID_DRIVE)
        return disc.last_track
    except Exception:
        return 0


def wait_for_disc(stop_event, poll_seconds: float = 2.0) -> int:
    """Warten, bis eine Audio-CD liegt. Rueckgabe: Track-Anzahl, 0 bei Stop.

    Meldet periodisch, wenn ein Medium liegt, aber keine Audio-Tracks
    lesbar sind (Daten-Disc oder Geraeteproblem).
    """
    polls = 0
    toc_polls = 0  # Polls seit Medium erkannt
    while not stop_event.is_set():
        polls += 1
        if not has_disc():
            toc_polls = 0
            if polls == 1 or polls % 15 == 0:  # ~alle 30 s einmal melden
                log.info("Kein Medium in Laufwerk %s.", config.CD_DEVICE)
            stop_event.wait(poll_seconds)
            continue

        toc_polls += 1
        if toc_polls == 1:
            log.info("Medium erkannt in Laufwerk %s, warte auf TOC ...",
                     config.CD_DEVICE)

        count = toc_track_count()
        if count > 0:
            log.info("Disc erkannt: %d Tracks in Laufwerk %s.",
                     count, config.CD_DEVICE)
            return count
        if toc_polls >= 15:  # ~30 s nach Einlegen immer noch keine Tracks
            log.warning(
                "Medium in Laufwerk %s bleibt ohne Audio-Tracks. "
                "Entweder Daten-Disc oder das Laufwerk liest die CD nicht.",
                config.CD_DEVICE,
            )
            toc_polls = 0
        stop_event.wait(poll_seconds)
    return 0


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
    """Track n (1-basiert) als WAV rippen. Pfad zurueckgeben."""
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

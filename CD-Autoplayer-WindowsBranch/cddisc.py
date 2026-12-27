"""Windows-Version: Disc erkennen (discid + MusicBrainz, WMP als Datenquelle)."""
import time

try:
    import discid
    import musicbrainzngs
    musicbrainzngs.set_useragent("cd-radio-win", "1.0", "test@localhost")
except (ImportError, OSError, FileNotFoundError):
    # Ohne libdiscid-DLL laeuft das Skript im WMP/Shazam-Modus weiter.
    discid = None
    musicbrainzngs = None

import config


def read_disc() -> dict | None:
    """TOC lesen und bei MusicBrainz nachschlagen.

    Rueckgabe {'album', 'artist', 'tracks'} oder None.
    """
    if discid is None:
        return None
    try:
        disc = discid.read(config.CD_DRIVE)
    except Exception:
        return None

    try:
        result = musicbrainzngs.get_releases_by_discid(
            disc.id, includes=["recordings", "artist-credits"]
        )
    except musicbrainzngs.ResponseError:
        return None

    try:
        release = result["disc"]["release-list"][0]
        medium = release["medium-list"][0]
        artist = release["artist-credit-phrase"]
        album = release["title"]
    except (KeyError, IndexError):
        return None

    tracks = []
    for t in medium["track-list"]:
        rec = t.get("recording", {})
        title = rec.get("title") or t.get("title", "")
        tracks.append(title)

    if not tracks:
        return None
    return {"album": album, "artist": artist, "tracks": tracks}


def wait_for_disc(wmp, poll_seconds: float = 2.0) -> object | None:
    """Warten, bis im Laufwerk eine Audio-CD liegt. WMP-Laufwerk-Objekt zurueckgeben."""
    import logging
    log = logging.getLogger("cd-radio-win")
    polls = 0
    toc_polls = 0  # Polls seit Medium erkannt
    while True:
        polls += 1
        rom = get_cdrom(wmp)
        if rom is None:
            if polls == 1 or polls % 15 == 0:  # ~alle 30 s einmal melden
                drives = list_drive_letters(wmp)
                if drives:
                    log.warning(
                        "Laufwerk %s nicht gefunden. Gefunden: %s",
                        config.CD_DRIVE, ", ".join(drives),
                    )
                else:
                    log.warning(
                        "WMP meldet gar kein CD-Laufwerk (cdromCollection leer).",
                    )
            time.sleep(poll_seconds)
            continue

        media = media_loaded()
        if media is None:
            # WMI nicht verfuegbar: alter Zustand via Playlist raten.
            media = toc_polls_hint(wmp)

        if not media:
            toc_polls = 0
            if polls == 1 or polls % 15 == 0:
                log.info("Kein Medium in Laufwerk %s.", config.CD_DRIVE)
            time.sleep(poll_seconds)
            continue

        # Medium liegt drin: warten, bis WMP die Audio-Tracks liest.
        toc_polls += 1
        if toc_polls == 1:
            log.info("Medium erkannt in Laufwerk %s, warte auf TOC (WMP) ...",
                     config.CD_DRIVE)

        # Track-Anzahl: erst per MCI fragen (zuverlaessig), dann WMP.
        count = mci_track_count()
        if count <= 0:
            try:
                count = rom.Playlist.count
            except Exception:
                count = 0

        if count > 0:
            log.info("Disc erkannt: %d Tracks in Laufwerk %s.",
                     count, config.CD_DRIVE)
            return rom
        if toc_polls >= 15:  # ~30 s nach Einlegen immer noch keine Tracks
            log.warning(
                "Medium in Laufwerk %s bleibt ohne Audio-Tracks. "
                "Entweder Daten-Disc oder das Laufwerk liest die CD nicht.",
                config.CD_DRIVE,
            )
            toc_polls = 0
        time.sleep(poll_seconds)


def mci_track_count() -> int:
    """Track-Anzahl der Audio-CD per MCI (cdaudio). 0 bei keinem Treffer."""
    import ctypes

    def mci(cmd: str) -> tuple:
        buf = ctypes.create_unicode_buffer(512)
        err = ctypes.windll.winmm.mciSendStringW(cmd, buf, 510, 0)
        return err, buf.value

    mci("close cdrradio_det")
    err, _ = mci(f"open {config.CD_DRIVE} type cdaudio shareable alias cdrradio_det")
    if err != 0:
        return 0
    err, ans = mci("status cdrradio_det number of tracks")
    mci("close cdrradio_det")
    if err != 0:
        return 0
    try:
        return int((ans or "").strip() or 0)
    except ValueError:
        return 0


def toc_polls_hint(wmp) -> bool:
    """WMP-Playlist hat Tracks -> Medium liegt drin (Fallback ohne WMI)."""
    rom = get_cdrom(wmp)
    if rom is None:
        return False
    try:
        return rom.Playlist.count > 0
    except Exception:
        return False


def media_loaded() -> bool | None:
    """True/False, ob ein Medium im Laufwerk liegt (Windows-WMI).

    None, wenn WMI nicht erreichbar ist. Fragt Win32_CDROMDrive.MediaLoaded
    ab, unabhaengig davon, ob WMP die Disc schon eingelesen hat.
    """
    try:
        import win32com.client
        wmi = win32com.client.GetObject("winmgmts:\\\\.\\root\\cimv2")
        query = "SELECT MediaLoaded, Drive FROM Win32_CDROMDrive"
        for d in wmi.ExecQuery(query):
            drive = (str(d.Drive) or "").upper().rstrip("\\")
            if drive == config.CD_DRIVE.upper():
                return bool(d.MediaLoaded)
        return None
    except Exception:
        return None


def list_drive_letters(wmp) -> list:
    """Alle Laufwerksbuchstaben aus der WMP-CDROM-Liste."""
    out = []
    try:
        collection = wmp.cdromCollection
        for i in range(collection.count):
            try:
                out.append(collection.Item(i).driveSpecifier)
            except Exception:
                pass
    except Exception:
        pass
    return out


def get_cdrom(wmp):
    """WMP-CD-Laufwerk-Objekt fuer den konfigurierten Laufwerksbuchstaben."""
    collection = wmp.cdromCollection
    try:
        count = collection.count
    except Exception:
        return None
    for i in range(count):
        rom = collection.Item(i)
        try:
            if rom.driveSpecifier.upper() == config.CD_DRIVE.upper():
                return rom
        except Exception:
            continue
    return None


def wmp_track_names(rom) -> list:
    """Tracknamen aus der WMP-Wiedergabeliste der CD (Microsoft-DB)."""
    names = []
    try:
        playlist = rom.Playlist
        for i in range(playlist.count):
            media = playlist.Item(i)
            names.append(media.name or "")
    except Exception:
        pass
    return names

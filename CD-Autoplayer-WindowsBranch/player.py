"""Windows-Version: Wiedergabe per Windows Media Player (COM), Spotify per Web-API."""
import time

import spotipy
from spotipy.oauth2 import SpotifyOAuth

import config

# Track-Nummer (1-basiert), der zuletzt per MCI lief. None = unbekannt.
LAST_TRACK = None


def make_spotify_client() -> spotipy.Spotify:
    auth = SpotifyOAuth(
        client_id=config.SPOTIPY_CLIENT_ID,
        client_secret=config.SPOTIPY_CLIENT_SECRET,
        redirect_uri=config.SPOTIFY_REDIRECT_URI,
        scope=config.SPOTIFY_SCOPES,
    )
    return spotipy.Spotify(auth_manager=auth)


def play_cd(wmp, rom, stop_event=None, skip_event=None) -> bool:
    """Ganze CD abspielen. Blockiert bis Ende, Stop oder Skip.

    skip_event: gesetzt -> Wiedergabe abbrechen (Sofortwechsel zu Spotify).
    Der laufende Track steht danach in player.LAST_TRACK (wenn per MCI).
    """
    global LAST_TRACK
    LAST_TRACK = None
    import logging
    log = logging.getLogger("cd-radio-win")

    # Standardweg ist MCI (zuverlaessig). WMP nur noch als Fallback.
    if play_cd_mci(stop_event, skip_event):
        return True
    log.warning("play_cd: MCI fehlgeschlagen, versuche WMP.")

    try:
        playlist = rom.Playlist
        count = playlist.count
    except Exception:
        playlist = None
        count = 0

    # WMP-Fallback: braucht die Playlist. Ohne Playlist kein Fallback.
    if playlist is None or count == 0:
        log.warning("play_cd: WMP-Playlist leer, kein Fallback moeglich.")
        return False

    # Rom.Play() ist der vorgesehene Weg fuer CD-Wiedergabe (IWMPCdrom.Play).
    # controls.play() mit einer CD-Playlist bleibt oft im Zustand "ready" haengen.
    started_play = False
    try:
        rom.Play()
        started_play = True
    except Exception as e:
        log.info("play_cd: rom.Play() nicht moeglich (%s), versuche controls.", e)
        try:
            wmp.currentPlaylist = playlist
            wmp.controls.playItem(playlist.Item(0))
            started_play = True
        except Exception as e2:
            log.warning("play_cd: Start fehlgeschlagen: %s", e2)
            return False

    # play() ist asynchron: erst bis zu 10 s auf den Start warten.
    # playState: 1=stopped, 2=paused, 3=playing, 8=mediaEnded, 10=ready
    started = False
    for _ in range(20):
        state = wmp.playState
        if state == 3:
            started = True
            break
        if state == 2:  # pausiert? -> erneut starten
            wmp.controls.play()
        time.sleep(0.5)
    if not started:
        log.warning(
            "play_cd: Wiedergabe startet nicht (playState=%s). Versuche MCI.",
            wmp.playState,
        )
        try:
            wmp.controls.stop()
        except Exception:
            pass
        return play_cd_mci(stop_event, skip_event)
    log.info("CD-Wiedergabe laeuft.")

    # Erst jetzt auf das Ende pruefen.
    while not (stop_event is not None and stop_event.is_set()):
        if skip_event is not None and skip_event.is_set():
            log.info("Skip: CD laeuft weiter, bis Spotify startet.")
            return True
        state = wmp.playState
        if state in (1, 8, 10, 11):
            # Sicherstellen, dass wirklich Schluss ist (kurz abwarten).
            time.sleep(0.5)
            if wmp.playState in (1, 8, 10, 11):
                break
        time.sleep(1)
    return True


def _mci(cmd: str) -> tuple[int, str]:
    """MCI-Befehl an winmm senden, (Fehlercode, Antwort) zurueckgeben."""
    import ctypes
    buf = ctypes.create_unicode_buffer(512)
    err = ctypes.windll.winmm.mciSendStringW(cmd, buf, 510, 0)
    return err, buf.value


def play_cd_mci(stop_event=None, skip_event=None) -> bool:
    """Ganze CD per MCI (cdaudio) abspielen. Blockiert bis Ende oder Stop."""
    global LAST_TRACK
    import logging
    log = logging.getLogger("cd-radio-win")

    # Alte MCI-Session sauber schliessen, falls vorhanden.
    _mci("close cdrradio")

    # shareable: WMP kann das cdaudio-Geraet noch offen halten
    # (Fehler 291), shareable erlaubt das parallele Oeffnen.
    err, _ = _mci(f"open {config.CD_DRIVE} type cdaudio shareable alias cdrradio")
    if err != 0:
        log.warning("MCI: Laufwerk %s nicht oeffnbar (Fehler %d).",
                    config.CD_DRIVE, err)
        return False
    _mci("set cdrradio time format tmsf")  # Position mit Track-Nummer
    err, _ = _mci("play cdrradio")
    if err != 0:
        log.warning("MCI: Wiedergabe startet nicht (Fehler %d).", err)
        _mci("close cdrradio")
        return False
    log.info("CD-Wiedergabe laeuft (MCI).")

    while not (stop_event is not None and stop_event.is_set()):
        # Aktuellen Track merken (fuer Skip-Seed).
        _, pos = _mci("status cdrradio position")
        try:
            LAST_TRACK = int(pos.split(":")[0])
        except (ValueError, IndexError):
            pass

        if skip_event is not None and skip_event.is_set():
            # Skip: CD laeuft weiter, bis Spotify wirklich startet.
            # Gestoppt wird spaeter per player.stop_cd().
            log.info("Skip: CD laeuft weiter, bis Spotify startet (Track %d).",
                     LAST_TRACK or 0)
            return True

        err, mode = _mci("status cdrradio mode")
        if err == 0 and mode.strip().lower() == "stopped":
            # Sicherstellen, dass wirklich Schluss ist (kurz abwarten).
            time.sleep(0.5)
            _, mode2 = _mci("status cdrradio mode")
            if mode2.strip().lower() == "stopped":
                break
        time.sleep(1)
    _mci("close cdrradio")
    return True


def stop_cd() -> None:
    """Laufende CD-Wiedergabe stoppen (MCI und WMP, fehlertolerant)."""
    _mci("stop cdrradio")
    _mci("close cdrradio")


def play_track(wmp, playlist, index: int) -> bool:
    """Einzelnen Track der CD-Wiedergabeliste abspielen (blockierend)."""
    try:
        media = playlist.Item(index)
        wmp.controls.playItem(media)
    except Exception:
        return False
    time.sleep(1)
    while wmp.playState == 3:
        time.sleep(0.5)
    return True


def stop(wmp):
    try:
        wmp.controls.stop()
    except Exception:
        pass


def eject(rom):
    try:
        rom.eject()
    except Exception:
        pass


def find_librespot_device(sp: spotipy.Spotify, retries: int = 30) -> str | None:
    """Auf das Geraet warten, bis es in Spotify Connect auftaucht."""
    import logging
    log = logging.getLogger("cd-radio-win")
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
            log.info("Verfuegbare Spotify-Geraete: %s", ", ".join(sorted(seen_names)))
        time.sleep(1)
    if seen_names:
        log.warning("Geraet '%s' nicht gefunden. Gefunden: %s",
                    config.LIBRESPOT_DEVICE_NAME, ", ".join(sorted(seen_names)))
    return None


def play_spotify(sp: spotipy.Spotify, device_id: str, uri: str, queue: list | None = None):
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


def play_radio(sp: spotipy.Spotify, device_id: str, seed_uri: str, queue: list) -> bool:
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

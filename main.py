"""Linux-Version: CD einlegen -> Rippen/aplay -> Spotify-Radio weiterlaufen.

Gespielte Tracks landen in seed_history.json (max. 5 Eintraege):
Ist die Liste voll, ersetzt jeder neue Track einen zufaelligen
Eintrag. Das Radio startet aus allen gespeicherten Seeds zusammen.
"""
import logging
import select
import sys
import termios
import threading
import time
import tty

import cddisc
import config
import player
import radio
import seed_history
import shazam_fallback

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("cd-radio")


def start_skip_listener(skip_event) -> None:
    """Tasten-Listener: Taste S oder Enter setzt skip_event (Sofortwechsel)."""
    def listener():
        try:
            fd = sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            tty.setcbreak(fd)
        except Exception:
            return  # kein Terminal (z. B. systemd-Service): kein Skip.
        try:
            while not skip_event.is_set():
                if select.select([sys.stdin], [], [], 0.1)[0]:
                    ch = sys.stdin.read(1)
                    if ch.lower() == "s" or ch in ("\r", "\n"):
                        skip_event.set()
                        return
        finally:
            try:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
            except Exception:
                pass

    threading.Thread(target=listener, daemon=True).start()


def start_spotify(seed, history) -> tuple:
    """Seed bei Spotify suchen, Radio starten.

    Die Radio-Queue wird aus allen Eintraegen der Seed-Historie
    (max. 5) gebaut, nicht nur aus dem aktuellen Seed-Track.
    Rueckgabe: (gestartet, Kontext). Kontext enthaelt sp,
    device_id und den Auffuell-Pool fuer die laufende Queue.
    """
    s_artist, s_title = seed
    clean_title, marker = radio.split_override(s_title)
    sp = player.make_spotify_client()
    device_id = player.find_librespot_device(sp)
    if device_id is None:
        log.error("Geraet '%s' nicht gefunden. librespot starten!",
                  config.LIBRESPOT_DEVICE_NAME)
        return False, None
    if marker:
        uri = radio.override_uri(marker)
        if uri:
            log.info("Override %s -> %s", marker, uri)
            player.play_spotify(sp, device_id, uri)
            return True, {"sp": sp, "device_id": device_id, "pool": []}
        log.warning("Marker %s hat keinen Override-Eintrag.", marker)
    track_uri = radio.search_track(sp, s_artist, clean_title)
    if track_uri is None:
        return False, None
    # Seeds: aktueller Track + Seed-Historie (zusammen max. 5).
    seed_uris = [track_uri]
    for u in seed_history.to_seed_uris(sp, history, radio.search_track):
        if u not in seed_uris:
            seed_uris.append(u)
        if len(seed_uris) >= 5:
            break
    queue = radio.radio_queue(sp, seed_uris)
    log.info("Radio: %d Seeds, %d aehnliche Tracks in der Queue.",
             len(seed_uris), len(queue))
    # Aehnliche Songs statt des erkannten Songs selbst spielen.
    if not player.play_radio(sp, device_id, track_uri, queue):
        log.warning("Spotify-Start fehlgeschlagen (Seed nicht verfuegbar?).")
        return False, None
    seed_history.add(history, s_artist, clean_title or s_title)
    # Pool zum Nachfuellen, wenn die Queue leerzulaufen droht.
    # Bereits eingeplante und gespielte Tracks merken,
    # damit sich beim Nachfuellen nichts wiederholt.
    seen = set(queue) | {track_uri}
    pool = [u for u in radio.artist_catalog(sp, track_uri, offset_start=60)
            if u not in seen]
    return True, {"sp": sp, "device_id": device_id, "pool": pool,
                  "seen": seen}


def main():
    stop_event = threading.Event()
    skip_event = threading.Event()
    history = seed_history.load()
    log.info("Seed-Historie beim Start: %d Eintraege.", len(history))

    try:
        while not stop_event.is_set():
            log.info("Warte auf Audio-CD in Laufwerk %s ...", config.CD_DEVICE)
            track_count = cddisc.wait_for_disc(stop_event)
            if track_count == 0 or stop_event.is_set():
                break
            log.info("Audio-CD mit %d Tracks erkannt.", track_count)

            # Namen bevorzugt aus MusicBrainz.
            info = cddisc.read_disc()
            if info:
                artist = info.artist
                track_names = info.tracks
                log.info("MusicBrainz: %s - %s", artist, info.album)
            else:
                artist = ""
                track_names = []
                log.info("MusicBrainz ohne Treffer.")

            # Track-Namen auf bekannte Track-Anzahl auffuellen
            # (MusicBrainz kennt evtl. weniger Tracks als die TOC).
            if len(track_names) < track_count:
                track_names = track_names + [""] * (track_count - len(track_names))

            # Shazam-Backup im Hintergrund, sobald ein Track gerippt ist.
            # Nur wenn es etwas beitragen kann: kein Kuenstler oder
            # keine Tracknamen. Erkennt nacheinander mehrere Tracks.
            shazam_holder = {"result": None}
            shazam_active = False
            shazam_needed = (config.SHAZAM_ENABLED
                             and (not artist
                                  or any(not n for n in track_names)))

            log.info("Spiele CD ab ... (Taste S = sofort zu Spotify wechseln)")
            skip_event.clear()
            player.LAST_TRACK = None
            start_skip_listener(skip_event)

            last_wav = None
            for n in range(1, track_count + 1):
                if stop_event.is_set():
                    break
                path = cddisc.rip_track(n, stop_event)
                if path is None:
                    log.warning("Track %d nicht rippbar, ueberspringe.", n)
                    continue
                last_wav = path

                # Shazam im Hintergrund auf den frisch gerippten Track.
                if (shazam_needed and not shazam_active
                        and shazam_holder["result"] is None):
                    shazam_fallback.start_recognition_thread(path)
                    shazam_active = True

                player.LAST_TRACK = n
                if not player.play_local(path, stop_event, skip_event):
                    break
                # Gespielter Track in die Seed-Historie einpflegen
                # (bis 5 anhaengen, danach zufaellig ersetzen).
                if 0 <= n - 1 < len(track_names) and track_names[n - 1]:
                    seed_history.add(history, artist or "?",
                                     track_names[n - 1])
                    log.info("Seed-Historie: %d Eintraege.", len(history))
                if skip_event.is_set():
                    log.info("Skip bei Track %d.", n)
                    break

            if stop_event.is_set():
                break
            if last_wav is None:
                log.warning("Kein Track abspielbar. Disc wird ausgeworfen.")
                cddisc.eject()
                continue

            # Seed bestimmen: letzter Track (bei Skip: der laufende).
            if skip_event.is_set() and player.LAST_TRACK:
                idx = player.LAST_TRACK - 1
            else:
                idx = len(track_names) - 1
            seed = None
            if 0 <= idx < len(track_names) and track_names[idx]:
                log.info("Seed-Track: %s", track_names[idx])
                seed = (artist or "?", track_names[idx])

            started, ctx = (False, None)
            if seed:
                started, ctx = start_spotify(seed, history)

            # Name hat nicht funktioniert -> Shazam. Die Ripps liegen
            # vor, die Erkennung kann also sofort ein Ergebnis haben.
            if not started and shazam_holder["result"]:
                log.info("Shazam: %s - %s",
                         shazam_holder["result"][0],
                         shazam_holder["result"][1])
                seed_history.add(history, shazam_holder["result"][0],
                                 shazam_holder["result"][1])
                started, ctx = start_spotify(shazam_holder["result"], history)
            if not started and last_wav and not shazam_holder["result"]:
                log.info("Name-Seed ohne Erfolg, Shazam auf letztem Track ...")
                found = shazam_fallback.recognize(last_wav)
                if found:
                    log.info("Shazam: %s - %s", found[0], found[1])
                    seed_history.add(history, found[0], found[1])
                    started, ctx = start_spotify(found, history)

            # Letzte Instanz: Default-Seed.
            if not started:
                log.warning("Nutze Default-Seed.")
                d_artist, d_title = config.DEFAULT_SEED.rsplit(" ", 1)
                started, ctx = start_spotify((d_artist, d_title), history)

            if not started:
                log.error("Spotify-Start nicht moeglich. Disc wird ausgeworfen.")
                cddisc.eject()
                continue

            # Radio laeuft. Warten bis Stop. Die Queue wird dabei
            # automatisch aufgefuellt, bevor sie leerlaeuft.
            while not stop_event.is_set():
                stop_event.wait(20)
                try:
                    remaining = len(ctx["sp"].queue()["queue"])
                except Exception:
                    remaining = None
                if remaining is not None and remaining < 5:
                    refill = []
                    while ctx.get("pool") and len(refill) < 5:
                        uri = ctx["pool"].pop(0)
                        if uri in ctx["seen"]:
                            continue  # schon eingeplant oder gespielt
                        ctx["seen"].add(uri)
                        refill.append(uri)
                    for uri in refill:
                        try:
                            ctx["sp"].add_to_queue(uri,
                                                   device_id=ctx["device_id"])
                        except Exception:
                            pass
                    if refill:
                        log.info("Queue aufgefuellt (+%d).", len(refill))
            player.pause(ctx["sp"])
            break

    except KeyboardInterrupt:
        stop_event.set()
        log.info("Beendet.")


if __name__ == "__main__":
    main()

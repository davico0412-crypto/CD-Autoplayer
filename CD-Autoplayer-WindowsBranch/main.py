"""Windows-Version: CD einlegen -> WMP-Wiedergabe -> Spotify-Radio weiterlaufen.

Gespielte Tracks landen in seed_history.json (max. 5 Eintraege):
Ist die Liste voll, ersetzt jeder neue Track einen zufaelligen
Eintrag. Das Radio startet aus allen gespeicherten Seeds zusammen.
"""
import logging
import threading
import time

import win32com.client as win32

import cddisc
import config
import player
import radio
import seed_history
import shazam_fallback

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("cd-radio-win")


def start_skip_listener(skip_event) -> None:
    """Tasten-Listener: Taste S oder Enter setzt skip_event (Sofortwechsel)."""
    def listener():
        import msvcrt
        while not skip_event.is_set():
            try:
                if msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    if ch.lower() == "s" or ch in ("\r", "\n"):
                        skip_event.set()
                        return
            except Exception:
                return
            time.sleep(0.1)

    threading.Thread(target=listener, daemon=True).start()


def main():
    stop_event = threading.Event()
    skip_event = threading.Event()
    history = seed_history.load()
    log.info("Seed-Historie beim Start: %d Eintraege.", len(history))
    wmp = win32.Dispatch("WMPlayer.OCX.7")

    try:
        while not stop_event.is_set():
            log.info("Warte auf Audio-CD in Laufwerk %s ...", config.CD_DRIVE)
            rom = cddisc.wait_for_disc(wmp)
            if rom is None or stop_event.is_set():
                break

            try:
                playlist = rom.Playlist
                track_count = playlist.count
            except Exception:
                track_count = 0
            if track_count == 0:
                track_count = cddisc.mci_track_count()
            log.info("Audio-CD mit %d Tracks erkannt.", track_count)

            # Namen bevorzugt aus MusicBrainz, sonst WMP (Microsoft-DB).
            mb = cddisc.read_disc()
            if mb:
                artist = mb["artist"]
                track_names = mb["tracks"]
                log.info("MusicBrainz: %s - %s", artist, mb["album"])
            else:
                artist = ""
                track_names = cddisc.wmp_track_names(rom)
                log.info("MusicBrainz ohne Treffer, nutze %d WMP-Namen.", len(track_names))

            # Shazam-Backup im Hintergrund starten, sobald Ton da ist.
            # Nur wenn es etwas beitragen kann: kein Kuenstler oder
            # keine Tracknamen.
            shazam_thread, shazam_holder = None, {"result": None}
            # Shazam nur im Notfall und nur wenn aktiviert (siehe
            # config.SHAZAM_ENABLED). Zurzeit deaktiviert, bis das
            # Loopback-Geraet funktioniert.
            if (config.SHAZAM_ENABLED
                    and (not artist or not track_names
                         or any(not n for n in track_names))):
                def delayed():
                    # Mehrere Versuche waehrend der CD: schlaegt die
                    # Erkennung in einem Track fehl (Stille, Intro),
                    # wird im naechsten Track erneut erkannt.
                    # Bei Skip weiterlaufen: die CD spielt ja weiter.
                    time.sleep(config.SHAZAM_WARMUP)
                    for attempt in range(5):
                        if stop_event.is_set():
                            return
                        log.info("Shazam: Aufnahme %d von %d laeuft ...",
                                 attempt + 1, 5)
                        t, h = shazam_fallback.start_recognition_thread(
                            config.SHAZAM_SECONDS
                        )
                        t.join()
                        if h["result"]:
                            log.info("Shazam erkannt: %s - %s",
                                     h["result"][0], h["result"][1])
                            shazam_holder["result"] = h["result"]
                            return
                        log.info("Shazam: kein Treffer in Aufnahme %d.",
                                 attempt + 1)
                        time.sleep(10)

                threading.Thread(target=delayed, daemon=True).start()
                shazam_thread = True
            # Fruehester Zeitpunkt, zu dem Shazam ein brauchbares
            # Ergebnis haben kann: Warmup + Aufnahme + Erkennung.
            shazam_ready_at = time.monotonic() + (
                config.SHAZAM_WARMUP + config.SHAZAM_SECONDS + 10
            )

            log.info("Spiele CD ab ... (Taste S = sofort zu Spotify wechseln)")
            play_started_at = time.monotonic()
            start_skip_listener(skip_event)
            if not player.play_cd(wmp, rom, stop_event, skip_event):
                log.warning("CD-Wiedergabe fehlgeschlagen. Disc wird ausgeworfen.")
                player.eject(rom)
                continue
            # Wichtig: CD hier NICHT stoppen. Bei Skip laeuft sie weiter,
            # bis Spotify startet (siehe unten player.stop_cd()).
            if stop_event.is_set():
                player.stop_cd()
                player.stop(wmp)
                break

            # Gespielte Tracks in die Seed-Historie einpflegen
            # (bis 5 anhaengen, danach zufaellig ersetzen).
            # WMP meldet keine Trackgrenzen, daher werden alle
            # Tracknamen der Disc eingepflegt (Naeherung).
            for name in track_names:
                if name:
                    seed_history.add(history, artist or "?", name)
            log.info("Seed-Historie: %d Eintraege.", len(history))

            # Skip: CD laeuft weiter, bis Spotify wirklich startet.
            # Shazam erst, wenn der Name (Titel bzw. Kuenstler+Titel)
            # bei Spotify nicht funktioniert.
            skipped = skip_event.is_set()
            skip_event.clear()

            def start_spotify(seed):
                """Seed bei Spotify suchen, Wiedergabe starten.

                Die Radio-Queue wird aus allen Eintraegen der
                Seed-Historie (max. 5) gebaut, nicht nur aus dem
                aktuellen Seed-Track.
                Rueckgabe: (gestartet, Kontext). Kontext enthaelt sp,
                device_id und den Auffuell-Pool fuer die laufende Queue.
                """
                s_artist, s_title = seed
                clean_title, marker = radio.split_override(s_title)
                sp = player.make_spotify_client()
                device_id = player.find_librespot_device(sp)
                if device_id is None:
                    log.error(
                        "Geraet '%s' nicht gefunden. Spotify-App starten!",
                        config.LIBRESPOT_DEVICE_NAME,
                    )
                    return False, None
                if marker:
                    uri = radio.override_uri(marker)
                    if uri:
                        log.info("Override %s -> %s", marker, uri)
                        player.play_spotify(sp, device_id, uri)
                        return True, {"sp": sp, "device_id": device_id,
                                      "pool": []}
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
                pool = [u for u in radio.artist_catalog(sp, track_uri,
                                                       offset_start=60)
                        if u not in seen]
                return True, {"sp": sp, "device_id": device_id, "pool": pool,
                              "seen": seen}

            started = False
            ctx = None
            seed = None
            if track_names:
                if skipped and player.LAST_TRACK:
                    idx = player.LAST_TRACK - 1
                else:
                    idx = len(track_names) - 1
                if 0 <= idx < len(track_names) and track_names[idx]:
                    log.info("Seed-Track: %s", track_names[idx])
                    seed = (artist or "?", track_names[idx])
                    started, ctx = start_spotify(seed)

            # Name hat nicht funktioniert -> Shazam. Die CD laeuft
            # (bei Skip) noch, die Erkennung kann also weiterlaufen.
            if not started and shazam_thread:
                log.info("Name-Seed ohne Erfolg, warte auf Shazam ...")
                waited = 0
                while waited < 90:
                    if shazam_holder["result"]:
                        break
                    time.sleep(1)
                    waited += 1
                if shazam_holder["result"]:
                    log.info("Shazam: %s - %s",
                             shazam_holder["result"][0],
                             shazam_holder["result"][1])
                    seed_history.add(history, shazam_holder["result"][0],
                                     shazam_holder["result"][1])
                    started, ctx = start_spotify(shazam_holder["result"])

            # Letzte Instanz: Default-Seed.
            if not started:
                log.warning("Nutze Default-Seed.")
                d_artist, d_title = config.DEFAULT_SEED.rsplit(" ", 1)
                started, ctx = start_spotify((d_artist, d_title))

            # Spotify ist gestartet (oder alles gescheitert): CD stoppen.
            player.stop_cd()
            player.stop(wmp)

            if not started:
                log.error("Spotify-Start nicht moeglich. Disc wird ausgeworfen.")
                player.eject(rom)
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
                            ctx["sp"].add_to_queue(uri, device_id=ctx["device_id"])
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

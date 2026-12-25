"""Einstieg: CD einlegen -> lokal abspielen -> Spotify-Radio weiterlaufen."""
import logging
import threading

import config
import cddisc
import player
import radio
import shazam_fallback

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("cd-radio")


def wait_for_disc(stop_event):
    log.info("Warte auf Disc in %s ...", config.CD_DEVICE)
    while not stop_event.is_set():
        if cddisc.has_disc():
            return True
        stop_event.wait(2)
    return False


def play_cd(info, stop_event) -> tuple[str, str] | None:
    """Alle Tracks rippen und abspielen. Rückgabe: (Künstler, Titel) des Seeds."""
    seed = None
    wav_files = {}

    for n in range(1, len(info.tracks) + 1):
        if stop_event.is_set():
            return seed
        path = cddisc.rip_track(n, stop_event)
        if path is None:
            log.warning("Track %d konnte nicht gerippt werden, überspringe.", n)
            continue
        wav_files[n] = path
        player.play_local(path, stop_event)

    if not wav_files:
        return seed

    if info.tracks and info.artist:
        seed = (info.artist, info.tracks[-1])
    else:
        # MusicBrainz hatte keinen Namen: letzten Track per Shazam erkennen.
        last_wav = wav_files[max(wav_files)]
        log.info("Kein Disc-Name, versuche Shazam auf letztem Track ...")
        seed = shazam_fallback.recognize(last_wav)

    return seed


def main():
    stop_event = threading.Event()
    try:
        while not stop_event.is_set():
            if not wait_for_disc(stop_event):
                break

            info = cddisc.read_disc()
            if info is None:
                log.info("Disc nicht in MusicBrainz bekannt.")
                info = cddisc.DiscInfo(album="?", artist="", tracks=[])
            else:
                log.info("Disc: %s - %s (%d Tracks)", info.artist, info.album, len(info.tracks))

            if info.tracks:
                seed = play_cd(info, stop_event)
            else:
                # Unbekannte Disc: nur Track 1 rippen, Shazam, dann Rest.
                path = cddisc.rip_track(1, stop_event)
                if path is None:
                    log.warning("Rippen fehlgeschlagen, Disc wird ausgeworfen.")
                    cddisc.eject()
                    continue
                found = shazam_fallback.recognize(path)
                if found is None:
                    log.warning("Shazam ohne Treffer, nutze Default-Seed.")
                    found = tuple(config.DEFAULT_SEED.rsplit(" ", 1))
                player.play_local(path, stop_event)
                seed = found

            if stop_event.is_set() or seed is None:
                if seed is None:
                    log.warning("Kein Seed ermittelbar, Disc wird ausgeworfen.")
                    cddisc.eject()
                break

            artist, title = seed
            clean_title, marker = radio.split_override(title)

            sp = player.make_spotify_client()
            device_id = player.find_librespot_device(sp)
            if device_id is None:
                log.error("librespot-Gerät '%s' nicht gefunden.", config.LIBRESPOT_DEVICE_NAME)
                cddisc.eject()
                continue

            if marker:
                uri = radio.override_uri(marker)
                if uri is None:
                    log.warning("Marker %s hat keinen Override-Eintrag.", marker)
                else:
                    log.info("Override %s -> %s", marker, uri)
                    player.play_spotify(sp, device_id, uri)
                    continue

            track_uri = radio.search_track(sp, artist, clean_title)
            if track_uri is None:
                log.warning("Seed '%s - %s' nicht bei Spotify gefunden, Default-Seed.", artist, clean_title)
                d_artist, d_title = config.DEFAULT_SEED.rsplit(" ", 1)
                track_uri = radio.search_track(sp, d_artist, d_title)

            if track_uri is None:
                log.error("Auch Default-Seed nicht auffindbar. Abbruch dieser Disc.")
                cddisc.eject()
                continue

            queue = radio.radio_queue(sp, track_uri)
            log.info("Radio: %d ähnliche Tracks in der Queue.", len(queue))
            player.play_spotify(sp, device_id, track_uri, queue)

            # Radio läuft. Warten bis Stop oder neue Disc.
            while not stop_event.is_set():
                stop_event.wait(5)
            player.pause(sp)
            break

    except KeyboardInterrupt:
        stop_event.set()
        player.pause(player.make_spotify_client())
        log.info("Beendet.")


if __name__ == "__main__":
    main()

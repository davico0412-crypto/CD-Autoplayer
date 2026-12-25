"""Linux-Backup: Gerippten Track per shazamio erkennen."""
import asyncio
import logging
import os
import subprocess
import threading

import config

log = logging.getLogger("cd-radio")


def extract_sample(wav_path: str, seconds: int | None = None) -> str:
    """Erste N Sekunden einer WAV-Datei in eine eigene Datei schneiden."""
    seconds = seconds or config.SHAZAM_SECONDS
    sample_path = os.path.join(config.WORKDIR, "shazam_sample.wav")
    subprocess.run(
        ["sox", wav_path, sample_path, "trim", "0", str(seconds)],
        check=True,
    )
    return sample_path


async def _recognize(sample_path: str) -> tuple[str, str] | None:
    from shazamio import Shazam

    shazam = Shazam()
    out = await shazam.recognize(sample_path)
    track = out.get("track")
    if not track:
        return None
    title = track.get("title", "")
    artist = (track.get("artists") or [{}])[0].get("name", "")
    if not title or not artist:
        return None
    return artist, title


def recognize(wav_path: str, seconds: int | None = None) -> tuple[str, str] | None:
    """Liefert (Kuenstler, Titel) oder None."""
    try:
        sample = extract_sample(wav_path, seconds)
        return asyncio.run(_recognize(sample))
    except Exception as e:
        log.warning("Shazam-Erkennung fehlgeschlagen: %s", e)
        return None


def start_recognition_thread(wav_path: str):
    """Shazam-Erkennung im Hintergrund starten (waehrend die CD laeuft).

    Rueckgabe: (thread, result_holder). Holder['result'] enthaelt
    nach Threadende (Kuenstler, Titel) oder None.
    """
    holder = {"result": None}

    def worker():
        holder["result"] = recognize(wav_path)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t, holder

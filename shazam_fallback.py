"""Backup: Track per shazamio erkennen, wenn MusicBrainz versagt."""
import asyncio
import os
import subprocess

import config


def extract_sample(wav_path: str, seconds: int = 15) -> str:
    """Erste N Sekunden einer WAV-Datei in eine eigene Datei schneiden."""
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


def recognize(wav_path: str) -> tuple[str, str] | None:
    """Liefert (Künstler, Titel) oder None."""
    try:
        sample = extract_sample(wav_path)
        return asyncio.run(_recognize(sample))
    except Exception:
        return None

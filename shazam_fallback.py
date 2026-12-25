"""Windows-Backup: WASAPI-Loopback aufnehmen und per shazamio erkennen."""
import logging
import threading

import numpy as np
import sounddevice as sd

import config

log = logging.getLogger("cd-radio-win")


def _candidate_devices() -> list:
    """Kandidaten fuer Loopback: Standardausgabe, dann alle WASAPI-Ausgaben."""
    cands = []
    out = sd.default.device[1]
    if out is not None and out >= 0:
        cands.append(out)
    try:
        hostapis = sd.query_hostapis()
        wasapi = [i for i, h in enumerate(hostapis) if "WASAPI" in h["name"]]
        for idx, d in enumerate(sd.query_devices()):
            if (d.get("max_output_channels", 0) > 0
                    and d.get("hostapi") in wasapi
                    and idx not in cands):
                cands.append(idx)
    except Exception as e:
        log.warning("Geraeteliste nicht lesbar: %s", e)
    return cands


def _try_open(device: int, channels: int) -> bool:
    """Kurz testen, ob sich das Geraet als Loopback oeffnen laesst."""
    try:
        sd.rec(
            frames=int(0.2 * config.LOOPBACK_RATE),
            samplerate=config.LOOPBACK_RATE,
            channels=channels,
            dtype="float32",
            device=device,
            extra_settings=sd.WasapiSettings(),
        )
        sd.wait()
        return True
    except Exception:
        return False


def record_sample(seconds: int | None = None, wav_path: str = "shazam_sample.wav") -> str | None:
    """N Sekunden der aktuellen Audioausgabe aufnehmen und als WAV speichern."""
    seconds = seconds or config.SHAZAM_SECONDS
    frames = seconds * config.LOOPBACK_RATE

    # Loopback-Geraet suchen: erstes oeffnbares (Geraet, Kanaele)-Paar.
    device, channels = None, None
    for dev in _candidate_devices():
        try:
            ch_dev = sd.query_devices(dev).get("max_output_channels") or 2
        except Exception:
            ch_dev = 2
        for ch in (ch_dev, 1, 2):
            if _try_open(dev, ch):
                device, channels = dev, ch
                break
        if device is not None:
            break
    if device is None:
        log.warning("Kein oeffnbares Loopback-Geraet gefunden.")
        return None
    log.info("Loopback via Geraet %d (%d Kanaele).", device, channels)

    data = sd.rec(
        frames=frames,
        samplerate=config.LOOPBACK_RATE,
        channels=channels,
        dtype="float32",
        device=device,
        extra_settings=sd.WasapiSettings(),
    )
    sd.wait()
    if data is None or len(data) < frames // 2:
        return None
    if data is None or len(data) < frames // 2:
        return None

    import soundfile as sf
    sf.write(wav_path, data, config.LOOPBACK_RATE)
    return wav_path


def _recognize_file(sample_path: str) -> tuple[str, str] | None:
    import asyncio

    async def run():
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

    return asyncio.run(run())


def recognize_from_output(seconds: int | None = None) -> tuple[str, str] | None:
    """Liefert (Kuenstler, Titel) dessen, was gerade abgespielt wird, oder None."""
    try:
        sample = record_sample(seconds)
        if sample is None:
            return None
        return _recognize_file(sample)
    except Exception as e:
        log.warning("Shazam-Erkennung fehlgeschlagen: %s", e)
        return None


def start_recognition_thread(seconds: int | None = None):
    """Shazam-Erkennung im Hintergrund starten (waehrend die CD laeuft).

    Rueckgabe: (thread, result_holder). Holder['result'] enthaelt
    nach Threadende (Kuenstler, Titel) oder None.
    """
    holder = {"result": None}

    def worker():
        holder["result"] = recognize_from_output(seconds)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t, holder

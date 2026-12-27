"""Seed-Historie: speichert Songs und haelt eine Liste von 5 Eintraegen.

Neue Songs fuellen die Liste zuerst auf 5 auf. Ist sie voll, wird ein
zufaelliger Eintrag ersetzt, sodass auch aeltere CD-Tracks die Radio-
Auswahl mitpraegen koennen.

Diese Datei ist fuer BEIDE Branches identisch (main und WindowsBranch).
Dateiname im Repo: seed_history.py
"""
import json
import os
import random

HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed_history.json")
MAX_SEEDS = 5


def load() -> list:
    """Gespeicherte Historie laden, [] falls keine existiert."""
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return [
                    e for e in data
                    if isinstance(e, dict) and e.get("artist") and e.get("title")
                ][:MAX_SEEDS]
        except (json.JSONDecodeError, OSError):
            pass
    return []


def save(history: list):
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history[-MAX_SEEDS:], f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def add(history: list, artist: str, title: str) -> list:
    """Neuen Song einpflegen: bis 5 anhaengen, danach zufaelligen ersetzen."""
    if not artist or not title:
        return history
    if history and history[-1]["title"] == title and history[-1]["artist"] == artist:
        return history

    entry = {"artist": artist, "title": title}
    if len(history) < MAX_SEEDS:
        history.append(entry)
    else:
        history[random.randrange(MAX_SEEDS)] = entry
    save(history)
    return history


def to_seed_uris(sp, history: list, search_fn) -> list:
    """Historie in Spotify-Track-URIs umwandeln (max. 5, Duplikate raus)."""
    uris = []
    seen = set()
    for e in history:
        uri = search_fn(sp, e["artist"], e["title"])
        if uri and uri not in seen:
            seen.add(uri)
            uris.append(uri)
        if len(uris) >= MAX_SEEDS:
            break
    return uris

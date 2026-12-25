# CD-Autoplayer
Autoplays Spotify after CD is finished.

Linux-Version (Desktop-Linux und Raspberry Pi). Spielt Audio-CDs lokal ab
(cdparanoia + aplay) und startet danach automatisch ein aehnliches
Spotify-Radio ueber Spotify Connect (librespot).

## 1. System-Pakete installieren

```bash
sudo apt update
sudo apt install -y \
    python3 python3-pip python3-venv \
    libdiscid0 \
    cdparanoia \
    sox \
    alsa-utils \
    eject \
    git
```

Wofuer jedes Paket:

- python3, python3-pip, python3-venv: Python-Umgebung
- libdiscid0: TOC der CD lesen (fuer python-discid)
- cdparanoia: Audio-Tracks als WAV rippen
- sox: Shazam-Sample schneiden
- alsa-utils: aplay (lokale Wiedergabe), aplay -l zum Geraete auflisten
- eject: Disc auswerfen
- git: Projekt klonen und eigene Aenderungen committen

## 2. Projekt einrichten

```bash
cd ~/Dokumente/Coding   # oder wo das Projekt liegen soll
git clone https://github.com/davico0412-crypto/CD-Autoplayer.git
cd CD-Autoplayer

# Virtuelle Umgebung anlegen (empfohlen, auf dem Pi: --system-site-packages weglassen)
python3 -m venv .venv
source .venv/bin/activate

# Python-Pakete installieren
pip install -r requirements.txt
```

requirements.txt enthaelt: spotipy (Spotify Web-API), discid (CD-TOC),
musicbrainzngs (Disc-Erkennung), shazamio (Shazam-Fallback).

Hinweis Raspberry Pi OS: falls ein pip-Wheel nicht gebaut werden kann,
vorher installieren:

```bash
sudo apt install -y python3-dev libasound2-dev
```

## 3. librespot installieren (Spotify Connect Geraet)

librespot meldet den Rechner als Spotify-Geraet an, damit die Web-API
die Wiedergabe starten kann.

Variante A: snap (einfachste Option)

```bash
sudo apt install -y snapd
sudo snap install librespot
# Pfad: /snap/bin/librespot
```

Variante B: fertiges Release-Binary

```bash
sudo apt install -y curl
curl -sSL https://github.com/librespot-org/librespot/releases/latest \
  | grep -o 'href="[^"]*arm[^"]*\.tar\.gz"' | head -1   # ARM (Pi)
# oder amd64/x86_64 fuer den Laptop, dann entpacken:
tar xzf librespot-*.tar.gz
sudo mv librespot /usr/local/bin/
```

Variante C: aus dem Quellcode (Rust)

```bash
sudo apt install -y cargo
cargo install librespot
# Binary liegt dann in ~/.cargo/bin/librespot
```

librespot starten (Name muss zu LIBRESPOT_DEVICE_NAME in config.py passen):

```bash
librespot --name "CD-Radio Pi" --backend alsa
# Erster Start: Spotify-Login per Link in der Konsole, danach Cached Login.
```

## 4. Spotify-Credentials setzen

```bash
export SPOTIPY_CLIENT_ID="deine_client_id"
export SPOTIPY_CLIENT_SECRET="dein_client_secret"
```

Alternativ direkt in config.py eintragen (dort stehen auch Defaults).
Redirect-URI in der Spotify Developer Console muss heissen:
http://127.0.0.1:8888/callback
Beim ersten Start oeffnet sich ein Browserfenster zur Freigabe; danach
liegt das Token im Projekt-Cache und der Vorgang entfaellt.

## 5. Konfiguration pruefen (config.py)

- CD_DEVICE: Blockgeraet des Laufwerks. Pruefen mit:
  ```bash
  lsblk
  # oder: dmesg | grep -i cdrom   (oft /dev/sr0 oder /dev/cdrom)
  ```
  ggf. anpassen: CD_DEVICE = "/dev/sr0"
- ALSA_DEVICE: Ausgabegeraet. "default" passt meist; sonst Geraete auflisten:
  ```bash
  aplay -l
  ```
  und z. B. "plughw:1,0" eintragen.
- LIBRESPOT_DEVICE_NAME: exakt der --name von librespot.

## 6. Starten

```bash
# Terminal 1: librespot laufen lassen (falls nicht als Service eingerichtet)
librespot --name "CD-Radio Pi" --backend alsa

# Terminal 2: Autoplayer
cd ~/Dokumente/Coding/CD-Autoplayer
source .venv/bin/activate
python main.py
```

Bedienung:

- CD einlegen: Disc wird erkannt, gerippt und abgespielt.
- Taste S (oder Enter): sofort zu Spotify wechseln (Seed = laufender Track).
- Strg+C: Programm beenden.

Erkennung des Seeds: 1. MusicBrainz (Disc-ID), 2. Shazam auf dem gerippten
Track, 3. Default-Seed aus config.py.

## 7. Autostart auf dem Raspberry Pi (optional, systemd)

librespot als Service:

```bash
sudo tee /etc/systemd/system/librespot.service > /dev/null <<'EOF'
[Unit]
Description=librespot (Spotify Connect)
After=sound.target network-online.target

[Service]
ExecStart=/usr/local/bin/librespot --name "CD-Radio Pi" --backend alsa
Restart=always
RestartSec=5
User=pi

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now librespot.service
```

Autoplayer als Service (startet nach librespot):

```bash
sudo tee /etc/systemd/system/cd-autoplayer.service > /dev/null <<'EOF'
[Unit]
Description=CD-Autoplayer
After=librespot.service sound.target

[Service]
WorkingDirectory=/home/pi/CD-Autoplayer
ExecStart=/home/pi/CD-Autoplayer/.venv/bin/python main.py
Restart=always
RestartSec=10
User=pi
Environment=SPOTIPY_CLIENT_ID=deine_client_id
Environment=SPOTIPY_CLIENT_SECRET=dein_client_secret

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now cd-autoplayer.service

# Logs ansehen:
journalctl -u cd-autoplayer -f
journalctl -u librespot -f
```

Hinweise: Pfade (User, Binary, Projektordner) anpassen. Der Skip per
Taste funktioniert im Service-Modus nicht (kein Terminal), nur im
interaktiven Betrieb.

## 8. Troubleshooting

```bash
# CD-Laufwerk ueberhaupt sichtbar?
lsblk; dmesg | grep -i -E "sr0|cdrom"

# Rippen von Hand testen (liest Track 1):
cdparanoia -d /dev/sr0 -w 1 /tmp/test.wav

# Wiedergabe von Hand testen:
aplay /tmp/test.wav

# TOC lesen testen:
python3 -c "import discid; d=discid.read(); print(d.id, d.last_track)"

# Spotify-Geraete listen (Credentials muessen gesetzt sein):
python3 -c "import player; print(player.make_spotify_client().devices())"
```

- "Geraet 'CD-Radio Pi' nicht gefunden": librespot laeuft nicht, oder
  der Name in config.py weicht von --name ab.
- "Kein Medium in Laufwerk": CD_DEVICE falsch oder Laufwerk belegt
  (ein anderer Prozess greift auf /dev/sr0 zu).
- pip install discid schlaegt fehl: libdiscid0 nachinstallieren.

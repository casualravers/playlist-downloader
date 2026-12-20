"""Réglages persistants (config.json à côté de l'appli)."""

import json
import sys
from pathlib import Path

# Appli « figée » (PyInstaller, macOS) : les ressources sont dans le .app, en lecture seule ;
# la config est donc rangée dans le dossier de l'utilisateur.
FROZEN = getattr(sys, "frozen", False)
APP_DIR = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parent.parent
if FROZEN:
    DATA_DIR = Path.home() / ("Library/Application Support" if sys.platform == "darwin" else ".config") / "Playlist Downloader"
else:
    DATA_DIR = APP_DIR
CONFIG_PATH = DATA_DIR / "config.json"

DEFAULTS = {
    "dest": str(Path.home() / "Music" / "Playlists"),
    "subfolder": True,
    "rename": True,
    "format": "mp3",
    "workers": 4,
    # si un titre SoundCloud échoue (403, DRM...), tenter de le retrouver sur YouTube
    "youtube_fallback": True,
    # SmartFileRenamer : main.py (ou .exe) ; vide = détection auto à côté du projet
    "renamer_path": "",
}


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_PATH.read_text("utf-8-sig")))
    except Exception:
        pass
    return cfg


def save(cfg: dict):
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")
    except OSError:
        pass

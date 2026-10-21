"""Réglages persistants (config.json à côté de l'appli)."""

import json
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = APP_DIR / "config.json"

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
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")
    except OSError:
        pass

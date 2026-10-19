"""Mémoire des titres déjà téléchargés (un fichier par dossier de playlist)."""

import json
import os
import threading
from datetime import datetime
from pathlib import Path

ARCHIVE_NAME = ".archive.json"


class Archive:
    def __init__(self, folder: Path):
        self.path = Path(folder) / ARCHIVE_NAME
        self._lock = threading.Lock()
        self._items = {}
        if self.path.exists():
            try:
                self._items = json.loads(self.path.read_text("utf-8-sig")).get("items", {})
            except Exception:
                self._items = {}  # fichier corrompu : on repart de zéro

    def has(self, key: str) -> bool:
        return key in self._items

    def add(self, key: str, label: str):
        with self._lock:
            self._items[key] = {"label": label, "date": datetime.now().isoformat(timespec="seconds")}
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"version": 1, "items": self._items}, ensure_ascii=False, indent=1), "utf-8")
            os.replace(tmp, self.path)

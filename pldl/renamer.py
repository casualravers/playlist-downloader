"""Appel de SmartFileRenamer sur un dossier."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .config import APP_DIR

CANDIDATES = [
    APP_DIR.parent / "smart-file-renamer-main" / "main.py",
    APP_DIR.parent / "smart-file-renamer-main" / "dist" / "SmartFileRenamer.exe",
    APP_DIR / "smartFileRenamer" / "main.py",
]


def find(configured: str = "") -> Optional[Path]:
    paths = [Path(configured)] if configured else []
    for p in paths + CANDIDATES:
        if p.is_file():
            return p
    return None


def rename_folder(folder: Path, configured: str = "") -> tuple:
    """Renomme récursivement les fichiers audio de `folder`. Retourne (ok, sortie)."""
    exe = find(configured)
    if exe is None:
        return False, "SmartFileRenamer introuvable (renommage ignoré)."
    cmd = [sys.executable, str(exe)] if exe.suffix == ".py" else [str(exe)]
    cmd += [str(folder), "--recursive"]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(cmd, capture_output=True, env=env, timeout=600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        return False, f"SmartFileRenamer a échoué : {e}"
    out = (r.stdout or b"").decode("utf-8", "replace")
    return r.returncode == 0, out

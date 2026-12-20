"""Point d'entrée : lancé par start.bat (pythonw, donc sans console) ou par l'appli macOS."""

import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def crash(exc: str):
    try:
        from pldl.config import DATA_DIR
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        log = DATA_DIR / "crash.log"
    except Exception:
        log = Path(tempfile.gettempdir()) / "playlist-downloader-crash.log"
    log.write_text(exc, encoding="utf-8")
    try:
        import tkinter
        from tkinter import messagebox
        r = tkinter.Tk()
        r.withdraw()
        messagebox.showerror("Playlist Downloader", f"Une erreur est survenue (détails dans {log}) :\n\n{exc[-600:]}")
    except Exception:
        pass


def selftest() -> int:
    """Vérifie que tout est embarqué et fonctionne (utilisé par la CI, sans ouvrir de fenêtre)."""
    import subprocess

    import imageio_ffmpeg, mutagen, tinytag, tkinter, yt_dlp  # noqa: E401,F401
    from pldl import renamer
    from pldl.engine import ffmpeg_location

    ffmpeg = ffmpeg_location() or "ffmpeg"
    out = Path(tempfile.mkdtemp()) / "test.mp3"
    r = subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "sine=duration=1", str(out)], capture_output=True)
    assert r.returncode == 0 and out.exists(), "ffmpeg ne sait pas produire de MP3 : " + r.stderr.decode()[-300:]
    assert renamer.find() is not None, "SmartFileRenamer introuvable"
    ok, _ = renamer.rename_folder(out.parent)
    assert ok, "SmartFileRenamer a échoué"
    print("selftest OK - yt-dlp", yt_dlp.version.__version__, "- ffmpeg", ffmpeg)
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        try:
            sys.exit(selftest())
        except Exception:
            traceback.print_exc()
            sys.exit(1)
    try:
        from pldl.gui import main
        main()
    except Exception:
        crash(traceback.format_exc())

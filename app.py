"""Point d'entrée : lancé par start.bat (pythonw, donc sans console)."""

import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def crash(exc: str):
    (HERE / "crash.log").write_text(exc, encoding="utf-8")
    try:
        import tkinter
        from tkinter import messagebox
        r = tkinter.Tk()
        r.withdraw()
        messagebox.showerror("Playlist Downloader", f"Une erreur est survenue (détails dans crash.log) :\n\n{exc[-600:]}")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        from pldl.gui import main
        main()
    except Exception:
        crash(traceback.format_exc())

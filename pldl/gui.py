"""Interface Tkinter colorée : coller un lien, choisir un dossier, c'est parti."""

import os
import queue
import threading
import tkinter as tk
import tkinter.font
from tkinter import filedialog, ttk

from . import config, renamer, sources
from .engine import Engine

# --- Direction artistique : bonbons sur fond crème
BG = "#FFF4E0"
CARD = "#FFFFFF"
INK = "#2B2D42"
MUTED = "#8D8FA6"
PINK, YELLOW, TEAL = "#FF5C8A", "#FFC93C", "#2EC4B6"
BLUE, PURPLE, GREEN = "#4D8CFF", "#8E5CF7", "#43D17A"
ORANGE, RED = "#FF8C42", "#F2454F"
RAINBOW = [PINK, ORANGE, YELLOW, GREEN, TEAL, BLUE, PURPLE]

SOURCE_STYLE = {  # nom affiché, couleur
    "youtube": ("YouTube", RED),
    "spotify": ("Spotify", GREEN),
    "soundcloud": ("SoundCloud", ORANGE),
}

FONT = "Segoe UI"
FUN = "Comic Sans MS"

STATE_GLYPH = {
    "pending": "⏳", "downloading": "⬇", "downloaded": "🎶", "done": "✅",
    "skipped": "⏭", "failed": "❌",
}


def shade(color, f):
    """Éclaircit (f>0) ou assombrit (f<0) une couleur #rrggbb."""
    c = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    c = [int(v + (255 - v) * f) if f > 0 else int(v * (1 + f)) for v in c]
    return "#%02x%02x%02x" % tuple(c)


def round_rect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class RoundButton(tk.Canvas):
    """Gros bouton arrondi avec petite ombre « en relief »."""

    def __init__(self, parent, text, color, command, width=180, height=52, font=None, bg=CARD):
        super().__init__(parent, width=width, height=height + 6, bg=bg, highlightthickness=0, cursor="hand2")
        self.text, self.color, self.command = text, color, command
        self.w, self.h = width, height
        self.font = font or (FUN, 14, "bold")
        self.enabled, self._down = True, False
        self.bind("<Enter>", lambda e: self._draw(hover=True))
        self.bind("<Leave>", lambda e: self._draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self._draw()

    def _draw(self, hover=False):
        self.delete("all")
        col = self.color if self.enabled else "#C9CAD6"
        if hover and self.enabled:
            col = shade(col, 0.12)
        off = 4 if self._down else 0
        round_rect(self, 2, 6, self.w - 2, self.h + 4, 18, fill=shade(col, -0.25) if self.enabled else "#B4B5C4")
        round_rect(self, 2, 2 + off, self.w - 2, self.h - 2 + off + 2, 18, fill=col)
        self.create_text(self.w / 2, self.h / 2 + off + 1, text=self.text, fill="white", font=self.font)

    def _press(self, _):
        if self.enabled:
            self._down = True
            self._draw()

    def _release(self, e):
        was = self._down
        self._down = False
        self._draw(hover=True)
        if was and self.enabled and 0 <= e.x <= self.w and 0 <= e.y <= self.h + 6:
            self.command()

    def set(self, text=None, enabled=None, color=None):
        if text is not None:
            self.text = text
        if enabled is not None:
            self.enabled = enabled
            self.config(cursor="hand2" if enabled else "arrow")
        if color is not None:
            self.color = color
        self._draw()


class Card(tk.Canvas):
    """Carte blanche aux coins arrondis, avec liseré de couleur ; le contenu va dans .inner."""

    def __init__(self, parent, accent=PURPLE, pad=18):
        super().__init__(parent, bg=BG, highlightthickness=0, height=40)
        self.accent, self.pad = accent, pad
        self.inner = tk.Frame(self, bg=CARD)
        self._win = self.create_window(pad, pad, window=self.inner, anchor="nw")
        self.bind("<Configure>", lambda e: self._redraw())
        self.inner.bind("<Configure>", lambda e: self._redraw())

    def _redraw(self):
        w = self.winfo_width()
        h = self.inner.winfo_reqheight() + 2 * self.pad
        if int(self.cget("height")) != h:
            self.config(height=h)
        self.delete("bg")
        round_rect(self, 2, 5, w - 2, h - 1, 24, fill=shade(self.accent, 0.55), tags="bg")
        round_rect(self, 2, 2, w - 2, h - 5, 24, fill=CARD, outline=self.accent, width=3, tags="bg")
        self.tag_lower("bg")
        self.itemconfigure(self._win, width=max(10, w - 2 * self.pad))


class RainbowBar(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=26, bg=CARD, highlightthickness=0)
        self.value, self.color = 0.0, BLUE
        self.bind("<Configure>", lambda e: self.draw())

    def set(self, value, color=None):
        self.value = max(0.0, min(1.0, value))
        if color:
            self.color = color
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), 26
        round_rect(self, 1, 1, w - 1, h - 1, 12, fill="#EEE9F7")
        fw = int((w - 2) * self.value)
        if fw > 14:
            round_rect(self, 1, 1, fw, h - 1, 12, fill=self.color)
            for x in range(8, fw - 24, 36):  # petites rayures « bonbon »
                self.create_polygon(x, h - 3, x + 10, 3, x + 20, 3, x + 10, h - 3,
                                    fill=shade(self.color, 0.25), outline="")
            round_rect(self, 1, 1, 14, h - 1, 12, fill=self.color)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Playlist Downloader")
        self.configure(bg=BG)
        self.geometry("900x980+60+20")
        self.minsize(780, 760)
        self.cfg = config.load()
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.thread = None
        self.rows, self.states, self.labels = {}, {}, {}
        self.folder = None

        self._style()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(80, self._poll)

    # ------------------------------------------------------------ construction
    def _style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("Treeview", font=(FONT, 10), rowheight=30, background=CARD, fieldbackground=CARD,
                     borderwidth=0, foreground=INK)
        st.configure("Treeview.Heading", font=(FONT, 10, "bold"), background="#EEE9F7", foreground=INK,
                     relief="flat", padding=6)
        st.map("Treeview", background=[("selected", "#E3D9FB")], foreground=[("selected", INK)])
        st.configure("TCombobox", padding=6, font=(FONT, 11))
        st.configure("Vertical.TScrollbar", troughcolor=BG, background="#D9CFF5", borderwidth=0, arrowsize=14)

    def _build(self):
        root = tk.Frame(self, bg=BG)
        root.pack(fill="both", expand=True, padx=24, pady=(10, 16))

        # --- En-tête
        self.header = tk.Canvas(root, height=98, bg=BG, highlightthickness=0)
        self.header.pack(fill="x")
        self.header.bind("<Configure>", lambda e: self._draw_header())

        # --- Carte 1 : lien + dossier + options
        c1 = Card(root, PURPLE)
        c1.pack(fill="x", pady=(2, 12))
        f = c1.inner
        tk.Label(f, text="1. Colle ton lien de playlist", font=(FUN, 13, "bold"), bg=CARD, fg=PURPLE).pack(anchor="w")
        self.url = tk.StringVar()
        self.url.trace_add("write", lambda *a: self._detect())
        ent = tk.Entry(f, textvariable=self.url, font=(FONT, 12), relief="flat", bg="#F6F2FF", fg=INK,
                       insertbackground=PINK, highlightthickness=3, highlightbackground="#DCD0FA",
                       highlightcolor=PINK)
        ent.pack(fill="x", pady=(6, 8), ipady=8)
        ent.focus_set()

        chips = tk.Frame(f, bg=CARD)
        chips.pack(fill="x")
        self.chips = {}
        for name, (label, color) in SOURCE_STYLE.items():
            lb = tk.Label(chips, text=f"  {label}  ", font=(FONT, 10, "bold"), bg="#EEEEF4", fg=MUTED, pady=3)
            lb.pack(side="left", padx=(0, 8))
            self.chips[name] = lb
        self.hint = tk.Label(chips, text="", font=(FONT, 10), bg=CARD, fg=RED)
        self.hint.pack(side="left")

        tk.Label(f, text="2. Où ranger les musiques ?", font=(FUN, 13, "bold"), bg=CARD, fg=TEAL).pack(
            anchor="w", pady=(14, 0))
        row = tk.Frame(f, bg=CARD)
        row.pack(fill="x", pady=(6, 0))
        self.dest = tk.StringVar(value=self.cfg["dest"])
        tk.Entry(row, textvariable=self.dest, font=(FONT, 11), relief="flat", bg="#EAFBF9", fg=INK,
                 highlightthickness=3, highlightbackground="#C5F1EC", highlightcolor=TEAL).pack(
            side="left", fill="x", expand=True, ipady=6)
        RoundButton(row, "Parcourir", TEAL, self._browse, width=130, height=40,
                    font=(FUN, 11, "bold")).pack(side="left", padx=(10, 0))

        opts = tk.Frame(f, bg=CARD)
        opts.pack(fill="x", pady=(12, 0))
        self.v_sub = tk.BooleanVar(value=self.cfg["subfolder"])
        self.v_ren = tk.BooleanVar(value=self.cfg["rename"])
        self._check(opts, "Un dossier par playlist", self.v_sub)
        has_renamer = renamer.find(self.cfg.get("renamer_path", "")) is not None
        cb = self._check(opts, "Renommer avec SmartFileRenamer" if has_renamer
                         else "SmartFileRenamer introuvable", self.v_ren)
        if not has_renamer:
            self.v_ren.set(False)
            cb.config(state="disabled", fg=RED)
        tk.Label(opts, text="Format", font=(FONT, 10), bg=CARD, fg=INK).pack(side="left", padx=(10, 4))
        self.v_fmt = tk.StringVar(value=self.cfg["format"].upper())
        ttk.Combobox(opts, textvariable=self.v_fmt, values=["MP3", "M4A"], width=6, state="readonly").pack(side="left")

        # --- Boutons
        btns = tk.Frame(f, bg=CARD)
        btns.pack(fill="x", pady=(16, 0))
        self.go = RoundButton(btns, "C'est parti !  🚀", PINK, self._start, width=250, height=56,
                              font=(FUN, 16, "bold"))
        self.go.pack(side="left")
        self.stop = RoundButton(btns, "Stop", ORANGE, self._stop, width=110, height=56, font=(FUN, 14, "bold"))
        self.stop.pack(side="left", padx=12)
        self.stop.set(enabled=False)
        self.open_btn = RoundButton(btns, "Ouvrir le dossier", BLUE, self._open_folder, width=190, height=56,
                                    font=(FUN, 12, "bold"))
        self.open_btn.pack(side="right")
        self.open_btn.set(enabled=False)

        # --- Carte 2 : progression
        c2 = Card(root, BLUE, pad=14)
        c2.pack(fill="x", pady=(0, 12))
        p = c2.inner
        self.status = tk.Label(p, text="Prêt ! Colle un lien pour commencer.", font=(FONT, 11, "bold"),
                               bg=CARD, fg=INK, anchor="w")
        self.status.pack(fill="x")
        self.bar = RainbowBar(p)
        self.bar.pack(fill="x", pady=8)
        self.counts = tk.Label(p, text="", font=(FONT, 10), bg=CARD, fg=MUTED, anchor="w")
        self.counts.pack(fill="x")

        # --- Bandeau d'erreurs (caché tant qu'il n'y a rien)
        self.err_card = Card(root, RED, pad=14)
        e = self.err_card.inner
        self.err_title = tk.Label(e, text="", font=(FUN, 13, "bold"), bg=CARD, fg=RED, anchor="w",
                                  justify="left", wraplength=780)
        self.err_title.pack(fill="x")
        self.err_list = tk.Frame(e, bg=CARD)
        self.err_list.pack(fill="x", pady=(6, 0))
        erow = tk.Frame(e, bg=CARD)
        erow.pack(fill="x", pady=(8, 0))
        self.retry = RoundButton(erow, "Réessayer", RED, self._start, width=150, height=40, font=(FUN, 11, "bold"))
        self.retry.pack(side="left")
        self.err_txt_btn = RoundButton(erow, "Voir erreurs.txt", PURPLE, self._open_errors, width=170,
                                       height=40, font=(FUN, 11, "bold"))
        self.err_txt_btn.pack(side="left", padx=10)

        # --- Liste des titres
        listwrap = tk.Frame(root, bg=BG)
        listwrap.pack(fill="both", expand=True)
        cols = ("etat", "titre", "detail")
        self.tree = ttk.Treeview(listwrap, columns=cols, show="headings", selectmode="browse", height=7)
        for c, t, w, a in (("etat", "", 90, "center"), ("titre", "Titre", 430, "w"), ("detail", "Détail", 280, "w")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor=a, stretch=c != "etat")
        sb = ttk.Scrollbar(listwrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("done", background="#E3F9EA")
        self.tree.tag_configure("downloaded", background="#E3F9EA")
        self.tree.tag_configure("skipped", background="#E8F0FF", foreground=MUTED)
        self.tree.tag_configure("downloading", background="#FFF5CF")
        self.tree.tag_configure("failed", background="#FFDCDF", foreground="#B3202B")

    def _check(self, parent, text, var):
        cb = tk.Checkbutton(parent, text=text, variable=var, font=(FONT, 10), bg=CARD, fg=INK,
                            activebackground=CARD, selectcolor="#F6F2FF", cursor="hand2")
        cb.pack(side="left", padx=(0, 10))
        return cb

    def _draw_header(self):
        cv = self.header
        cv.delete("all")
        w = cv.winfo_width()
        for i, (x, y, r) in enumerate([(30, 40, 14), (88, 16, 8), (w - 40, 36, 16), (w - 110, 14, 9),
                                       (w - 70, 66, 7), (150, 70, 6)]):
            cv.create_oval(x - r, y - r, x + r, y + r, fill=shade(RAINBOW[i * 2 % 7], 0.35), outline="")
        text = "Playlist Downloader"
        font = (FUN, 34, "bold")
        f = tk.font.Font(font=font)
        total = sum(f.measure(c) for c in text)
        x = (w - total) / 2
        for i, ch in enumerate(text):
            cw = f.measure(ch)
            y = 44 + (-4 if i % 2 else 4)
            col = RAINBOW[i % len(RAINBOW)]
            cv.create_text(x + cw / 2 + 2, y + 3, text=ch, font=font, fill=shade(col, -0.35))
            cv.create_text(x + cw / 2, y, text=ch, font=font, fill=col)
            x += cw
        cv.create_text(w / 2, 88, text="YouTube  •  Spotify  •  SoundCloud  ♪", font=(FONT, 10, "bold"), fill=MUTED)

    # ------------------------------------------------------------ actions
    def _detect(self):
        url = self.url.get().strip()
        src = sources.detect_source(url) if url else None
        for name, lb in self.chips.items():
            if name == src:
                lb.config(bg=SOURCE_STYLE[name][1], fg="white")
            else:
                lb.config(bg="#EEEEF4", fg=MUTED)
        self.hint.config(text="  Lien non reconnu 🤔" if url and not src else "")

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.dest.get() or None, title="Dossier de destination")
        if d:
            self.dest.set(os.path.normpath(d))

    def _start(self):
        if self.thread and self.thread.is_alive():
            return
        url = self.url.get().strip().strip('"')
        if not url or not sources.detect_source(url):
            self._set_status("Colle d'abord un lien YouTube, Spotify ou SoundCloud 🙂", RED)
            return
        self.cfg.update(dest=self.dest.get().strip(), subfolder=self.v_sub.get(), rename=self.v_ren.get(),
                        format=self.v_fmt.get().lower())
        config.save(self.cfg)

        self.cancel = threading.Event()
        self._clear()
        self.go.set(enabled=False, text="En cours…")
        self.stop.set(enabled=True)
        self.open_btn.set(enabled=False)
        self._set_status("Analyse du lien… (quelques secondes)")
        self.busy = True
        engine = Engine(dict(self.cfg), lambda kind, **d: self.events.put((kind, d)), self.cancel)
        self.thread = threading.Thread(target=engine.run, args=(url,), daemon=True)
        self.thread.start()

    def _stop(self):
        self.cancel.set()
        self.stop.set(enabled=False, text="Arrêt…")
        self._set_status("Arrêt en cours, on termine les titres commencés…", ORANGE)

    def _open_folder(self):
        if self.folder and os.path.isdir(self.folder):
            os.startfile(self.folder)

    def _open_errors(self):
        path = os.path.join(self.folder or "", "erreurs.txt")
        if os.path.exists(path):
            os.startfile(path)

    def _clear(self):
        self.tree.delete(*self.tree.get_children())
        self.rows, self.states, self.labels = {}, {}, {}
        self.stage = "analyse"
        self.err_card.pack_forget()
        self.bar.set(0, BLUE)
        self.counts.config(text="")

    def _close(self):
        self.cancel.set()
        self.cfg.update(dest=self.dest.get().strip(), subfolder=self.v_sub.get(), rename=self.v_ren.get(),
                        format=self.v_fmt.get().lower())
        config.save(self.cfg)
        self.destroy()

    # ------------------------------------------------------------ événements du moteur
    def _poll(self):
        self._tick = getattr(self, "_tick", 0) + 1
        if getattr(self, "busy", False):
            self.bar.set((self._tick % 25) / 25 * 0.3 + (self._tick % 25) / 25 * 0.7, PURPLE)
        try:
            for _ in range(200):
                kind, d = self.events.get_nowait()
                getattr(self, f"_on_{kind}")(**d)
        except queue.Empty:
            pass
        self.after(80, self._poll)

    def _set_status(self, text, color=INK):
        self.status.config(text=text, fg=color)

    def _on_status(self, text):
        if text.startswith("Renommage"):
            self.stage, self.busy = "rename", True
        self._set_status(text)

    def _on_analyse(self, done, total):
        self.busy = False
        self._set_status(f"Analyse de la playlist… {done}/{total} titres lus")
        self.bar.set(done / max(total, 1), PURPLE)

    def _on_log(self, text):
        pass  # les détails sont déjà visibles dans la liste ; erreurs.txt garde la trace

    def _on_playlist(self, name, source, folder, warning, tracks):
        self.busy = False
        self.folder = folder
        self.open_btn.set(enabled=True)
        self._set_status(f"{name}  —  {len(tracks)} titre(s)" + (f"   ⚠ {warning}" if warning else ""))
        for t in tracks:
            self.labels[t["key"]] = t["label"]
            self.states[t["key"]] = ("pending", 0)
            self.rows[t["key"]] = self.tree.insert("", "end", values=(STATE_GLYPH["pending"], t["label"], ""),
                                                   tags=("pending",))
        self._refresh_counts()

    def _on_track(self, key, state, text="", progress=0):
        if key not in self.rows:
            return
        self.states[key] = (state, progress)
        if state == "downloading":
            self.stage = "download"
        shown = f"{text} {progress}%" if state == "downloading" and text == "Téléchargement…" else text
        glyph = STATE_GLYPH.get(state, "")
        self.tree.item(self.rows[key], values=(glyph, self.labels[key], shown), tags=(state,))
        if state in ("downloading", "failed"):
            self.tree.see(self.rows[key])
        self._refresh_counts()

    def _refresh_counts(self):
        total = len(self.states) or 1
        c = {"done": 0, "skipped": 0, "failed": 0}
        partial = 0.0
        for state, prog in self.states.values():
            if state in ("done", "downloaded"):
                c["done"] += 1
            elif state in c:
                c[state] += 1
            elif state == "downloading":
                partial += prog / 100
        finished = c["done"] + c["skipped"] + c["failed"]
        self.counts.config(text=f"✅ {c['done']} téléchargés    ⏭ {c['skipped']} déjà là    "
                                f"❌ {c['failed']} en échec    ({finished}/{len(self.states)})")
        self.bar.set((finished + partial) / total, ORANGE if c["failed"] else BLUE)
        if getattr(self, "stage", "") == "download":
            self._set_status(f"Téléchargement en cours… {finished}/{len(self.states)} titres traités")

    def _on_done(self, ok, skipped, cancelled, failed, folder):
        self.busy = False
        self.stage = "idle"
        self.go.set(enabled=True, text="C'est parti !  🚀")
        self.stop.set(enabled=False, text="Stop")
        if failed:
            self._show_errors(f"Oups ! {len(failed)} titre(s) n'ont pas pu être téléchargés :", failed)
        if cancelled:
            self._set_status(f"Arrêté. {ok} titre(s) téléchargé(s).", ORANGE)
        elif failed:
            self._set_status(f"Terminé avec des erreurs : {ok} téléchargé(s), {len(failed)} en échec.", RED)
            self.bar.set(1, ORANGE)
        elif ok == 0 and skipped:
            self._set_status("Rien de nouveau : tous les titres sont déjà téléchargés 👍", GREEN)
            self.bar.set(1, GREEN)
        else:
            self._set_status(f"Terminé ! {ok} nouveau(x) titre(s) 🎉", GREEN)
            self.bar.set(1, GREEN)
        self.folder = folder

    def _on_fatal(self, message):
        self.busy = False
        self.stage = "idle"
        self.go.set(enabled=True, text="C'est parti !  🚀")
        self.stop.set(enabled=False, text="Stop")
        self._set_status("Ça n'a pas marché.", RED)
        self._show_errors(message, [], retry=False)

    def _show_errors(self, title, failed, retry=True):
        self.err_title.config(text=title)
        for w in self.err_list.winfo_children():
            w.destroy()
        for item in failed[:3]:
            tk.Label(self.err_list, text=f"•  {item['label']}   →   {item['reason']}", font=(FONT, 10),
                     bg=CARD, fg=INK, anchor="w", justify="left", wraplength=780).pack(fill="x")
        if len(failed) > 3:
            tk.Label(self.err_list, text=f"… et {len(failed) - 3} autre(s) (en rouge dans la liste ci-dessous)",
                     font=(FONT, 10, "italic"), bg=CARD, fg=MUTED, anchor="w").pack(fill="x")
        self.err_card.pack(fill="x", pady=(0, 12), before=self.tree.master)
        self.retry.pack_forget()
        if retry:
            self.retry.pack(side="left", before=self.err_txt_btn)


def main():
    try:  # texte net sur écrans haute résolution
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    App().mainloop()

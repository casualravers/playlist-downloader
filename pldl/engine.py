"""Moteur : analyse -> filtre l'archive -> télécharge -> renomme -> range."""

import hashlib
import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled

from . import renamer, sources
from .archive import Archive
from .sources import SourceError, Track

AUDIO_EXT = {".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wav", ".aac"}
STAGING = ".telechargement"
FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(s: str) -> str:
    return re.sub(r"\s+", " ", FORBIDDEN.sub("", s)).strip(" .") or "sans titre"


def ffmpeg_location():
    """None si ffmpeg est dans le PATH, sinon le binaire fourni par imageio-ffmpeg."""
    if shutil.which("ffmpeg"):
        return None
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def friendly_error(e) -> str:
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e))
    low = msg.lower()
    rules = [
        ("drm", "Protégé par DRM (SoundCloud Go+) : téléchargement impossible"),
        ("private video", "Vidéo privée"),
        ("sign in to confirm your age", "Vidéo réservée aux adultes (connexion requise)"),
        ("confirm you’re not a bot", "YouTube demande une vérification anti-robot"),
        ("not made this video available in your country", "Bloquée dans ton pays"),
        ("not available in your country", "Bloquée dans ton pays"),
        ("video unavailable", "Vidéo indisponible ou supprimée"),
        ("has been removed", "Vidéo supprimée"),
        ("copyright", "Bloquée pour raison de droits d'auteur"),
        ("http error 429", "Trop de requêtes : YouTube/SoundCloud limite temporairement"),
        ("http error 403", "Accès refusé (403) : limite temporaire du site, réessaie dans quelques minutes"),
        ("http error 404", "Titre introuvable (404)"),
        ("ffmpeg", "ffmpeg est introuvable ou a échoué"),
        ("unable to download", "Téléchargement impossible (problème réseau ?)"),
        ("urlopen error", "Pas de connexion internet"),
        ("geo", "Bloquée dans ton pays"),
    ]
    for needle, text in rules:
        if needle in low:
            return text
    lines = [l for l in msg.strip().splitlines() if l.strip()]
    return (lines[-1] if lines else "Erreur inconnue")[:160]


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    i = 1
    while True:
        p = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not p.exists():
            return p
        i += 1


def tag_title_from_filename(path: Path):
    """Champ Titre = nom du fichier (« ARTISTE - TITRE »), tout le reste vide (sauf la pochette).
    C'est ce que Rekordbox affiche dans la colonne Titre."""
    title = path.stem
    try:
        if path.suffix.lower() == ".mp3":
            from mutagen.id3 import ID3, TIT2, ID3NoHeaderError
            try:
                tags = ID3(str(path))
            except ID3NoHeaderError:
                tags = ID3()
            for k in [k for k in tags.keys() if not k.startswith("APIC")]:
                del tags[k]
            tags.add(TIT2(encoding=1, text=title))
            tags.save(str(path), v2_version=3)   # ID3v2.3 : accents bien lus par Rekordbox
        elif path.suffix.lower() == ".m4a":
            from mutagen.mp4 import MP4
            f = MP4(str(path))
            cover = f.tags.get("covr") if f.tags else None
            f.delete()
            f = MP4(str(path))
            f["\xa9nam"] = [title]
            if cover:
                f["covr"] = cover
            f.save()
    except Exception:
        pass  # les balises sont un bonus, jamais bloquantes


class Engine:
    """Emet des événements via emit(kind, **data) ; thread-safe côté appelant."""

    def __init__(self, cfg: dict, emit, cancel: threading.Event):
        self.cfg, self.emit, self.cancel = cfg, emit, cancel

    # ----------------------------------------------------------- public
    def run(self, url: str):
        try:
            self._run(url)
        except SourceError as e:
            self.emit("fatal", message=str(e))
        except Exception as e:  # filet de sécurité : jamais de crash silencieux
            self.emit("fatal", message=f"Erreur inattendue : {e}")

    # ----------------------------------------------------------- interne
    def _run(self, url):
        self.emit("status", text="Analyse du lien…")
        known_cache = {}

        def known(name, key):
            if "archive" not in known_cache:
                known_cache["archive"] = Archive(self._dest_for(name))
            return known_cache["archive"].has(key)

        pl = sources.resolve(url.strip(), lambda d, n: self.emit("analyse", done=d, total=n), known)

        dest = self._dest_for(pl.name)
        dest.mkdir(parents=True, exist_ok=True)
        self.dest = dest
        self.staging = dest / STAGING
        self.staging.mkdir(exist_ok=True)

        archive = Archive(dest)
        self.emit("playlist", name=pl.name or "Titre seul", source=pl.source,
                  folder=str(dest), warning=pl.warning,
                  tracks=[dict(key=t.key, label=t.label) for t in pl.tracks])

        # un éventuel reste d'une session interrompue est rangé d'abord
        self._finalize({})

        todo, skipped = [], 0
        for t in pl.tracks:
            if archive.has(t.key):
                skipped += 1
                self.emit("track", key=t.key, state="skipped", text="Déjà téléchargé")
            elif t.error and t.source == "soundcloud" and self.cfg.get("youtube_fallback", True):
                t.yt_only = True   # inutile d'insister sur SoundCloud : on cherche sur YouTube
                todo.append(t)
            elif t.error:
                self.emit("track", key=t.key, state="failed", text=t.error)
            else:
                todo.append(t)
        failed = {t.key: (t, t.error) for t in pl.tracks
                  if t.error and not archive.has(t.key) and t not in todo}

        self.emit("status", text=f"{len(todo)} nouveau(x) titre(s) à télécharger")
        done = {}   # key -> (track, dossier temporaire)

        def work(t: Track):
            if self.cancel.is_set():
                return
            self.emit("track", key=t.key, state="downloading", text="Téléchargement…", progress=0)
            try:
                try:
                    tdir = self._download_with_retry(t)
                except DownloadCancelled:
                    raise
                except Exception as first:
                    # plan B : SoundCloud a échoué (403, DRM...) -> on cherche le même titre sur YouTube
                    if t.source != "soundcloud" or t.yt_only or not self.cfg.get("youtube_fallback", True):
                        raise
                    self.emit("track", key=t.key, state="downloading", text="Échec SoundCloud, recherche sur YouTube…")
                    t.yt_only = True
                    try:
                        tdir = self._download_with_retry(t)
                    except DownloadCancelled:
                        raise
                    except Exception as second:
                        raise RuntimeError(f"{friendly_error(first)} · YouTube : {friendly_error(second)}")
                t.via_yt = t.yt_only and t.source != "youtube"
                archive.add(t.key, t.label)
                done[t.key] = (t, tdir)
                self.emit("track", key=t.key, state="downloaded",
                          text="Téléchargé via YouTube" if t.via_yt else "Téléchargé", progress=100)
            except DownloadCancelled:
                self.emit("track", key=t.key, state="pending", text="Annulé")
            except Exception as e:
                reason = str(e) if str(e).count(" · YouTube : ") else friendly_error(e)
                failed[t.key] = (t, reason)
                self.emit("track", key=t.key, state="failed", text=reason)
                self.emit("log", text=f"❌ {t.label} — {reason}")

        with ThreadPoolExecutor(max_workers=2 if pl.source == "soundcloud" else max(1, int(self.cfg["workers"]))) as pool:
            list(pool.map(work, todo))

        self._finalize(done)

        self.emit("done", ok=len(done), skipped=skipped, cancelled=self.cancel.is_set(),
                  failed=[dict(label=t.label, reason=r) for t, r in failed.values()],
                  folder=str(dest))
        if failed:
            lines = [f"{t.label}  |  {r}  |  {t.url or t.key}" for t, r in failed.values()]
            (dest / "erreurs.txt").write_text("\n".join(lines), "utf-8")
        else:
            (dest / "erreurs.txt").unlink(missing_ok=True)

    def _download_with_retry(self, t: Track) -> Path:
        """SoundCloud/YouTube renvoient 403/429 quand on va trop vite : on patiente puis on retente."""
        for attempt in range(3):
            try:
                return self._download(t)
            except DownloadCancelled:
                raise
            except Exception as e:
                msg = str(e).lower()
                if attempt < 2 and ("http error 403" in msg or "http error 429" in msg):
                    self.emit("track", key=t.key, state="downloading", text="Pause anti-limite, on retente…")
                    if self.cancel.wait(10 * (attempt + 1)):
                        raise DownloadCancelled()
                    continue
                raise

    def _dest_for(self, name) -> Path:
        dest = Path(self.cfg["dest"]).expanduser()
        if self.cfg["subfolder"] and name:
            dest = dest / safe_name(name)
        return dest

    # --- téléchargement d'un titre
    def _download(self, t: Track) -> Path:
        tdir = self.staging / hashlib.md5(t.key.encode()).hexdigest()[:10]
        shutil.rmtree(tdir, ignore_errors=True)
        tdir.mkdir(parents=True)

        url = self._match_youtube(t) if (t.source == "spotify" or t.yt_only) else t.url
        fmt = self.cfg["format"]
        codec = "m4a" if fmt == "m4a" else "mp3"
        opts = {
            "format": "bestaudio/best",
            "outtmpl": str(tdir / (safe_name(t.label) + ".%(ext)s")),
            "noplaylist": True,
            "logger": sources.SilentLogger(),
            "noprogress": True,
            "retries": 3,
            "concurrent_fragment_downloads": 4,   # flux HLS/DASH téléchargés par morceaux en parallèle
            "http_chunk_size": 10 * 1024 * 1024,  # évite le bridage de débit de YouTube
            "writethumbnail": True,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": codec, "preferredquality": "320"},
                {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
                {"key": "EmbedThumbnail"},
            ],
            # aucune balise artiste/titre : seul le nom du fichier porte l'information
            "postprocessor_args": {"extractaudio": ["-map_metadata", "-1"]},
            "progress_hooks": [lambda d, k=t.key: self._progress(k, d)],
        }
        loc = ffmpeg_location()
        if loc:
            opts["ffmpeg_location"] = loc
        with YoutubeDL(opts) as ydl:
            ydl.download([url])

        audio = [p for p in tdir.iterdir() if p.suffix.lower() in AUDIO_EXT]
        if not audio:
            raise RuntimeError("Aucun fichier audio produit")
        return tdir

    def _progress(self, key, d):
        if self.cancel.is_set():
            raise DownloadCancelled()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                self.emit("track", key=key, state="downloading", text="Téléchargement…",
                          progress=int(d["downloaded_bytes"] * 100 / total))
        elif d.get("status") == "finished":
            self.emit("track", key=key, state="downloading", text="Conversion…", progress=100)

    def _match_youtube(self, t: Track) -> str:
        """Spotify ne se télécharge pas : on cherche le même titre sur YouTube."""
        q = f"ytsearch5:{t.artist} - {t.title}"
        with YoutubeDL({"logger": sources.SilentLogger(), "extract_flat": True}) as ydl:
            res = ydl.extract_info(q, download=False)
        cands = [e for e in (res or {}).get("entries", []) if e and e.get("id")]
        if not cands:
            raise RuntimeError("Aucun résultat trouvé sur YouTube")
        if t.duration:  # sans durée connue, on prend le premier résultat faute de mieux
            cands = [e for e in cands if e.get("duration") and abs(e["duration"] - t.duration) <= 20]
            if not cands:
                raise RuntimeError("Aucune version fiable trouvée sur YouTube (durée différente)")
            cands.sort(key=lambda e: abs(e["duration"] - t.duration))
        return f"https://www.youtube.com/watch?v={cands[0]['id']}"

    # --- renommage + rangement
    def _finalize(self, done: dict):
        files_exist = any(p.suffix.lower() in AUDIO_EXT for p in self.staging.rglob("*"))
        if not files_exist:
            shutil.rmtree(self.staging, ignore_errors=True)
            self.staging.mkdir(exist_ok=True)
            return
        if self.cfg["rename"]:
            self.emit("status", text="Renommage avec SmartFileRenamer…")
            ok, out = renamer.rename_folder(self.staging, self.cfg.get("renamer_path", ""))
            self.emit("log", text=("✨ Renommage terminé" if ok else f"⚠️ {out.strip()[:200]}"))
        moved = {}
        for sub in [p for p in self.staging.iterdir() if p.is_dir()]:
            for f in sub.iterdir():
                if f.suffix.lower() in AUDIO_EXT:
                    target = _unique(self.dest / f.name)
                    shutil.move(str(f), target)
                    tag_title_from_filename(target)
                    moved[sub] = target.name
        for key, (t, tdir) in done.items():
            if tdir in moved:
                self.emit("track", key=key, state="done", text=moved[tdir] + ("  (via YouTube)" if t.via_yt else ""))
        shutil.rmtree(self.staging, ignore_errors=True)
        self.staging.mkdir(exist_ok=True)

"""Analyse d'un lien (YouTube / Spotify / SoundCloud) -> liste de titres."""

import json
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

from yt_dlp import YoutubeDL

SOURCES = ("youtube", "spotify", "soundcloud")


class SilentLogger:
    """yt-dlp n'écrit rien dans la console (pythonw n'en a pas)."""
    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


class SourceError(Exception):
    """Erreur lisible par l'utilisateur."""


@dataclass
class Track:
    key: str                      # identifiant stable, sert à l'archive anti-doublon
    artist: str
    title: str
    source: str
    url: Optional[str] = None     # lien direct (youtube / soundcloud)
    duration: Optional[float] = None  # secondes (utile pour le match Spotify)
    error: Optional[str] = None   # titre déjà connu comme indisponible
    yt_only: bool = False         # à chercher directement sur YouTube (plan B)
    via_yt: bool = False          # a finalement été téléchargé depuis YouTube

    @property
    def label(self):
        return f"{self.artist} - {self.title}" if self.artist else self.title


@dataclass
class Playlist:
    name: Optional[str]
    source: str
    tracks: list = field(default_factory=list)
    warning: Optional[str] = None


def detect_source(url: str):
    u = url.lower()
    if "youtube.com" in u or "youtu.be" in u or "music.youtube.com" in u:
        return "youtube"
    if "spotify.com" in u or u.startswith("spotify:"):
        return "spotify"
    if "soundcloud.com" in u or "on.soundcloud.com" in u:
        return "soundcloud"
    return None


def split_artist_title(title: str, uploader: str = ""):
    """'Artiste - Titre' si présent dans le titre, sinon uploader comme artiste."""
    title = (title or "").strip()
    m = re.match(r"^(.+?)\s+[-–—]\s+(.+)$", title)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    artist = re.sub(r"\s*-\s*Topic$", "", uploader or "", flags=re.I).strip()
    return artist, title


def resolve(url: str, progress=None, known=None) -> Playlist:
    source = detect_source(url)
    if source is None:
        raise SourceError("Ce lien n'est ni YouTube, ni Spotify, ni SoundCloud.")
    if source == "spotify":
        return _resolve_spotify(url)
    return _resolve_ytdlp(url, source, progress, known)


# --------------------------------------------------------------- yt-dlp

def _resolve_ytdlp(url, source, progress=None, known=None) -> Playlist:
    opts = {
        "extract_flat": "in_playlist",
        "logger": SilentLogger(),
        "skip_download": True,
        "ignoreerrors": True,
    }
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        raise SourceError(f"Impossible de lire ce lien : {_short(e)}")
    if not info:
        raise SourceError("Lien introuvable, privé ou vide.")

    entries = info.get("entries")
    if entries is None:  # un seul titre
        entries, name = [info], None
    else:
        name = info.get("title")
        entries = list(entries)

    # SoundCloud : le mode « flat » ne renvoie ni titre ni artiste -> on résout chaque titre.
    # Un titre qui échoue est gardé (en erreur) au lieu de disparaître en silence.
    if source == "soundcloud" and info.get("entries") is not None:
        # les titres déjà téléchargés (archive) ne sont pas ré-analysés : relance quasi instantanée
        def is_known(e):
            return bool(e and known and known(name, f"soundcloud:{e.get('id')}"))

        light = {id(e): _soundcloud_light(e) for e in entries if is_known(e)}
        total, count, lock = len(entries) - len(light), [0], threading.Lock()

        def detail(e):
            if id(e) in light:
                return light[id(e)]
            r = _soundcloud_detail(e)
            with lock:
                count[0] += 1
                if progress:
                    progress(count[0], total)
            return r

        if progress and total:
            progress(0, total)
        with ThreadPoolExecutor(max_workers=3) as pool:
            entries = list(pool.map(detail, entries))

    tracks = []
    for e in entries:
        if not e:
            continue
        tid = e.get("id") or e.get("url")
        title = e.get("title") or ""
        uploader = e.get("uploader") or e.get("channel") or e.get("artist") or ""
        entry_url = e.get("webpage_url") or e.get("url")
        if source == "youtube" and e.get("id"):
            entry_url = f"https://www.youtube.com/watch?v={e['id']}"
        artist, clean_title = split_artist_title(title, uploader)
        t = Track(
            key=f"{source}:{tid}",
            artist=artist,
            title=clean_title or str(tid),
            source=source,
            url=entry_url,
            duration=e.get("duration"),
            error=e.get("_error"),
        )
        if re.match(r"^\[(private|deleted) video\]$", title.strip(), re.I):
            t.error = "Vidéo privée ou supprimée"
        tracks.append(t)

    if not tracks:
        raise SourceError("Aucun titre trouvé dans ce lien.")
    pl = Playlist(name=name, source=source, tracks=tracks)
    expected = info.get("playlist_count") or 0
    if expected > len(tracks):
        pl.warning = (f"{source.capitalize()} annonce {expected} titres mais n'en donne que {len(tracks)} "
                      "(titres supprimés, privés ou masqués).")
    return pl


def _soundcloud_detail(flat):
    """Infos complètes d'un titre SoundCloud ; en cas d'échec, une entrée marquée en erreur."""
    if not flat:
        return None
    url = flat.get("url") or flat.get("webpage_url")
    reason = "Titre indisponible"
    for attempt in range(3):
        try:
            # ignore_no_formats_error : on récupère quand même le vrai titre des pistes protégées (DRM)
            with YoutubeDL({"logger": SilentLogger(), "skip_download": True, "noplaylist": True,
                            "ignore_no_formats_error": True}) as ydl:
                full = ydl.extract_info(url, download=False)
            if full:
                formats = full.get("formats") or []
                if not any(not f.get("has_drm") for f in formats):
                    full["_error"] = "Protégé par DRM (SoundCloud Go+) : téléchargement impossible"
                return full
            break
        except Exception as e:
            reason = _short(e)
            if "403" in reason or "429" in reason:   # limite temporaire : on patiente puis on retente
                time.sleep(5 * (attempt + 1))
                continue
            break
    entry = _soundcloud_light(flat)
    entry["_error"] = reason
    return entry


def _soundcloud_light(flat):
    """Entrée minimale (nom déduit du lien) sans requête réseau."""
    url = flat.get("url") or flat.get("webpage_url") or ""
    slug = url.rstrip("/").split("/")[-1].replace("-", " ").title()
    owner = (url.split("soundcloud.com/")[-1].split("/")[0]).replace("-", " ").title()
    return {"id": flat.get("id"), "title": slug or str(flat.get("id")), "uploader": owner, "url": url}

# --------------------------------------------------------------- Spotify

_SPOTIFY_RE = re.compile(
    r"(?:open\.spotify\.com/(?:intl-[a-z]+/)?|spotify:)(playlist|album|track|artist)[/:]([A-Za-z0-9]+)"
)


def _resolve_spotify(url) -> Playlist:
    m = _SPOTIFY_RE.search(url)
    if not m:
        raise SourceError("Lien Spotify non reconnu.")
    kind, sid = m.groups()
    if kind == "artist":
        raise SourceError("Les pages d'artiste ne sont pas supportées : utilise une playlist, un album ou un titre.")

    req = urllib.request.Request(
        f"https://open.spotify.com/embed/{kind}/{sid}",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    try:
        html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
        data = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S).group(1)
        entity = json.loads(data)["props"]["pageProps"]["state"]["data"]["entity"]
    except Exception as e:
        raise SourceError(f"Impossible de lire la page Spotify (playlist privée ?) : {_short(e)}")

    raw = entity.get("trackList") or [entity]
    tracks = []
    for it in raw:
        tid = (it.get("uri") or "").split(":")[-1] or it.get("id")
        artist = it.get("subtitle") or ", ".join(a.get("name", "") for a in it.get("artists", []))
        dur = it.get("duration")
        tracks.append(Track(
            key=f"spotify:{tid}",
            artist=(artist or "").replace("\xa0", " ").strip(),
            title=(it.get("title") or it.get("name") or "").strip(),
            source="spotify",
            duration=dur / 1000 if dur else None,
        ))
    if not tracks:
        raise SourceError("Aucun titre trouvé dans ce lien Spotify.")

    pl = Playlist(name=entity.get("title") or entity.get("name") if kind != "track" else None,
                  source="spotify", tracks=tracks)
    if kind == "playlist" and len(tracks) >= 100:
        pl.warning = ("Spotify ne donne que les 100 premiers titres d'une playlist : "
                      "les suivants ne seront pas téléchargés.")
    return pl


def _short(e) -> str:
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).strip().splitlines()
    return (msg[-1] if msg else repr(e))[:200]

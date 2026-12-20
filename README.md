# Playlist Downloader

Télécharge des playlists **YouTube**, **Spotify** et **SoundCloud** en MP3 (ou M4A), avec une interface colorée.

## Lancer

Double-clic sur **`start.bat`**. La première fois, il installe tout seul (Python 3 requis) ; ensuite il ouvre directement la fenêtre. `yt-dlp` est mis à jour à chaque lancement.

## Installeur autonome (Windows)

Pour installer sur une autre machine sans rien préparer : onglet **Actions > Build installer > Run workflow** du dépôt GitHub (option « release » pour publier l'installeur dans les Releases), puis télécharger `PlaylistDownloader-Setup-<version>.exe` (artefact du run). L'assistant d'installation :
- télécharge et installe Python (vérifié par SHA-256) uniquement si aucun Python 3.10-3.13 avec Tk n'est présent — sans droits administrateur ;
- crée l'environnement et télécharge `yt-dlp`, `ffmpeg`, etc. ;
- embarque SmartFileRenamer (`smartFileRenamer/`, copie du projet d'origine) ;
- crée les raccourcis (menu Démarrer, bureau en option) ; la désinstallation retire tout, Python privé compris.

L'installeur n'est pas signé : Windows SmartScreen peut afficher un avertissement (« Informations complémentaires > Exécuter quand même »).

## Version macOS

Onglet **Actions > Build macOS app > Run workflow** : produit deux `.dmg` (Apple Silicon et Intel), à télécharger dans les artefacts du run ou, avec l'option « release », dans les Releases. L'appli embarque tout (Python, ffmpeg, yt-dlp, SmartFileRenamer). Elle n'est pas signée par Apple : au premier lancement, clic droit > Ouvrir (voir `LISEZ-MOI.txt` dans le `.dmg`). Pour obtenir un yt-dlp plus récent, relancer le workflow.

## Utilisation

1. Colle le lien d'une playlist, d'un album ou d'un titre.
2. Choisis le dossier de destination (par défaut `Musique\Playlists`).
3. Clique sur **C'est parti !**

## Fonctionnement

- **Sans numéro** : les fichiers sont nommés `ARTISTE - TITRE.mp3`.
- **Pas de doublons** : chaque dossier de playlist contient un `.archive.json` qui mémorise les titres déjà téléchargés (par identifiant, donc même si tu les renommes ou les déplaces). Relancer le même lien ne télécharge que les nouveautés.
- **Erreurs** : les titres en échec passent en rouge avec la raison (privé, bloqué dans ton pays, introuvable…), un bandeau les résume, et un fichier `erreurs.txt` est écrit dans le dossier. Ils ne sont pas archivés : **Réessayer** les retente.
- **SmartFileRenamer** : après le téléchargement, les nouveaux fichiers (et seulement eux) sont renommés avec `..\smart-file-renamer-main\main.py`. Chemin personnalisable via `renamer_path` dans `config.json`.

## Spotify

Spotify protège ses flux : le programme lit la liste des titres (artiste, titre, durée), puis retrouve chacun sur YouTube en vérifiant que la durée correspond (±20 s). Limites : 100 titres maximum par playlist (limite de Spotify sans compte), playlists publiques uniquement, et un titre sans version fiable sur YouTube est signalé en erreur.

## Structure

- `start.bat` : installation + lancement
- `app.py` : point d'entrée (écrit `crash.log` en cas de plantage)
- `pldl/gui.py` : interface · `engine.py` : téléchargement · `sources.py` : analyse des liens · `archive.py` : anti-doublons · `renamer.py` : SmartFileRenamer · `config.py` : réglages

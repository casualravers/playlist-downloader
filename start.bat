@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Playlist Downloader

rem --- 1+2. Environnement local (.venv) cree une seule fois ; Python n'est cherche que dans ce cas
if not exist ".venv\Scripts\python.exe" (
    set "PY="
    where py >nul 2>nul && set "PY=py -3"
    if not defined PY (where python >nul 2>nul && set "PY=python")
    if not defined PY (
        echo [ERREUR] Python 3 est introuvable.
        echo Installe-le depuis https://www.python.org/downloads/ ^(coche "Add python.exe to PATH"^) puis relance start.bat.
        pause
        exit /b 1
    )
    echo Premiere installation, ca peut prendre une minute...
    !PY! -m venv .venv
    if errorlevel 1 ( echo [ERREUR] Creation de l'environnement impossible. & pause & exit /b 1 )
)

rem --- 3. Dependances : reinstallees seulement si requirements.txt a change
fc /b requirements.txt .venv\requirements.installed >nul 2>nul
if errorlevel 1 (
    echo Installation des composants...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
    if errorlevel 1 ( echo [ERREUR] Installation impossible. Verifie ta connexion internet. & pause & exit /b 1 )
    copy /y requirements.txt .venv\requirements.installed >nul
)

rem --- 4. yt-dlp est mis a jour au plus une fois par jour (les sites changent souvent) ; sans internet, on continue
set "UPD=1"
if exist ".venv\yt-dlp.stamp" ( forfiles /p ".venv" /m yt-dlp.stamp /d -1 >nul 2>nul || set "UPD=" )
if defined UPD (
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -U yt-dlp >nul 2>nul
    echo.>".venv\yt-dlp.stamp"
)

rem --- 5. Lancement sans fenetre noire
start "" ".venv\Scripts\pythonw.exe" app.py
exit /b 0

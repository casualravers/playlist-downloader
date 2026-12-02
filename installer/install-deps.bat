@echo off
rem Appele par l'installeur : prepare l'environnement (.venv) et telecharge les dependances.
rem Argument 1 : chemin de python.exe a utiliser.
setlocal
cd /d "%~dp0"
set "PY=%~1"
echo [%date% %time%] Python : %PY%

if not exist smartFileRenamer\main.py ( echo SmartFileRenamer manquant & exit /b 4 )

"%PY%" -m venv .venv || exit /b 1
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --retries 5 -r requirements.txt || exit /b 2
".venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, '.'); import tkinter, yt_dlp, mutagen, tinytag, imageio_ffmpeg, pldl.engine; imageio_ffmpeg.get_ffmpeg_exe()" || exit /b 3
copy /y requirements.txt .venv\requirements.installed >nul
echo OK
exit /b 0

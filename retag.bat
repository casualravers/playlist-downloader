@echo off
rem Glisse un dossier de musiques sur ce fichier : le champ Titre devient "ARTISTE - TITRE" (nom du fichier).
cd /d "%~dp0"
if "%~1"=="" ( echo Glisse un dossier sur retag.bat. & pause & exit /b 1 )
".venv\Scripts\python.exe" -c "import sys; sys.path.insert(0,'.'); from pathlib import Path; from pldl.engine import tag_title_from_filename as t; n=0
for p in Path(sys.argv[1]).rglob('*'):
    if p.suffix.lower() in ('.mp3','.m4a'): t(p); n+=1
print(n, 'fichier(s) mis a jour')" "%~1"
pause

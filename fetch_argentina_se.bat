@echo off
rem Henter SEs brønnproduksjon og frakkingdata for argentina.html (se fetch_argentina_se.py).
rem Dobbeltklikk på filen. Den kjører i mappen den ligger i (repoets rotmappe).
chcp 65001 >nul
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
where %PY% >nul 2>nul || (
  echo Fant ikke Python. Installer Python fra python.org: velg "Install Now" med
  echo "Add python.exe to PATH" avhuket (krever ikke administrator^), og prov igjen.
  pause
  exit /b 1
)
echo Installerer/sjekker requests ...
%PY% -m pip install --user --quiet --disable-pip-version-check requests
if errorlevel 1 (
  echo.
  echo Klarte ikke a installere requests. Kopier meldingene over og send dem til Claude.
  pause
  exit /b 1
)
echo.
%PY% fetch_argentina_se.py %*
echo.
echo Ferdig. Filene ligger i mappen data. Trykk en tast for a lukke vinduet.
pause >nul

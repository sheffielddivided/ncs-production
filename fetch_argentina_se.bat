@echo off
rem Henter SEs brønnproduksjon og frakkingdata for argentina.html (se fetch_argentina_se.py).
rem Dobbeltklikk på filen. Den kjører i mappen den ligger i (repoets rotmappe).
chcp 65001 >nul
cd /d "%~dp0"
echo Installerer/sjekker requests ...
py -m pip install --quiet --disable-pip-version-check requests
if errorlevel 1 (
  echo.
  echo Fant ikke Python. Installer Python fra python.org (huk av "Add python.exe to PATH") og prov igjen.
  pause
  exit /b 1
)
echo.
py fetch_argentina_se.py %*
echo.
echo Ferdig. Les meldingene over, og trykk en tast for a lukke vinduet.
pause >nul

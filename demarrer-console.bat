@echo off
REM Ouvre la console Image Finder (fenetre unique, sans fenetre noire).
cd /d "%~dp0"

set "LANCEUR="
if exist "%SystemRoot%\pyw.exe" set "LANCEUR=%SystemRoot%\pyw.exe"
if not defined LANCEUR if exist "C:\Python314\pythonw.exe" set "LANCEUR=C:\Python314\pythonw.exe"
if not defined LANCEUR where pythonw.exe >nul 2>&1 && set "LANCEUR=pythonw.exe"

if not defined LANCEUR (
  echo python introuvable : installez Python puis relancez.
  pause
  exit /b 1
)

start "" "%LANCEUR%" "%~dp0console.py"

REM Filet de securite : si la fenetre n'apparait pas, relancer en visible.
timeout /t 6 /nobreak >nul
powershell -NoProfile -Command "if (-not (Get-Process pythonw,pyw -ErrorAction SilentlyContinue)) { exit 1 } else { exit 0 }" >nul 2>&1
if errorlevel 1 (
  echo La fenetre ne s'est pas ouverte : lancement en mode visible...
  python "%~dp0console.py"
  pause
)

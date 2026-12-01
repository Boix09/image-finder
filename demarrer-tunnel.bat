@echo off
REM Ouvre Image Finder sur Internet (telephone, autre PC) via un tunnel.
cd /d "%~dp0"

if "%IMAGE_FINDER_WEB_PASSWORD%"=="" (
  for /f %%p in ('python -c "import secrets;print(secrets.token_urlsafe(9))"') do set IMAGE_FINDER_WEB_PASSWORD=%%p
  echo Mot de passe de cette session : %IMAGE_FINDER_WEB_PASSWORD%
  echo.
)

echo [1/2] Interface locale...
start "Image Finder" cmd /k python web_app.py --port 8420 --password "%IMAGE_FINDER_WEB_PASSWORD%"
timeout /t 5 >nul

echo [2/2] Tunnel public...
python tunnel.py --port 8420
pause

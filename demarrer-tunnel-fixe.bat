@echo off
REM Adresse FIXE : https://images.letserver.dpdns.org
REM Tunnel Cloudflare nomme "imagefinder" (cree une fois, autorisation enregistree).
cd /d "%~dp0"

if "%IMAGE_FINDER_WEB_PASSWORD%"=="" (
  for /f %%p in ('python -c "import secrets;print(secrets.token_urlsafe(9))"') do set IMAGE_FINDER_WEB_PASSWORD=%%p
  echo Mot de passe de cette session : %IMAGE_FINDER_WEB_PASSWORD%
  echo.
)

echo [1/2] Interface locale sur 8420...
start "Image Finder" cmd /k python web_app.py --port 8420 --password "%IMAGE_FINDER_WEB_PASSWORD%"
timeout /t 6 >nul

echo [2/2] Tunnel Cloudflare nomme...
echo Adresse fixe : https://images.letserver.dpdns.org
cloudflared tunnel --config "%USERPROFILE%\.cloudflared\config-imagefinder.yml" run imagefinder
pause

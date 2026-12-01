@echo off
REM Lance Image Finder pour un acces depuis le telephone (Wi-Fi ou Tailscale).
cd /d "%~dp0"

if "%IMAGE_FINDER_WEB_PASSWORD%"=="" (
  for /f %%p in ('python -c "import secrets;print(secrets.token_urlsafe(9))"') do set IMAGE_FINDER_WEB_PASSWORD=%%p
  echo Mot de passe genere pour cette session : %IMAGE_FINDER_WEB_PASSWORD%
  echo   (definissez IMAGE_FINDER_WEB_PASSWORD pour en choisir un autre)
  echo.
)

echo Demarrage de l'interface sur toutes les interfaces reseau...
echo Identifiants : utilisateur "imagefinder", mot de passe ci-dessus.
echo.
python web_app.py --host 0.0.0.0 --port 8420
pause

@echo off
REM Met a jour Image Finder depuis GitHub, sans toucher aux donnees locales.
cd /d "%~dp0"

if not exist ".git" (
  echo Ce dossier n'est pas un depot git.
  echo Pour une premiere installation :
  echo   git clone https://github.com/Boix09/image-finder.git
  pause
  exit /b 1
)

echo Version avant : & type VERSION
echo.
echo Recuperation des mises a jour...
git pull --ff-only
if errorlevel 1 (
  echo.
  echo Le pull a echoue. Si tu as modifie des fichiers du code :
  echo   git stash  ^&^&  git pull --ff-only  ^&^&  git stash pop
  pause
  exit /b 1
)

echo.
echo Version apres : & type VERSION
echo.
echo Pense a redemarrer l'interface : tout-arreter.bat puis start.bat
pause

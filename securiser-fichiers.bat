@echo off
REM Restreint la lecture des fichiers sensibles au compte Windows courant.
REM (Empreintes de mots de passe, sessions, journal de securite.)
cd /d "%~dp0"

for %%f in (web_users.json web_config.json .state) do (
  if exist "%%f" (
    icacls "%%f" /inheritance:r /grant:r "%USERNAME%:(OI)(CI)F" /grant:r "SYSTEM:(OI)(CI)F" /grant:r "Administrateurs:(OI)(CI)F" >nul 2>&1
    if errorlevel 1 (
      echo   ECHEC  %%f
    ) else (
      echo   OK     %%f
    )
  )
)

echo.
echo Seul ton compte Windows (plus SYSTEM et Administrateurs) peut lire ces fichiers.
pause

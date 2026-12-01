@echo off
REM Restreint la lecture des fichiers sensibles au compte Windows courant
REM (plus SYSTEM et Administrateurs). Aucun autre compte du PC ne peut plus
REM lire les empreintes de mots de passe, les sessions ni le journal surete.
REM
REM Ne demande PAS les droits administrateur : icacls ne touche que la liste
REM d'acces (DACL), jamais le journal d'audit (SACL, qui exige SeSecurityPrivilege).
REM Ne pas remplacer par Set-Acl : ca echoue avec "privilege SeSecurityPrivilege requis".
REM
REM Regle importante : sur un FICHIER, jamais (OI)(CI) dans la regle, sinon le
REM fichier perd le droit de suppression et os.replace echoue (ecriture cassee).
cd /d "%~dp0"

setlocal enabledelayedexpansion
set "ECHEC=0"

echo Restriction des fichiers sensibles...
echo.

for %%f in (web_users.json web_config.json provider_weights.json) do (
  if exist "%%f" (
    icacls "%%f" /inheritance:r /grant:r "%USERNAME%:(F)" /grant:r "SYSTEM:(F)" /grant:r "Administrateurs:(F)" >nul 2>&1
    if errorlevel 1 (
      echo   ECHEC  %%f
      set "ECHEC=1"
    ) else (
      echo   OK     %%f
    )
  )
)

if exist ".state" (
  icacls ".state" /inheritance:r /grant:r "%USERNAME%:(OI)(CI)(F)" /grant:r "SYSTEM:(OI)(CI)(F)" /grant:r "Administrateurs:(OI)(CI)(F)" >nul 2>&1
  if errorlevel 1 (
    echo   ECHEC  .state
    set "ECHEC=1"
  ) else (
    echo   OK     .state
  )
)

echo.
echo Comptes Windows autorises a lire web_users.json :
powershell -NoProfile -Command "(Get-Acl 'web_users.json').Access | ForEach-Object { '   - ' + $_.IdentityReference.Value }" 2>nul

echo.
echo Verification : le programme doit toujours pouvoir enregistrer un compte...
python -c "import json,pathlib,sys; p=pathlib.Path('web_users.json'); d=json.loads(p.read_text(encoding='utf-8')); p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8'); print('   Ecriture : OK')" 2>&1 | findstr /C:"Ecriture : OK"
if errorlevel 1 (
  echo   ECHEC d'ecriture : restauration des droits d'origine...
  icacls "web_users.json" /reset >nul 2>&1
  icacls "web_config.json" /reset >nul 2>&1
  icacls ".state" /reset >nul 2>&1
  echo   Droits restaures. Signale-le, l'application reste utilisable.
  set "ECHEC=1"
)

echo.
if "%ECHEC%"=="1" (
  echo TERMINE AVEC ERREUR - lis les lignes ci-dessus.
) else (
  echo TERMINE : seul ton compte Windows peut lire ces fichiers.
)
pause

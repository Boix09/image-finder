@echo off
REM Arrete TOUT Image Finder : interface web, tunnel Cloudflare, fenetre console.
REM   tout-arreter.bat --liste   -> montre ce qui serait arrete, sans rien faire
cd /d "%~dp0"

set "LISTE=%1"
if /i "%LISTE%"=="--liste" (
  echo [mode liste] processus Image Finder actifs :
  powershell -NoProfile -Command ^
    "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'cloudflared.exe' -or (($_.Name -like 'python*') -and ($_.CommandLine -match 'web_app.py|tunnel.py|console.py')) } | ForEach-Object { Write-Output ('  ' + $_.Name + ' pid=' + $_.ProcessId) }"
  exit /b 0
)

echo Arret de l'interface, du tunnel et de la console...
powershell -NoProfile -Command ^
  "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'cloudflared.exe' -or (($_.Name -like 'python*') -and ($_.CommandLine -match 'web_app.py|tunnel.py|console.py')) } | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction Stop; Write-Output ('  arrete : ' + $_.Name + ' pid=' + $_.ProcessId) } catch { Write-Output ('  impossible : ' + $_.Name + ' pid=' + $_.ProcessId) } }"

echo.
echo Termine. Plus aucun acces depuis le telephone tant que tu ne relances pas.
ping -n 4 127.0.0.1 >nul

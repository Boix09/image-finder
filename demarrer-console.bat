@echo off
REM Ouvre la console Image Finder (fenetre unique, sans fenetre noire).
cd /d "%~dp0"
if exist "%SystemRoot%\pyw.exe" (
  start "" pyw.exe console.py
) else (
  start "" pythonw.exe console.py
)

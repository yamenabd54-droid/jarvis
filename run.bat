@echo off
chcp 65001 >nul
title J.A.R.V.I.S. Server
cd /d "%~dp0"
if not exist ".env" type nul > ".env"
rem Laptop kuehl halten: lokales KI-Modell entladen, falls Ollama installiert ist
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" stop qwen2.5:7b >nul 2>nul
rem Desktop-Verknuepfung (einmalig)
if not exist "%USERPROFILE%\Desktop\Jarvis.lnk" powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Jarvis.lnk');$s.TargetPath='%~dp0Start Jarvis.bat';$s.WorkingDirectory='%~dp0';$s.IconLocation='%~dp0jarvis.ico';$s.WindowStyle=7;$s.Save()"
rem Laeuft Jarvis schon? Dann nur das Fenster oeffnen.
curl -s -o nul http://localhost:8770/api/status
if not errorlevel 1 (
  start msedge --app=http://localhost:8770 --start-fullscreen
  exit
)
start "" cmd /c "timeout /t 3 >nul & start msedge --app=http://localhost:8770 --start-fullscreen"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0server.ps1"
echo.
echo Jarvis wurde beendet.
pause

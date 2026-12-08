@echo off
rem Jarvis Pixel HQ: starts the server (port 8780; this PC only; phones use private Tailscale) and opens the office.
rem python.exe (hidden window), not pythonw.exe: Windows Firewall lets python.exe in, so the phone can reach it.
cd /d "%~dp0.."
powershell -NoProfile -Command "if (-not (Get-NetTCPConnection -LocalPort 8780 -State Listen -ErrorAction SilentlyContinue)) { Start-Process -WindowStyle Hidden '%LOCALAPPDATA%\Programs\Python\Python313\python.exe' -ArgumentList '\"%~dp0server.py\"' -WorkingDirectory '%CD%' }"
timeout /t 3 >nul
type "%~dp0..\logs\hq_urls.txt"
start "" http://127.0.0.1:8780/

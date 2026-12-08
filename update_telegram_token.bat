@echo off
rem Opens the key window on TELEGRAM_TOKEN (same window as set_api_keys.bat)
powershell -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0set_api_keys.ps1" -Key TELEGRAM_TOKEN
if errorlevel 1 pause

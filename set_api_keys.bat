@echo off
powershell -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0set_api_keys.ps1"
if errorlevel 1 pause

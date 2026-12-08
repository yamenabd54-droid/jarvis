# Jarvis – Map (C:\Users\yamen\Jarvis)
- server.ps1 – all API routes: /api/chat, /api/action, /api/memory, /api/key, /api/live-config, /api/status, /api/reset. Sensitive routes need header X-Jarvis: 1
- static/index.html – whole frontend (orb, chat, memory, PTT, LIVE module, key box)
- run.bat – reads .env + mode.txt, creates desktop shortcut, opens Edge --app, starts server
- Start Jarvis.bat – wrapper that keeps the console open
- .env – GEMINI_API_KEY (written by /api/key). PROVIDER line is outdated; mode.txt wins
- mode.txt – "gemini" or "ollama"
- profile.md – Yamen's profile (German)
- memory.md – learned facts; [[REMEMBER: ...]] tags from Gemini get appended here
- server.py – old, unused
Back: [[00 Overview]]

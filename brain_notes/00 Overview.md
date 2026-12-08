# Jarvis – Overview
Personal voice assistant for Yamen (Stuttgart-Rohracker). Runs locally on his Windows laptop.
- Server: PowerShell HttpListener on http://localhost:8770 (server.ps1, no Python needed)
- UI: static/index.html – night-Stuttgart design, chat panel, memory panel, Talk (push-to-talk) + ⚡ LIVE
- Brain: Gemini API (mode.txt = "gemini"); fallback Ollama qwen2.5:7b (laptop gets hot -> avoid)
- LIVE: Gemini Live websocket, voice "Kore" (female), tools -> /api/action
- Memory: profile.md (who Yamen is) + memory.md (learned facts, backups in memory_backups/)
- Start: Desktop icon "Jarvis" -> run.bat -> Edge app mode
- Phone version: GitHub repo yamenabd54-droid/jarvis (PWA on GitHub Pages)
Languages: Arabic (Levantine), German, English.
See [[01 Map]], [[02 Decisions]], [[03 Status]].

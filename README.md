# JARVIS — Personal AI Voice Assistant

**Status:** Working  
**Author:** Mohamad Yamen Abdullah (Ultron Labs)  
**GitHub:** https://github.com/yamenabd54-droid/jarvis

## Overview
Personal AI voice assistant running on Windows PC with a web HQ and mobile interface. Supports local LLMs (Ollama) and cloud providers (Anthropic, Gemini, OpenRouter), voice synthesis (ElevenLabs / Edge-TTS), Telegram bot integration, automated social media publishing, and remote GPU rendering.

## Tech Stack
- **Backend:** Python, PowerShell (`server.ps1`), FastAPI / HTTP server
- **AI / Voice:** Ollama, Anthropic, Gemini, OpenRouter, ElevenLabs, Whisper
- **Integrations:** Telegram Bot API, YouTube, Instagram, TikTok, Remote Render Node

## Installation & Running
```powershell
cp .env.example .env
# Fill in your API keys inside .env
pip install -r requirements.txt
.\run.bat
```
Or start directly via `Start Jarvis.bat`.

## Environment Variables (Names Only)
See `.env.example` for the full list (48 variables), including:
- `PROVIDER`, `OLLAMA_MODEL`, `MODEL`
- `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `ELEVENLABS_API_KEY`
- `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`, `TRAP_BOT_TOKEN`
- `RENDER_NODE_URL`, `RENDER_NODE_TOKEN`
- `IG_USER_ID`, `IG_ACCESS_TOKEN`, `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`

## Screenshots
Place screenshots in `./screenshots/`.

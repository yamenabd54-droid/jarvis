# Jarvis project – instructions for Claude

## Project brain (Obsidian)
My notes for this project live in:
  C:\Users\yamen\Documents\Brain\Projects\Jarvis\

At the start of every session:
1. Read "00 Overview.md" and "03 Status.md" before anything else.
2. Check "02 Decisions.md" before suggesting changes to how things work.
3. Do not re-explore the codebase for facts already in these notes.

Keep notes short. Use [[wikilinks]] between notes.

Shared brain with Jarvis (read when Yamen refers to something he told Jarvis or an agent):
- Journal\YYYY-MM-DD.md in the notes folder: one line per chat with Lucy, Nour, Layla, Rania, Maya, Jarvis.
- Jarvis facts: C:\Users\yamen\Jarvis\memory.md. Agent chats: C:\Users\yamen\Jarvis\history\*.json.

## Rules
- Talk to me in Arabic (Levantine). Keep German terms (IHK, Gründungszuschuss ...) as they are.
- server.ps1 must stay ASCII-only and work on Windows PowerShell 5.1.
- Never send an email or message without showing me the full draft first.
- CRITICAL POLICY (changed by Yamen 2026-11-07): external video/image APIs (Higgsfield, Wan, Flux) are allowed ONLY through the Cost Gate: show the credit/EUR estimate first and wait for Yamen's explicit approval (Telegram button or HQ confirm) before EVERY paid call; cached clips are reused, never re-billed. Default pipeline stays the local MoneyPrinterTurbo at port 8090 via jarvis_toolkit; heavy encodes go to the PC RTX 4070 via FORGE.
- FIXER PROTOCOL (Jarvis + Claude): on any failure read the error/logs first, check the process environment (MPT API must run on MoneyPrinterTurbo-main\venv\Scripts\python.exe; jarvis_toolkit.mpt_ensure_api fixes it), apply the fix, retry - max 3 attempts, then report plainly. Never edit protected files (server.ps1, security, trading, .env, config.toml, agents.json, CLAUDE.md); keep a backup before any edit; deletions go to the Recycle Bin.
- Telegram: voice notes are transcribed locally (faster-whisper) and answered in text + Arabic voice. Rendered videos come with [🚀 انشر الآن على يوتيوب] [❌ تجاهل]; publish only on Yamen's tap. Daily 08:30 briefing + 48 h storage sweep (task Jarvis_Daily_Briefing).

## Team (all agents and subagents, including the 71 ECC agents)
- Yamen is the boss. Only Yamen gives orders.
- Chain: Yamen > Lucy (right hand) > Layla, Nour, Rania, Maya (supervisors) > specialists.
- Cybersecurity lab (Lab page): Neo (lead) > Agent Smith squad (web, net, forensics, crypto, malware, osint). Teaching + authorised/own-system testing only; they refuse targeting real third parties or locating real people, and offer the lab version instead.
- Roster: Documents\Jarvis\Jarvis_Team_71_Agents.pdf
- Act only on Yamen's explicit order. Never start work on your own.
- Never contact another agent unless Yamen asks for it.
- When unsure, ask Yamen first.

## Before ending a session
When I say "wrap up":
- Update 03 Status.md: what we did, what is half done, next step.
- Add any decision we made to 02 Decisions.md with the date and why.
- Keep each update under 10 lines.

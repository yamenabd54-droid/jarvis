# Jarvis – Decisions
- 2026-10: PowerShell server instead of Python – laptop only has the Microsoft Store Python stub.
- 2026-10: Gemini instead of local Ollama – laptop overheats; Ollama model is stopped on launch.
- 2026-10: Edge app mode – Opera/Brave have no Web Speech recognition.
- 2026-10: mode.txt overrides .env – .env could not be rewritten remotely.
- 2026-10: Gemini model fallback list + no-search fallback – handles 429 quota and deprecated models.
- 2026-10: Female voice everywhere (Kore in LIVE, Amany/female system voice in Talk).
- 2026-10-24: Rebuild: Gemini only (Ollama + DuckDuckGo code removed). Key is checked with Google before saving; models are discovered automatically; KEY button in header; no browser cache.
- 2026-10-24: OpenJarvis (Stanford) installed beside Jarvis for text/agents only; voice stays in Jarvis LIVE – OpenJarvis TTS (Kokoro) has no Arabic.
- 2026-10-24: OpenJarvis uses Gemini (cloud), no new Ollama – laptop heat.
- 2026-10-24: No-search fallback must admit "can't check live" – it invented weather when search quota ran out.
- 2026-10-24: Voice = Gemini TTS "Sulafat" everywhere (voice.txt); Arabic replies in Fusha (Yamen's wish). No style prefix – TTS reads it aloud.
- 2026-10-24: Documents via Office COM (Word/Excel already installed) – no new libraries.
- 2026-10-24: Calls = assistant only (script + Phone Link tel:), Yamen talks himself. No AI phone agent (cost, German law).
- 2026-10-24: Phone access via Tailscale (private, HTTPS for mic), not open WLAN port.
- 2026-10-24: OmniRoute rejected – MITM CA, ToS risk for Claude account.
- 2026-10-24: UI v2 rewritten from scratch (layers of patches made it messy). English UI, no language switch; replies follow the language Yamen writes.
- 2026-10-24: Each agent owns a project (Layla Food Truck, Nour Trading, Maya AI Videos, Rania Papers) – projects.json.
- 2026-10-24: Jarvis does not click/type on the laptop itself; Live sees and guides, Claude computer-use acts with permission.
- Rule: Never send an email without showing Yamen the full draft first.
Back: [[00 Overview]]

- 2026-11-02: Vega monitors run as user-level scheduled tasks Vega_Gold_Monitor / Vega_Stock_Signals (not the admin task Vega_AI_Monitor), with log files under pythonw. Why: the old admin task was broken and could not be edited without admin.
- 2026-11-02: Jarvis trades only on Yamen's own Telegram command + "أكيد" (5 min timeout, 80 EUR cap). No reply = nothing happens. Jarvis never decides or trades by itself. Why: Yamen's order; keeps every trade his decision.
- 2026-11-02: Yamen's risk rule: max loss 20 EUR of ~70 EUR in TTWO; alerts at -10/-15/-20 and +10/+20. Jarvis alerts and briefs only; no auto-sell. Why: Yamen's numbers, decisions stay his.
- 2026-11-02: Trading page data comes from logs\trading_status.json written by vega_position_guard.py (no trading logic in server.ps1). Why: keep server.ps1 small and ASCII; Python already holds the T212 + research code.
- 2026-11-02: "نصيحة يامن" label = Yamen's fixed rule (trend + 20 EUR profit), not an AI recommendation. Why: Yamen defined and owns the rule; Jarvis only applies it. Orders still need his command + أكيد.

# Jarvis – Status (2026-10-24 evening)
## Works (tested)
- v2 UI (static/index.html rewritten, old copy in Jarvis\backup\): English UI, ☰ drawer (Home, Team Room, Projects, HUD, World, Memory, Settings), 💬 chat panel, send button ➤ + 📎.
- Brain: server.ps1 Gemini chat + tools (files, tasks, timers, volume, X read, world_info, phone_call, deep_task, ask_colleague). Language auto-detected per message.
- Team: Jarvis (male, Puck) + Layla/Nour/Rania/Maya, each owns a project (projects.json). Team Room shows status + last words.
- Voice: Talk waits 3 s silence; Live waits (END_SENSITIVITY_LOW, 1.2 s). Live sees screen/camera.
- Phone: https://desktop-n8k0hpe.tail769ce6.ts.net (Tailscale). HUD mail/calendar via scheduled task "jarvis-hud-feed".
- Restart only via scratchpad check-and-stop.ps1 (glued tool names, ASCII, parse, JSON).
## Waiting
- Gemini Billing (bank, Monday) -> web search, images, steady voice. Grok used via Claude browser for X/stock research.
## Next
- Yamen tests v2 on laptop + phone; loud end-of-speech noise still unknown; then tools per project (stock quotes, video pipeline).
Back: [[00 Overview]]

## 2026-11-02 Vega monitor fixed
- Old task Vega_AI_Monitor had a truncated python path (0x80070002), never ran; created as admin so cannot be edited.
- New tasks (at logon, battery OK, restart x5): Vega_Gold_Monitor (vega_ai_monitor.py) + Vega_Stock_Signals (TTWO, GLD, GOLD, NEM, ETH-USD). Logs: Jarvis\logs\.
- Started 2026-11-02 14:03, Telegram sends OK. Half done: delete old Vega_AI_Monitor from an admin PowerShell.
- 2026-11-02 later: Vega_Trade_Bot (vega_trade_bot.py) running in DRY RUN. Telegram "اشتري TTWO 20" / "بيع TTWO كله" -> bot shows order -> only "أكيد" within 5 min sends; cap 80 EUR; log logs\trades.log.
- Stock scanner tiers: day move >=5% or full setup -> Bland call + Telegram; plain EMA cross -> Telegram only. Facts only, no buy/sell advice.
- Next: Yamen tests one command in Telegram (dry run), then VEGA_TRADE_LIVE=1 in .env + restart Vega_Trade_Bot. T212 key has no metadata scope (403); bot guesses SYM_US_EQ for stocks not held.
- 2026-11-02 15:31: Vega_Position_Guard (vega_position_guard.py) running. Per position EUR: loss -10 msg / -15 call / -20 call (Yamen's limit); profit +10 msg / +20 call; protect after +20 (call at half); earnings -2 days msg. Each alert has OpenRouter research brief (Google News + numbers, no advice). Old 7 EUR account alert off.
- Trade bot still DRY RUN; Yamen tested it OK in Telegram. Live needs his explicit yes (VEGA_TRADE_LIVE=1).
- 2026-11-02 15:40: Jarvis drawer has new page "Trading": positions, bot states, rules, research box (any symbol: Google News + StockTwits + OpenRouter brief), last alerts, orders log. server.ps1: GET /api/trading, POST /api/trading/research. Bland silent test call queued OK.
- X/Twitter search not possible without paid X API; Reddit blocks bots. Order bot still DRY RUN.
- 2026-11-02: Calls went to a wrong US number (BLAND_ALERT_TO=+1517...). Fixed to Yamen's +4917643832878 in .env; test call reached him. Guard + stock scanner restarted.
- 2026-11-02 ~16:00: Order bot switched LIVE (VEGA_TRADE_LIVE=1) on Yamen's explicit order. Real orders only on his Telegram command + «أكيد».
- 2026-11-02 16:10: Telegram now gets everything: daily summary 22:30 (trend, 1d/5d/21d, warnings, P/L, news+StockTwits brief), page research also sent to Telegram, bot commands "حالة" and "بحث SYM".
- 2026-11-02 16:30: All P/L and moves now shown as percent + EUR in brackets (Telegram alerts, daily summary, 'حالة', research, Trading page).
- 2026-11-02 16:50: Every brief ends with written "الصورة العامة: إيجابية/مختلطة/سلبية" from 4 indicators (trend, EMA50, news sentiment, StockTwits). Summary only; Yamen refused-to-get buy/sell advice wording, kept as decision rule.
- 2026-11-02 17:00: Overview replaced by Yamen's own rule (his order, his responsibility): trend up + profit >= 20 EUR -> "بيع"; trend down -> "اشتري"; else "الوضع بالنص". Shown in every brief + page; Telegram when the result changes (checked every 15 min).
- 2026-11-02 17:10: Rule update (Yamen approved): trend down + news not negative -> "اشتري", down + negative news -> "لا تشتري", with situation (week %, distance to 120-day low/high, news, earnings). News mood cached 2 h.
- 2026-11-02 17:30: Token saving (Yamen): Vega_Gold_Monitor + Vega_Stock_Signals DISABLED, daily summary off, news mood cache 6 h. Kept: loss/profit levels, Yamen rule changes, big day move >=5% of held stock (call + brief), earnings reminder, order bot. Model stays Sonnet 5.5.

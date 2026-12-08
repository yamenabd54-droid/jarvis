# Security audit – laptop DESKTOP-N8K0HPE – 2026-11-02

Read-only check. Nothing was deleted, stopped or changed.

## Clean (no sign of malware)
- Running processes: none run from Temp, Roaming, Downloads or Public. Script hosts are only Jarvis (`server.ps1`, `vega_*.py`), Claude and chrome-devtools-mcp.
- Discord: `discord_desktop_core\index.js` is the original 42-byte file (`module.exports = require('./core.asar');`), so no token-grabber injection. No BetterDiscord/Vencord.
- Run keys, Startup folders, Winlogon, AppInit, IFEO, services, WMI: only known software (Edge, OneDrive, Opera GX, Discord, Steam, Riot, Java, Realtek, Ollama, Tailscale).
- Scheduled tasks: known vendors (OneDrive, Opera, Acer, Firefox, Messenger) and Yamen's own Vega tasks.
- Outbound connections: only browsers/apps; `pythonw` (Vega bots) to Telegram and Yahoo.
- Defender: real-time on, tamper protection on, signatures current. One detection on 2026-10-24: `Trojan:Win32/Suschil!rfn` on a rustup download in Claude's package cache (handled by Defender, most likely a false positive).

## Worth acting on
1. **Opera GX extension "Cashback Assistant"** (id `ompjkhnkeoicimmaehlcmgmpghobbjoj`) can read cookies and all web requests. Remove it if you did not install it on purpose.
2. **Pokki "App Explorer"** (`Pokki.AppsExplorer`, scheduled task `\App Explorer S`): adware-type app. Uninstall from Settings > Apps.
3. ~~Jarvis server open to the network~~ **Checked again, not a risk:** `http://+:8770/` listens on all interfaces, but `server.ps1` line ~1601 answers only loopback requests (others get 403, tested from the LAN IP), and Windows Firewall has no inbound rule for 8770. Kept `+` on purpose: Tailscale serve proxies the phone to `127.0.0.1:8770` with the ts.net host name. The separate inbound rules for `python.exe` (any port) are still worth removing if you do not need them.
4. **Unsigned installer** `Downloads\Wan2GP.Desktop.Launcher.Tauri_0.10.23_x64-setup.exe`: keep only if from the official GitHub release.
5. **No full Defender scan ever ran** (last quick scan 2026-10-28). Run a Full scan and a Microsoft Defender Offline scan.

## Done after the audit (Yamen's OK)
- Pokki App Explorer AppX package uninstalled. Its scheduled task `\App Explorer S` stays (deleting it needs admin), but its program is gone, so it cannot start anything.
- Opera GX "Cashback Assistant" folder moved out of Opera to `C:\Users\yamen\quarantine-2026-11-02\` (Opera was closed). Check opera://extensions on next start; if Opera restores it, it is a built-in Opera component: then switch it off there.

## Accounts (cannot be checked from the laptop)
- Change passwords from a clean device, starting with email (Gmail), then Discord, Amazon/KDP, Shopify, Trading 212, Telegram.
- Turn on 2FA (authenticator app) everywhere; sign out all other sessions (Google, Discord, Telegram > Devices).
- Discord: change password (this resets the token), remove unknown Authorized Apps.
- Check Gmail forwarding rules and filters, and Google "Security activity".
- Rotate API keys/bot tokens stored in Jarvis files (Telegram bot, Gemini, Trading 212).

Not checked: admin-only Defender exclusions (needs an admin shell), browser-saved passwords, phone.

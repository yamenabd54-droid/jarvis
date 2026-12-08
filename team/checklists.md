# Jarvis team checklists

Every agent runs these before it reports "done". Items marked (auto) are enforced in code.

## 🎬 Video quality (Clipper `video_clipper.py`, Studio `local_video_generator.py`)
- [ ] Vertical **9:16, 1080x1920** (auto: clipper renders 1080x1920; `upload_gta_reel` refuses anything that is not 9:16)
- [ ] Length 15-60 s for Reels/Shorts; the hook in the first 3 s
- [ ] Audio **AAC 192 kb/s, 44.1 kHz** (auto: clipper render); no clipping, voice louder than music
- [ ] GTA clips: style **raw**, clean frame, original game audio, no burned subtitles (auto: channel gta -> raw)
- [ ] Other clips: word-by-word subtitles readable, nothing hidden behind the Reels UI (bottom 15 %)
- [ ] No black bars, no frozen frames, no dead air > 0.6 s (`--tight`)
- [ ] File < 50 MB for Telegram preview (auto: compress if bigger)

## #️⃣ Tags and caption
- [ ] GTA: `#GTA6 #ViceCity #GTA6News #Gaming` + 1-3 topic tags (auto default in `upload_gta_reel`)
- [ ] Main channel: Arabic title first, 3-8 tags, no banned / spam tags
- [ ] Caption has no private data, no links that are not ours
- [ ] Right channel: GTA content only on @gta6zone3 (auto: `detect_channel`)

## 📤 Social publishing (Publisher `publish_manager.py`)
- [ ] **Yamen tapped the button** (nothing is posted on its own unless AUTO_PUBLISH_MODE=true)
- [ ] **Session valid**: `ig_session.json` alive (auto: `ig_session_client` checks `account_info()` and never logs in with the password)
- [ ] **Cooldown**: at least `IG_COOLDOWN_MIN` minutes (default 15) since the last Instagram post (auto)
- [ ] Max ~3 posts per account per day while the account is young
- [ ] After posting: the Reel URL is sent back to Telegram and logged

## 📄 Jobs and documents (Job hunter, Docs)
- [ ] Only facts from `applicant.json` in Anschreiben / Lebenslauf
- [ ] Nothing is ever sent to an employer; Yamen reviews every PDF first

## 🧾 Report format (Telegram) - `team/report.py` `card()`
```
✅ تم: [Action]
📁 الملفات: [Path]
⚠️ بانتظار قرارك: [Inline Buttons]
➡️ التالي: [Next recommended task]
```

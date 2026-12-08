"""
multi_config.py - which account lives where: two Instagram accounts, TikTok, and the two Telegram bots.

  account "gta"    📱 Instagram (Main GTA)            ig_session.json        IG_GTA_USERNAME      Telegram bot 1
  account "niche"  🎬 TikTok & Insta (New Niche)     ig_session_new.json    IG_NICHE_USERNAME    Telegram bot 2
                   TikTok (official Content Posting API): tiktok_token_niche.json  (python publish_tiktok.py --auth niche)

.env (Yamen fills these himself):
  TELEGRAM_BOT_TOKEN_2=...      second bot (from @BotFather), only for the niche channel: alerts, approvals, buttons
  TELEGRAM_CHAT_ID_2=...        optional, default = TELEGRAM_CHAT_ID (Yamen)
  IG_NICHE_USERNAME=...         the second Instagram account (session from a browser: ig-login --browser X --account niche)

Sessions/tokens are files on this PC only (gitignored). Nothing here ever posts by itself.

  python multi_config.py            health of every account + both bots (no posting)
"""
import json, os, sys, time, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import publish_common as pc

ACCOUNTS = {
    "gta": {"label": "📱 Instagram (Main GTA)", "ig_session": "ig_session.json", "ig_user_env": "IG_GTA_USERNAME",
            "tiktok_token": None, "bot": 1, "channel": "gta"},
    "niche": {"label": "🎬 TikTok & Insta (New Niche)", "ig_session": "session_insta.json", "ig_user_env": "IG_NICHE_USERNAME",
              "tiktok_token": "tiktok_token_niche.json", "bot": 2, "channel": "niche"},
    # account 3: Arabic cinematic series. Own files, never shared with GTA or @cybe.rch:
    #   session_insta_arabic.json  (python publish_manager.py ig-login --browser operagx --account arabic)
    #   cookies_tiktok_arabic.json (cookie export of tiktok.com while logged in to account 3)
    "arabic": {"label": "🎭 المسلسلات العربية (الحساب 3)", "ig_session": "session_insta_arabic.json", "ig_user_env": "IG_ARABIC_USERNAME",
               "tiktok_token": "tiktok_token_arabic.json", "bot": 1, "channel": "arabic"},
    # account 4: "قواعد السلطة / آدم" (power). 61-65 s reels for the TikTok Creator Rewards (+60 s). Own files only:
    #   session_insta_power.json   (python publish_manager.py ig-login --browser operagx --account power)
    #   tiktok_token_power.json    (python publish_tiktok.py --auth power)
    "power": {"label": "👑 قواعد السلطة · آدم (الحساب 4)", "ig_session": "session_insta_power.json", "ig_user_env": "IG_POWER_USERNAME",
              "tiktok_token": "tiktok_token_power.json", "bot": 1, "channel": "power"},
}
HEALTH = os.path.join(HERE, "logs", "accounts_health.json")


def account_for_channel(channel):
    return channel if channel in ACCOUNTS else "gta"


def session_path(account="gta"):
    p = os.path.join(HERE, ACCOUNTS[account]["ig_session"])
    old = os.path.join(HERE, "ig_session_new.json")              # earlier name of the account-2 session
    if account == "niche" and not os.path.exists(p) and os.path.exists(old):
        return old
    return p


def ig_user(account="gta"):
    return pc.env(ACCOUNTS[account]["ig_user_env"]).strip()


def tiktok_token_path(account="niche"):
    t = ACCOUNTS[account].get("tiktok_token")
    return os.path.join(HERE, t) if t else None


# ---------- Telegram bot 2 ----------

def bot2():
    return pc.env("TELEGRAM_BOT_TOKEN_2").strip(), (pc.env("TELEGRAM_CHAT_ID_2") or pc.env("TELEGRAM_CHAT_ID")).strip()


def bot2_ready():
    tok, chat = bot2()
    return bool(tok and chat)


def tg2_api(method, params=None, timeout=40):
    tok, _ = bot2()
    if not tok:
        raise RuntimeError("TELEGRAM_BOT_TOKEN_2 missing in .env")
    req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (tok, method),
                                 data=json.dumps(params or {}).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def tg2_send(text, keyboard=None):
    _, chat = bot2()
    p = {"chat_id": chat, "text": str(text)[:4000]}
    if keyboard:
        p["reply_markup"] = keyboard
    return tg2_api("sendMessage", p).get("ok", False)


def tg2_send_video(path, caption="", keyboard=None):
    tok, chat = bot2()
    boundary = uuid.uuid4().hex
    fields = [("chat_id", chat), ("caption", caption[:1024]), ("supports_streaming", "true")]
    if keyboard:
        fields.append(("reply_markup", json.dumps(keyboard)))
    body = b"".join(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode("utf-8") for k, v in fields)
    body += ("--%s\r\nContent-Disposition: form-data; name=\"video\"; filename=\"%s\"\r\nContent-Type: video/mp4\r\n\r\n"
             % (boundary, os.path.basename(path))).encode("utf-8") + open(path, "rb").read() + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendVideo" % tok, data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    with urllib.request.urlopen(req, timeout=300) as r:
        ok = json.loads(r.read().decode("utf-8")).get("ok", False)
    return {"sent": ok, "ok": ok, "bot": 2}


# ---------- health (Bob reads/writes this; the HQ shows it) ----------

def _bot_ok(token):
    if not token:
        return {"ok": False, "why": "no token in .env"}
    try:
        req = urllib.request.Request("https://api.telegram.org/bot%s/getMe" % token.strip())
        d = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
        return {"ok": bool(d.get("ok")), "name": (d.get("result") or {}).get("username", "")}
    except Exception as e:
        return {"ok": False, "why": type(e).__name__}


def _ig_state(account, live=False):
    p = session_path(account)
    if not os.path.exists(p):
        return {"ok": False, "why": "no session file", "fix": "python publish_manager.py ig-login --browser operagx --account %s" % account}
    out = {"ok": True, "age_h": round((time.time() - os.path.getmtime(p)) / 3600, 1), "user": ig_user(account)}
    if live:
        try:
            import publish_manager as pm
            pm.ig_session_client(account, refresh=False)
            out["live"] = "alive"
        except Exception as e:
            out.update(ok=False, live="dead", why=str(e)[:120],
                       fix="python publish_manager.py ig-login --browser operagx --account %s" % account)
    return out


def _tiktok_state(account):
    p = tiktok_token_path(account)
    if not p:
        return None
    try:                                                  # account 2 posts with browser cookies: no API key needed
        import publish_tiktok
        ready, why = publish_tiktok.cookies_ready(account)
        if ready:
            return {"ok": True, "via": "cookies"}
        if account in ("niche", "arabic"):
            return {"ok": False, "via": "cookies", "why": why,
                    "fix": "%s (Firefox export) + pip install tiktok-uploader" % os.path.basename(publish_tiktok.cookie_paths(account)[1])}
    except Exception:
        pass
    if not pc.env("TIKTOK_CLIENT_KEY"):
        return {"ok": False, "why": "TIKTOK_CLIENT_KEY missing"}
    if not os.path.exists(p):
        return {"ok": False, "why": "not connected", "fix": "python publish_tiktok.py --auth %s" % account}
    try:
        t = json.load(open(p, encoding="utf-8"))
        left = t.get("saved_at", 0) + int(t.get("refresh_expires_in", 0) or 0) - time.time()
        return {"ok": left > 0, "refresh_days_left": round(left / 86400, 1)} if t.get("refresh_expires_in") else {"ok": True}
    except Exception as e:
        return {"ok": False, "why": type(e).__name__}


def health(live_ig=False):
    """-> {"bots": {...}, "accounts": {...}, "at": ts}. live_ig=True asks Instagram (Bob does that every few hours only)."""
    h = {"at": time.time(), "bots": {"bot1": _bot_ok(pc.env("TELEGRAM_TOKEN")), "bot2": _bot_ok(bot2()[0])}, "accounts": {}}
    for acc, cfg in ACCOUNTS.items():
        h["accounts"][acc] = {"label": cfg["label"], "instagram": _ig_state(acc, live_ig), "tiktok": _tiktok_state(acc)}
    try:
        os.makedirs(os.path.dirname(HEALTH), exist_ok=True)
        json.dump(h, open(HEALTH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception:
        pass
    return h


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(json.dumps(health("--live" in sys.argv), ensure_ascii=False, indent=1))

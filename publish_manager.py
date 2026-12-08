"""
publish_manager.py - two channels, no mix-ups: "gta" (GTA 6 channel) and "main" (general: shorts, cartoons, tech).

Each channel has its own accounts:
  Instagram   gta  -> IG_GTA_USERNAME + IG_GTA_PASSWORD  (instagrapi, session kept in ig_session.json)
                      else IG_GTA_USER_ID + IG_GTA_ACCESS_TOKEN (Graph API)
              main -> IG_MAIN_USER_ID + IG_MAIN_ACCESS_TOKEN   (empty -> falls back to IG_USER_ID / IG_ACCESS_TOKEN)
  YouTube     gta  -> youtube_token_gta.json   (python youtube_auth.py gta)
              main -> youtube_token.json       (python youtube_auth.py)
  PUBLISH_PLATFORMS=instagram,youtube          which platforms a channel post goes to (not-connected ones are skipped)
  AUTO_PUBLISH_MODE=false                      false: Telegram buttons, nothing goes out before Yamen taps
                                               true : category detected from title/transcript, posted at once, Yamen notified

  python publish_manager.py --check
  python publish_manager.py detect "GTA 6 trailer leak"
  python publish_manager.py route <queue_id>                       buttons or auto-publish (per AUTO_PUBLISH_MODE)
  python publish_manager.py publish <queue_id> gta|main|both [--dry-run]
  python publish_manager.py ig-login                               log in once, save ig_session.json
                                                                   (code prompt: just Enter if you approved it in the app)
  python publish_manager.py ig-login --browser [firefox|edge|...]   take the session from a browser logged in to instagram.com
  python publish_manager.py gta-reel <video.mp4> [caption]          post one Reel to the GTA account
"""
import datetime, json, os, re, subprocess, sys, uuid
import publish_common as pc

HERE = pc.HERE
CHANNELS = {
    "gta": {"label": "قناة GTA", "emoji": "🎮",
            "tags": ["GTA6", "GTA", "GTAVI", "Rockstar", "ViceCity", "جي_تي_اي", "gaming"]},
    "niche": {"label": "الحساب التاني (سايبربنك ديستوبيا)", "emoji": "🌌",
              "tags": ["Cyberpunk", "Dystopia", "SciFi", "TechNoir", "CyberChronos"]},
    "arabic": {"label": "المسلسلات العربية (الحساب 3)", "emoji": "🎭",
               "tags": ["مسلسل", "قصة", "دراما", "تشويق", "قصص_عربية"]},
    "power": {"label": "قواعد السلطة · آدم (الحساب 4)", "emoji": "👑",
              "tags": ["قواعد_السلطة", "آدم", "قوة", "نفوذ", "حكمة", "تطوير_الذات"]},
    "main": {"label": "القناة العامة", "emoji": "🌐",
             "tags": ["Shorts", "Reels", "عربي", "viral"]},
}
GTA_WORDS = re.compile(r"(?i)\b(gta|grand theft auto|vice city|leonida|rockstar|lucia|jason duval|los santos|gtavi|gta ?6|gta ?vi)\b|"
                       r"(جي ?تي ?[اأإ]ي?ه?|جراند ثفت|فايس سيتي|روكستار|لوسيا)")


def auto_mode():
    return pc.env("AUTO_PUBLISH_MODE", "false").strip().lower() in ("1", "true", "yes", "on")


def platforms():
    return [p.strip().lower() for p in pc.env("PUBLISH_PLATFORMS", "instagram,youtube").split(",") if p.strip()]


def detect_channel(text):
    """gta if the title/description/transcript talks about GTA, else main."""
    return "gta" if GTA_WORDS.search(str(text or "")) else "main"


def queue_add(video, title, script, channel, **extra):
    q = pc.queue_all()
    qid = uuid.uuid4().hex[:10]
    q[qid] = dict({"path": video, "title": title, "script": script, "keywords": [], "channel": channel, "kind": "clip",
                   "status": "waiting", "at": datetime.datetime.now().isoformat(timespec="seconds")}, **extra)
    os.makedirs(os.path.dirname(pc.QUEUE), exist_ok=True)
    json.dump(q, open(pc.QUEUE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return qid


def _tg(text):
    try:
        import gold_alert
        gold_alert.send_telegram(text)
    except Exception:
        pass


# ---------- Instagram GTA account via instagrapi (username/password + saved session) ----------

IG_SESSION = os.path.join(HERE, "ig_session.json")
GTA_DEFAULT_TAGS = ("#GTA6 #GTAVI #ViceCity #GTA6News #GTA6Trailer #RockstarGames #Rockstar "
                    "#Gaming #Gamer #GamingReels #PS5 #Xbox #Reels #Explore")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _need(module, pip_name=None):
    import importlib
    try:
        return importlib.import_module(module)
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", pip_name or module],
                       capture_output=True, timeout=900, creationflags=NO_WINDOW)
        importlib.invalidate_caches()
        return importlib.import_module(module)


def ig_gta_ready():
    """GTA Instagram goes through instagrapi when ig_session.json exists (or username+password are set)."""
    return os.path.exists(IG_SESSION) or bool(pc.env("IG_GTA_USERNAME") and pc.env("IG_GTA_PASSWORD"))


class _AppApproved(Exception):
    """Yamen pressed Enter without a code: the login was approved in the Instagram app instead."""


def _ig_new_client(interactive):
    _need("instagrapi")
    from instagrapi import Client
    c = Client()
    c.delay_range = [1, 3]

    def handler(username, choice):
        if not interactive:
            raise RuntimeError("ChallengeRequired: Instagram wants a code (%s)" % choice)
        code = input("Instagram code for %s (%s). Approved in the app instead? just press Enter: " % (username, choice)).strip()
        if not code:
            raise _AppApproved()
        return code

    c.challenge_code_handler = handler
    return c


def _ig_logged_in(cl):
    try:
        cl.get_timeline_feed()
        return True
    except Exception:
        return False


def _sess(account="gta"):
    import multi_config
    return multi_config.session_path(account)


def _ig_save(cl, account="gta"):
    cl.dump_settings(_sess(account))
    return cl


def ig_gta_client(interactive=False):
    """Logged-in instagrapi Client. Reuses ig_session.json; full login only when the session is gone or expired.
    interactive=False (Telegram/background): a challenge fails at once instead of waiting for a code on stdin.
    interactive=True (ig-login): Enter without a code = "I approved it in the app" -> re-check up to 5 times."""
    from instagrapi.exceptions import LoginRequired
    user, pw = pc.env("IG_GTA_USERNAME"), pc.env("IG_GTA_PASSWORD")
    if not os.path.exists(IG_SESSION) and not (user and pw):
        raise RuntimeError("no ig_session.json and IG_GTA_USERNAME / IG_GTA_PASSWORD missing in .env")
    cl = _ig_new_client(interactive)
    if os.path.exists(IG_SESSION):
        try:
            cl.load_settings(IG_SESSION)
            if user and pw:
                cl.login(user, pw)             # with a loaded session this only restores cookies
            cl.get_timeline_feed()             # proves the session still works
            return _ig_save(cl)
        except LoginRequired:
            if not (user and pw):
                raise RuntimeError("ig_session.json expired and IG_GTA_USERNAME / IG_GTA_PASSWORD are missing: run ig-login")
            uuids = cl.get_settings().get("uuids")
            cl = _ig_new_client(interactive)
            if uuids:
                cl.set_uuids(uuids)            # same device ids -> Instagram sees the same phone
    try:
        cl.login(user, pw)
        return _ig_save(cl)
    except Exception as e:
        if not interactive or not (isinstance(e, _AppApproved) or "challenge" in (type(e).__name__ + str(e)).lower()):
            raise
        first = e
    # in-app approval: same client (same device ids + challenge cookies), check again after each Enter
    for i in range(5):
        if i:
            input("Not through yet. Approve the login in the Instagram app, then press Enter (%d/5) ... " % (i + 1))
        try:
            if cl.last_json.get("challenge"):
                cl.challenge_resolve(cl.last_json)
        except _AppApproved:
            pass
        except Exception:
            pass
        if _ig_logged_in(cl):
            return _ig_save(cl)
        try:
            cl.login(user, pw, relogin=True)
            return _ig_save(cl)
        except Exception as e:
            first = e
    raise first


IG_BROWSERS = ("firefox", "operagx", "edge", "chrome", "brave", "opera")
OPERA_GX = os.path.expandvars(r"%APPDATA%\Opera Software\Opera GX Stable")


class _Quiet:
    def __getattr__(self, name):
        return lambda *a, **k: None


def ig_login_from_browser(browser=None, account="gta"):
    """Take the instagram.com sessionid cookie from a browser where Yamen is logged in and turn it into the account's
    session file (gta -> ig_session.json, niche -> ig_session_new.json). The logged-in user must match the account."""
    from yt_dlp.cookies import extract_cookies_from_browser
    tried = []
    for b in ([browser] if browser else IG_BROWSERS):
        try:
            if b == "operagx":
                jar = extract_cookies_from_browser("opera", OPERA_GX, logger=_Quiet())
            else:
                jar = extract_cookies_from_browser(b, logger=_Quiet())
        except Exception as e:
            tried.append("%s: %s" % (b, str(e).splitlines()[0][:80]))
            continue
        sid = next((c.value for c in jar if c.name == "sessionid" and "instagram.com" in c.domain), None)
        if not sid:
            tried.append("%s: not logged in to instagram.com" % b)
            continue
        cl = _ig_new_client(False)
        try:
            cl.login_by_sessionid(sid)
        except Exception as e:
            tried.append("%s: sessionid rejected (%s)" % (b, type(e).__name__))
            continue
        import multi_config
        want = multi_config.ig_user(account).lower()
        if want and (cl.username or "").lower() != want:
            tried.append("%s: logged in as %s, not %s" % (b, cl.username, want))
            continue
        if account != "gta" and not want:
            tried.append("%s: IG_NICHE_USERNAME missing in .env (so I can tell the two accounts apart)" % b)
            continue
        _ig_save(cl, account)
        return {"ok": True, "user": cl.username, "browser": b, "session": _sess(account), "account": account}
    return {"ok": False, "error": "no usable Instagram login in a browser", "tried": tried}


class SessionExpired(Exception):
    """ig_session.json exists but Instagram logged it out."""


def ig_session_client(account="gta", refresh=True):
    """Client from the account's session file ONLY: never calls login(username, password), so it can never trigger a
    challenge. Session rejected -> (refresh=True) one try with a fresh sessionid from a browser -> else SessionExpired."""
    _need("instagrapi")
    from instagrapi.exceptions import LoginRequired
    if not os.path.exists(_sess(account)):
        raise SessionExpired("no session file for %s" % account)
    cl = _ig_new_client(False)
    cl.load_settings(_sess(account))
    try:
        cl.account_info()                      # cheap check that the session is alive
        return _ig_save(cl, account)
    except LoginRequired:
        why = (cl.last_json or {}).get("error_title") or "login_required"
    b = ig_login_from_browser(account=account) if refresh else {"ok": False, "tried": ["no refresh"]}
    if b.get("ok"):
        cl = _ig_new_client(False)
        cl.load_settings(_sess(account))
        return cl
    raise SessionExpired("%s | browsers: %s" % (why, "; ".join(b.get("tried") or [])[:300]))


def _ig_error(e):
    n = type(e).__name__
    if n == "SessionExpired":
        return ("جلسة ig_session.json انتهت، انستغرام عملها تسجيل خروج (%s). ما جربت كلمة السر مشان ما يطلب Challenge. "
                "الحل: فوت على instagram.com بـ Firefox أو Opera GX، سكّر المتصفح كلياً، وشغّل: "
                "python publish_manager.py ig-login --browser" % str(e)[:200])
    if "Challenge" in n or "Checkpoint" in n or "Challenge" in str(e):
        return ("انستغرام بدو تأكيد (Challenge). شغّل على اللابتوب: python publish_manager.py ig-login "
                "(حط الكود، أو اكبس Enter إذا وافقت من التطبيق)، أو فوت على instagram.com بـ Firefox وشغّل: "
                "python publish_manager.py ig-login --browser firefox")
    if "TwoFactor" in n:
        return "الحساب عليه 2FA. instagrapi بدو كود، شغّل: python publish_manager.py ig-login من الجهاز."
    if "BadPassword" in n or "BadCredentials" in n:
        return "كلمة السر أو اليوزر غلط بـ IG_GTA_USERNAME / IG_GTA_PASSWORD."
    if "PleaseWait" in n or "RateLimit" in n or "Feedback" in n:
        return "انستغرام قال استنى شوي (rate limit). جرّب بعد ساعة."
    return "%s: %s" % (n, str(e)[:200])


def _video_size(path):
    import video_clipper
    probe = os.path.join(os.path.dirname(video_clipper.ffmpeg()), "ffprobe.exe")
    out = subprocess.run([probe if os.path.exists(probe) else "ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", path],
                         capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW).stdout.strip()
    w, h = (int(x) for x in out.splitlines()[0].split("x")[:2])
    return w, h


IG_LAST_POST = os.path.join(HERE, "logs", "ig_last_post.json")


def _cooldown_min():
    try:
        return max(0, int(pc.env("IG_COOLDOWN_MIN", "15") or 15))
    except ValueError:
        return 15


def _last_post_file(account="gta"):
    return IG_LAST_POST if account == "gta" else IG_LAST_POST.replace(".json", "_%s.json" % account)


def ig_cooldown_left(account="gta"):
    """Seconds until the next Instagram post is allowed on this account (team/checklists.md: cooldown between posts)."""
    try:
        last = json.load(open(_last_post_file(account), encoding="utf-8")).get("ts", 0)
    except Exception:
        return 0
    return max(0, int(last + _cooldown_min() * 60 - datetime.datetime.now().timestamp()))


def _mark_posted(url, account="gta"):
    try:
        os.makedirs(os.path.dirname(IG_LAST_POST), exist_ok=True)
        json.dump({"ts": datetime.datetime.now().timestamp(), "url": url}, open(_last_post_file(account), "w", encoding="utf-8"))
    except Exception:
        pass


def upload_gta_photo(image_path, caption=None):
    """Post one photo (a still of our own reel) on the GTA account via ig_session.json. Same guards as the reels."""
    if not os.path.exists(str(image_path)):
        return pc.result(False, error="الصورة مش موجودة: %s" % image_path)
    try:
        import void_resolver
        held, why = void_resolver.hold_left()
    except Exception:
        held, why = 0, ""
    if held > 0:
        return pc.result(False, error="🛑 Security ماسك النشر %d دقيقة كمان (back-off بعد: %s)." % (-(-held // 60), why[:80]))
    wait = ig_cooldown_left()
    if wait > 0:
        return pc.result(False, error="استنى %d دقيقة كمان (cooldown %s د بين المنشورات)." % (-(-wait // 60), _cooldown_min()))
    try:
        cl = ig_session_client() if os.path.exists(IG_SESSION) else ig_gta_client()
        media = cl.photo_upload(image_path, (caption or "").strip() or GTA_DEFAULT_TAGS)
    except Exception as e:
        return pc.result(False, error=_ig_error(e))
    code = getattr(media, "code", "")
    url = "https://www.instagram.com/p/%s/" % code if code else ""
    _mark_posted(url)
    return pc.result(True, code=code, url=url, via="session", account=getattr(cl, "username", "") or pc.env("IG_GTA_USERNAME"))


def upload_gta_reel(video_path, caption=None):
    """Post a vertical 9:16 video as a Reel on the GTA Instagram account. -> {"ok", "url", "code"} or {"ok": False, "error"}"""
    return upload_reel("gta", video_path, caption)


def upload_reel(account, video_path, caption=None):
    """Reel on one Instagram account (gta | niche) via its saved session. Same guards: 9:16, hold, per-account cooldown."""
    if not os.path.exists(str(video_path)):
        return pc.result(False, error="الفيديو مش موجود: %s" % video_path)
    try:
        w, h = _video_size(video_path)
    except Exception as e:
        return pc.result(False, error="ما قدرت اقرأ أبعاد الفيديو: %s" % e)
    if h <= w or abs(w / h - 9 / 16) > 0.03:
        return pc.result(False, error="الفيديو مش عمودي 9:16 (%dx%d). الريلز لازم يكون عمودي." % (w, h))
    caption = (caption or "").strip() or (GTA_DEFAULT_TAGS if account == "gta" else "#reels #viral")
    try:                                              # The Void's back-off hold (rate limit / network)
        import void_resolver
        held, why = void_resolver.hold_left()
    except Exception:
        held, why = 0, ""
    if held > 0:
        return pc.result(False, error="🛑 Security ماسك النشر %d دقيقة كمان (back-off بعد: %s)." % (-(-held // 60), why[:80]))
    wait = ig_cooldown_left(account)
    if wait > 0:
        return pc.result(False, error="استنى %d دقيقة كمان قبل ريل جديد (cooldown %s د بين المنشورات، حماية للحساب)." % (
            -(-wait // 60), _cooldown_min()))
    try:
        if account == "gta":
            cl = ig_session_client() if os.path.exists(IG_SESSION) else ig_gta_client()
        else:
            cl = ig_session_client(account)            # niche: session only, never a password login
        media = cl.clip_upload(video_path, caption)
    except Exception as e:
        return pc.result(False, error=_ig_error(e).replace("ig-login --browser", "ig-login --account %s --browser" % account)
                         if account != "gta" else _ig_error(e))
    code = getattr(media, "code", "")
    _mark_posted("https://www.instagram.com/reel/%s/" % code if code else "", account)
    import multi_config
    return pc.result(True, code=code, via="session", account=getattr(cl, "username", "") or multi_config.ig_user(account),
                     url="https://www.instagram.com/reel/%s/" % code if code else "")


def _gta_caption(item):
    title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
    hook = str(item.get("hook") or "").strip()            # Script Architect's first line (motion_studio.gta_hook)
    return ("%s%s\n\n%s" % (hook + "\n" if hook else "", title, GTA_DEFAULT_TAGS)).strip()


def publish_to(qid, channel, dry_run=False, only=None):
    """Post one queued clip to one channel on every enabled + connected platform. -> {"ok", "results": [...]}"""
    if channel not in CHANNELS:
        return pc.result(False, error="unknown channel %s (gta|main)" % channel)
    item = pc.queue_get(qid)
    if not item:
        return pc.result(False, error="unknown video in queue")
    base = [k for k in (item.get("keywords") or []) if k not in sum((c["tags"] for c in CHANNELS.values()), [])]
    pc.queue_set(qid, keywords=CHANNELS[channel]["tags"] + base)       # this channel's hashtags only
    import publish_instagram, publish_youtube
    results = []
    if channel in ("niche", "arabic", "power"):          # accounts 2 / 3 / 4: own Instagram session + own TikTok cookies
        import publish_tiktok
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        cap = item.get("caption") or title                # the series engines write the caption + tags
        if only in (None, "instagram"):
            r = pc.result(True, dry_run=True, via="instagrapi", caption=cap) if dry_run else upload_reel(channel, item.get("path"), cap)
            r["platform"] = "instagram"; results.append(r)
        if only in (None, "tiktok"):
            r = publish_tiktok.publish(qid, dry_run=dry_run, channel=channel)
            r["platform"] = "tiktok"; results.append(r)
        return pc.result(any(x.get("ok") for x in results), channel=channel, results=results)
    for plat in platforms():
        if plat == "instagram" and channel == "gta" and ig_gta_ready():
            if dry_run:
                r = pc.result(True, dry_run=True, caption=_gta_caption(item), via="instagrapi")
            else:
                r = upload_gta_reel(item.get("path"), _gta_caption(item))
        elif plat == "instagram":
            r = publish_instagram.publish(qid, dry_run=dry_run, channel=channel)
        elif plat == "youtube":
            if not os.path.exists(publish_youtube.token_file(channel)) and not dry_run:
                results.append({"platform": "youtube", "ok": False, "skipped": True,
                                "error": "YouTube (%s) not connected: python youtube_auth.py%s" % (channel, " gta" if channel == "gta" else "")})
                continue
            r = publish_youtube.publish(qid, dry_run=dry_run, channel=channel)
        else:
            continue
        r["platform"] = plat
        results.append(r)
    done = [r for r in results if r.get("ok")]
    return pc.result(bool(done), channel=channel, results=results)


def publish(qid, dest, dry_run=False):
    """dest = gta | main | both | niche | nig / ntt (acct 2) | arab | aig / att (acct 3)
    | ptt / pig / pboth (generic hero buttons: TikTok / Instagram / both, on the clip's OWN account)."""
    if dest in ("ptt", "pig", "pboth"):                  # /publish_tiktok | /publish_insta | /publish_both <job_id>
        ch = (pc.queue_get(qid) or {}).get("channel") or "niche"
        only = {"ptt": "tiktok", "pig": "instagram"}.get(dest)
        out = {ch: publish_to(qid, ch, dry_run, only=only)}
        if not dry_run and out[ch].get("ok"):
            pc.queue_set(qid, status="published")
        return pc.result(out[ch].get("ok"), channels=out)
    only = {"nig": "instagram", "ntt": "tiktok", "aig": "instagram", "att": "tiktok"}.get(dest)
    if only:
        dest = "arabic" if dest in ("aig", "att") else "niche"
    dest = "arabic" if dest == "arab" else dest
    chans = ["gta", "main"] if dest == "both" else [dest]
    out = {c: publish_to(qid, c, dry_run, only=only) for c in chans}
    if not dry_run and any(v.get("ok") for v in out.values()):
        pc.queue_set(qid, status="published")
    return pc.result(any(v.get("ok") for v in out.values()), channels=out)


def report(out):
    """Arabic Telegram summary of publish() output."""
    lines = []
    for ch, r in (out.get("channels") or {}).items():
        lines.append("%s %s:" % (CHANNELS[ch]["emoji"], CHANNELS[ch]["label"]))
        for x in r.get("results") or [{"platform": "-", "ok": False, "error": r.get("error")}]:
            if x.get("ok") and x.get("via") == "session":
                lines.append("  ✅ انتشر الريل على Instagram (@%s) عبر الجلسة المحفوظة ig_session.json\n  %s" % (
                    x.get("account") or "?", x.get("url") or ""))
            elif x.get("ok"):
                lines.append("  ✅ %s: %s" % (x["platform"], x.get("url") or "تم"))
            else:
                lines.append("  %s %s: %s" % ("⏭" if x.get("skipped") else "❌", x["platform"], str(x.get("error", "?"))[:150]))
    return "\n".join(lines)


def hero_buttons(qid):
    """The 3 publish buttons under a finished Higgsfield hero reel (any account). Nothing posts before Yamen taps.
    Same codes as /publish_tiktok | /publish_insta | /publish_both <job_id>."""
    return {"inline_keyboard": [
        [{"text": "🚀 النشر لتيك توك", "callback_data": "pub_ptt_" + qid}],
        [{"text": "📸 النشر لانستغرام", "callback_data": "pub_pig_" + qid}],
        [{"text": "🌍 النشر لتيك توك وانستا معاً", "callback_data": "pub_pboth_" + qid}],
        [{"text": "❌ إلغاء", "callback_data": "dismiss_" + qid}]]}


def buttons(qid):
    item = pc.queue_get(qid) or {}
    if item.get("channel") == "power":                    # account 4 (قواعد السلطة): the generic 3 hero buttons
        return hero_buttons(qid)
    if item.get("channel") == "arabic":                   # account 3 (Arabic series): own keyboard, never posts to 1 or 2
        return {"inline_keyboard": [
            [{"text": "🎭 نشر إنستغرام وتيك توك (الحساب 3)", "callback_data": "pub_arab_" + qid}],
            [{"text": "📸 إنستغرام فقط", "callback_data": "pub_aig_" + qid},
             {"text": "🎵 تيك توك فقط", "callback_data": "pub_att_" + qid}],
            [{"text": "❌ إلغاء", "callback_data": "dismiss_" + qid}]]}
    if item.get("channel") == "niche":                    # account 2 has its own, shorter keyboard
        return {"inline_keyboard": [
            [{"text": "🚀 نشر على إنستغرام وتيك توك معاً", "callback_data": "pub_niche_" + qid}],
            [{"text": "📸 نشر إنستغرام فقط", "callback_data": "pub_nig_" + qid},
             {"text": "🎵 نشر تيك توك فقط", "callback_data": "pub_ntt_" + qid}],
            [{"text": "❌ رفض / إعادة رندر", "callback_data": "redo_" + qid}]]}
    return {"inline_keyboard": [
        [{"text": "🎮 نشر في قناة GTA", "callback_data": "pub_gta_" + qid},
         {"text": "🌐 نشر في العامة", "callback_data": "pub_gen_" + qid}],
        [{"text": "🔥 نشر في كلاهما", "callback_data": "pub_both_" + qid},
         {"text": "❌ إلغاء", "callback_data": "dismiss_" + qid}],
        [{"text": "⏰ بالموعد (14:00 / 20:00)", "callback_data": "pub_sched_" + qid},
         {"text": "🖼 صورة منه (14:30 / 20:30)", "callback_data": "pub_img_" + qid}],
        [{"text": "🎬 قناة النيش (IG2 + TikTok)", "callback_data": "pub_niche_" + qid}]]}


BUTTON_RE = re.compile(r"^(?:clip:(gta|main|both|skip):|pub_(gta|gen|both|sched|img|niche|nig|ntt|arab|aig|att|ptt|pig|pboth)_|(dismiss|redo)_)([0-9a-f]+)$")


RETRY_RE = re.compile(r"^retry_(gta|gen|both|niche|nig|ntt|arab|aig|att|ptt|pig|pboth)_([0-9a-f]+)$")


def is_button(data):
    return bool(BUTTON_RE.match(str(data or "")) or RETRY_RE.match(str(data or "")))


def _tg_retry(text, dest, qid):
    """Failure notice with a [🔄 إعادة محاولة النشر] button (Telegram Bot API, local, no AI). -> True if sent."""
    import urllib.request
    tok, chat = pc.env("TELEGRAM_TOKEN").strip(), pc.env("TELEGRAM_CHAT_ID").strip()
    if not tok or not chat:
        return False
    body = {"chat_id": chat, "text": text[:3900],
            "reply_markup": {"inline_keyboard": [[{"text": "🔄 إعادة محاولة النشر", "callback_data": "retry_%s_%s" % (dest, qid)}],
                                                 [{"text": "❌ إلغاء", "callback_data": "dismiss_" + qid}]]}}
    try:
        req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % tok, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        return bool(json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8")).get("ok"))
    except Exception:
        return False


def _retry_dest(dest, out):
    """Retry only what failed: account 2 with IG ok + TikTok failed -> TikTok only (no double post)."""
    if dest in ("arab", "aig", "att"):
        res = ((out.get("channels") or {}).get("arabic") or {}).get("results") or []
        bad = {x.get("platform") for x in res if not x.get("ok") and not x.get("skipped")}
        return "arab" if bad >= {"instagram", "tiktok"} else "aig" if "instagram" in bad else "att" if "tiktok" in bad else dest
    if dest not in ("niche", "nig", "ntt"):
        return dest
    res = ((out.get("channels") or {}).get("niche") or {}).get("results") or []
    bad = {x.get("platform") for x in res if not x.get("ok") and not x.get("skipped")}
    return "niche" if bad >= {"instagram", "tiktok"} else "nig" if "instagram" in bad else "ntt" if "tiktok" in bad else dest


def tg_preview(path):
    """Telegram bots refuse videos over 50 MB: a 720p preview for the chat (publishing still uses the full file)."""
    try:
        if os.path.getsize(path) <= 48e6:
            return path
        prev = path[:-4] + "_tg.mp4"
        if not os.path.exists(prev):
            import video_clipper
            subprocess.run([video_clipper.ffmpeg(), "-y", "-v", "error", "-i", path, "-vf", "scale=720:-2,fps=30", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "28", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", prev],
                           capture_output=True, timeout=900, creationflags=0x08000000)
        return prev if os.path.exists(prev) and os.path.getsize(prev) <= 49e6 else path
    except Exception:
        return path


def route(qid):
    """After a clip is rendered: AUTO_PUBLISH_MODE=false -> Telegram video + 4 buttons; true -> publish now + notify."""
    item = pc.queue_get(qid)
    if not item:
        return pc.result(False, error="unknown video in queue")
    ch = item.get("channel") or detect_channel("%s %s" % (item.get("title"), item.get("script")))
    import jarvis_toolkit as tk
    span = "%s-%s ث" % (item.get("start", "?"), item.get("end", "?"))
    from team.report import card
    if auto_mode():
        out = publish(qid, ch)
        sent = tk.telegram_send_video(item["path"], card(
            "قص ونشر تلقائي (%s %s): %s | المقطع %s" % (CHANNELS[ch]["emoji"], CHANNELS[ch]["label"], item.get("title", ""), span),
            item["path"], None, "ابعتلي رابط تاني للقص"), confirm=True)
        _tg("🚀 نشر تلقائي:\n" + report(out))
        return pc.result(out.get("ok"), mode="auto", channel=ch, publish=out, telegram=sent.get("sent"))
    decision = "وين أنشره؟ اقتراحي %s %s (ما انتشر لسا، الأزرار تحت 👇)" % (CHANNELS[ch]["emoji"], CHANNELS[ch]["label"])
    gta_cap = ""
    if ch == "gta" and item.get("kind") != "generated":   # Script Architect writes the caption hook (wait max 30 s)
        try:
            import motion_studio, threading
            if not item.get("hook"):
                t = threading.Thread(target=lambda: pc.queue_set(qid, hook=motion_studio.gta_hook(str(item.get("title") or "")) or ""),
                                     daemon=True)
                t.start()
                t.join(30)
                item = pc.queue_get(qid) or item
        except Exception:
            pass
        gta_cap = "\n\n📝 الوصف والهاشتاغات اللي رح ينتشروا:\n" + _gta_caption(item)[:900]
    if ch == "niche":                                     # English caption + hashtags exactly as they will be posted
        try:                                              # window 45-60 s: show the real length on the card
            import motion_studio
            dur = motion_studio._probe(item["path"])[2]
            dtxt = "⏱ %.0f ث%s" % (dur, "" if 45 <= dur <= 60 else " ⚠️ برّا 45-60")
        except Exception:
            dtxt = ""
        cap = "🌌 @cybe.rch: %s %s\n\n%s\n\nما انتشر لسا، اختار من الأزرار 👇" % (
            item.get("title", "")[:120], dtxt, str(item.get("caption") or "")[:700])
    elif ch == "arabic":
        cap = "🎭 المسلسلات العربية: %s\n\n%s\n\nما انتشر لسا، اختار من الأزرار 👇" % (
            item.get("title", "")[:120], str(item.get("caption") or "")[:700])
    elif item.get("kind") == "generated":
        cap = card("فيديو جديد من الاستوديو (MoneyPrinterTurbo محلي): %s" % item.get("title", "")[:200],
                   item["path"], decision, "انشره، أو اطلب نسخة تانية بـ /generate_video")
    else:
        cap = card("قص ريلز: %s | المقطع %s" % (item.get("title", "")[:200], span),
                   item["path"], decision, "بعد النشر ابعتلي رابط تاني للقص") + gta_cap
        if len(cap) > 1024:                               # Telegram video captions max 1024 chars
            cap = cap[:1020] + "…"
    import multi_config
    if ch == "niche" and multi_config.bot2_ready():        # niche channel -> its own Telegram bot
        try:
            sent = multi_config.tg2_send_video(tg_preview(item["path"]), cap, buttons(qid))
        except Exception as e:
            sent = {"sent": False, "error": "bot 2: %s" % e}
    else:
        sent = tk.telegram_send_video(tg_preview(item["path"]), cap, confirm=True, keyboard=buttons(qid))
    return pc.result(bool(sent.get("sent")), mode="buttons", channel=ch, telegram=sent)


def on_button(data):
    """Telegram callback pub_gta_<qid> | pub_gen_<qid> | pub_both_<qid> | dismiss_<qid>
    (old messages: clip:<gta|main|both|skip>:<qid>). Called by jarvis_telegram.on_callback. Returns Arabic text."""
    rt = RETRY_RE.match(str(data or ""))
    if rt:                                               # 🔄 retry: same local upload again, the rendered file is reused
        data = "pub_%s_%s" % (rt.group(1), rt.group(2))
    m = BUTTON_RE.match(str(data or ""))
    if not m:
        return None
    raw = m.group(1) or m.group(2) or m.group(3)
    dest = {"gen": "main", "dismiss": "skip"}.get(raw, raw)
    qid = m.group(4)
    if dest == "skip":
        pc.queue_set(qid, status="skipped")
        return "تمام، لغيت. الريلز ما انتشر ❌"
    if dest == "redo":                                   # account 2: reject + render the same part again (front of queue)
        pc.queue_set(qid, status="skipped", skipped_reason="rejected by Yamen (re-render)")
        try:
            import niche_ai_history
            return niche_ai_history.rerender(pc.queue_get(qid) or {})
        except Exception as e:
            return "❌ رفضته، بس ما قدرت أرجّعه عالرندر: %s" % e
    if dest == "img":                                    # still of this reel -> image slot (preview photo is the answer)
        import gta_autopilot
        return gta_autopilot.schedule_image(qid) or ""
    if dest == "sched":                                  # Yamen's tap = permission to post in the next slot
        import gta_autopilot
        item = pc.queue_get(qid) or {}
        return gta_autopilot.schedule(qid, item.get("channel") or "gta")
    if dest not in ("gta", "main", "both", "niche", "nig", "ntt", "arab", "aig", "att", "ptt", "pig", "pboth"):
        return "زر غريب، ما عرفت لوين 🤔"
    out = publish(qid, dest)
    failed_part = [x for r in (out.get("channels") or {}).values() for x in (r.get("results") or [])
                   if not x.get("ok") and not x.get("skipped")]
    if not out.get("ok") or failed_part:                 # whole or partial failure -> reason + 🔄 retry button
        text = ("❌ ما انتشر:\n" if not out.get("ok") else "⚠️ انتشر جزئياً:\n") + report(out)
        if _tg_retry(text + "\n\nاكبس 🔄 لأعيد الرفع بنفس الفيديو (بلا رندر جديد).", _retry_dest(dest, out), qid):
            return ""
        if not out.get("ok"):
            return text
    vid = (pc.queue_get(qid) or {}).get("vault_id")
    if vid:                                              # Media Engine memory: Yamen approved this episode
        try:
            import media_engine
            media_engine.mark(vid, "published")
        except Exception:
            pass
    from team.report import card
    urls = [x.get("url") for r in (out.get("channels") or {}).values() for x in (r.get("results") or []) if x.get("ok") and x.get("url")]
    item = pc.queue_get(qid) or {}
    return card("نشر الريل:\n" + report(out), urls or item.get("path"), None, "ابعتلي رابط جديد للقص، أو /generate_video لفكرة جديدة")


def check():
    import publish_instagram, publish_youtube
    out = {"auto_publish": auto_mode(), "platforms": platforms()}
    for ch in CHANNELS:
        ig = publish_instagram.check(ch).get("error") or "ready"
        if ch == "gta" and ig_gta_ready():
            ig = "instagrapi (%s), session %s" % (pc.env("IG_GTA_USERNAME"), "saved" if os.path.exists(IG_SESSION) else "not yet")
        out[ch] = {"instagram": ig,
                   "youtube": publish_youtube.check(ch).get("error") or "ready",
                   "instagram_keys": list(publish_instagram.keys(ch))}
    return out


# ---------- Pixel HQ telemetry (web_hq/) ----------
try:
    import hq_telemetry as _hq
    upload_gta_photo = _hq.traced("publisher", "Uploading photo to @gta6zone3...",
                                  done=lambda r: "Photo live: %s" % (r.get("url") or "ok"))(upload_gta_photo)
    upload_reel = _hq.traced("publisher", lambda account, *a, **k: "Uploading Reel (%s)..." % account,
                             done=lambda r: "Reel live (@%s): %s" % (r.get("account"), r.get("url") or "ok"))(upload_reel)
    publish_to = _hq.traced("publisher", lambda qid, channel, dry_run=False, **k: "Posting to %s%s..." % (channel, " (dry run)" if dry_run else ""),
                            done=lambda r: "Posted to %s" % r.get("channel"))(publish_to)
    _route_plain = route

    def route(qid):
        r = _route_plain(qid)
        if isinstance(r, dict) and r.get("mode") == "buttons" and r.get("ok"):
            _hq.report("publisher", "waiting", "Waiting for Yamen's tap (%s)" % r.get("channel"))
        return r
except Exception:
    pass


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    if a[0] == "--check":
        r = check()
    elif a[0] == "detect":
        r = {"channel": detect_channel(" ".join(a[1:]))}
    elif a[0] == "route":
        r = route(a[1])
    elif a[0] == "publish":
        r = publish(a[1], a[2], dry_run="--dry-run" in a)
    elif a[0] == "ig-login" and "--browser" in a:
        i = a.index("--browser")
        acc = a[a.index("--account") + 1] if "--account" in a else "gta"
        br = a[i + 1] if len(a) > i + 1 and not a[i + 1].startswith("--") else None
        r = ig_login_from_browser(br, acc)
    elif a[0] == "ig-login":
        try:
            cl = ig_gta_client(interactive=True)
            r = {"ok": True, "user": cl.username, "session": IG_SESSION}
        except Exception as e:
            r = {"ok": False, "error": _ig_error(e)}
            print("Password login failed, trying the browser session ...", flush=True)
            b = ig_login_from_browser()
            r = b if b.get("ok") else dict(r, browser=b)
    elif a[0] == "gta-reel":
        r = upload_gta_reel(a[1], " ".join(a[2:]) or None)
    else:
        r = {"ok": False, "error": "unknown command"}
    print(json.dumps(r, ensure_ascii=False, indent=1))

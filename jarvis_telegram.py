"""
jarvis_telegram.py - Jarvis on Telegram, called from vega_trade_bot.py's polling loop (one poller per bot token).

  on_voice(msg)    voice note from Yamen -> local Whisper (faster-whisper "base") -> Jarvis /api/chat
                   -> text reply + spoken Arabic reply (edge-tts ar-SA-HamedNeural -> OGG/Opus voice note).
                   Voice never reaches the trade-order parser: orders stay typed + "أكيد".
  on_callback(cq)  buttons under rendered videos: yt:pub:<id> -> YouTube Short upload, yt:skip:<id> -> ignore.

Only Yamen's own chat id (gold_alert.TELEGRAM_CHAT_ID) is served; everything else is ignored.
"""
import glob, json, os, re, subprocess, sys, tempfile, threading, time, urllib.request, uuid
import gold_alert as tg

HERE = os.path.dirname(os.path.abspath(__file__))
ME = str(tg.TELEGRAM_CHAT_ID).strip()

# Background workers run ONLY in the real bot process. vega_position_guard (and other scripts) import vega_trade_bot ->
# this module; before this guard they started a second, stale copy of every worker (double renders, MPT restarts).
MAIN_BOT = os.path.basename(sys.argv[0] if sys.argv else "").lower() == "vega_trade_bot.py"
if MAIN_BOT:
    try:                                    # every bot log line goes through one masking function (tokens, keys, cookies)
        import log_mask
        log_mask.install()
    except Exception as _e:
        print("log_mask not installed:", _e, flush=True)
    try:                                    # The Void: error watcher + auto-repair runs as long as the bot runs
        sys.path.insert(0, HERE)
        import void_resolver
        void_resolver.start_in_background()
    except Exception as _e:
        print("void_resolver not started:", _e, flush=True)
    def _hq_boot_guard():                   # after a reboot nothing else starts the HQ (:8780) before the healer's 10-min tick
        try:
            import time as _t, jarvis_healer
            _t.sleep(20)
            if not jarvis_healer.check_hq()[0]:
                print("HQ down at bot start -> starting web_hq/server.py:", jarvis_healer.fix_hq(), flush=True)
        except Exception as _e:
            print("hq boot guard:", _e, flush=True)
    threading.Thread(target=_hq_boot_guard, daemon=True, name="hq_boot").start()
    for _mod in ("data_vault", "gpu_worker", "higgsfield_inbox"):  # Vault Logger + FORGE heartbeat + Higgsfield_Inbox watcher (-> RTX 4070)
        try:
            __import__(_mod).start_in_background()
        except Exception as _e:
            print("%s not started:" % _mod, _e, flush=True)
    try:                                    # Warden: local file integrity / ports / session backup (defensive only)
        import integrity_guard
        integrity_guard.start_in_background()
    except Exception as _e:
        print("integrity_guard not started:", _e, flush=True)
    threading.Thread(target=lambda: _bot2_loop(), daemon=True, name="bot2").start()   # niche channel bot (if configured)
    try:                                    # account 2: English cyberpunk dystopia reels (local MPT), one at a time
        import niche_ai_history
        niche_ai_history.start_in_background()
    except Exception as _e:
        print("niche_ai_history not started:", _e, flush=True)
    try:                                    # HQ Idle Activities: light office life only while no real work runs
        import idle_activities
        idle_activities.start_in_background()
    except Exception as _e:
        print("idle_activities not started:", _e, flush=True)
    try:                                    # account 2 Autonomous Media Engine: trends -> Qwen episodes -> vault -> renders
        import media_engine
        media_engine.start_in_background()
    except Exception as _e:
        print("media_engine not started:", _e, flush=True)
    try:                                    # 24/7 GTA engine: render queue worker, trend radar, publish slots
        import gta_autopilot
        gta_autopilot.start_in_background()
    except Exception as _e:
        print("gta_autopilot not started:", _e, flush=True)
VOICE = "ar-SA-HamedNeural"
NO_WINDOW = 0x08000000
_model = None
_lock = threading.Lock()


def _api(method, params):
    for attempt in range(4):                     # Telegram 502 / timeouts come and go: retry 2, 5, 10 s
        req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (tg.TELEGRAM_TOKEN.strip(), method),
                                     data=json.dumps(params).encode("utf-8"), method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if (e.code < 500 and e.code != 429) or attempt == 3:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
        time.sleep((2, 5, 10)[attempt])


def _download(file_id, dst):
    path = _api("getFile", {"file_id": file_id})["result"]["file_path"]
    urllib.request.urlretrieve("https://api.telegram.org/file/bot%s/%s" % (tg.TELEGRAM_TOKEN.strip(), path), dst)
    return dst


def transcribe(audio_path):
    """Local speech-to-text, no cloud. The model loads once and stays in memory."""
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel("base", device="cpu", compute_type="int8")
        segs, info = _model.transcribe(audio_path, beam_size=1, vad_filter=True)
        return " ".join(s.text.strip() for s in segs).strip(), info.language


def ask_jarvis(text, lang):
    body = json.dumps({"message": text, "lang": lang if lang in ("ar", "de", "en") else "ar", "agent": "jarvis", "voice": True}).encode("utf-8")
    req = urllib.request.Request("http://127.0.0.1:8770/api/chat", data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=240) as r:
        j = json.loads(r.read().decode("utf-8"))
    reply = j.get("text") or ("خطأ: %s" % j.get("error", "no answer"))
    if j.get("confirms"):
        reply += "\n\n🔐 في طلب بدو موافقتك: افتح جارفيس واكبس Confirm."
    return reply


def send_voice(text, chat_id, agent="jarvis"):
    """Hybrid bilingual voice (jarvis_tts): ElevenLabs for managers / edge-tts free for robots, auto language +
    auto fallback -> mp3 -> ffmpeg OGG/Opus (Telegram voice note) -> sendVoice."""
    tmp = tempfile.mkdtemp(prefix="jv_")
    mp3, ogg = os.path.join(tmp, "a.mp3"), os.path.join(tmp, "a.ogg")
    spoken = text[:1500]
    try:
        import jarvis_tts
        r = jarvis_tts.synth(spoken, agent, out_mp3=mp3)
        if not (r and r.get("path") and os.path.exists(mp3)):   # last-resort: the old fixed Arabic edge voice
            subprocess.run(["edge-tts", "--voice", VOICE, "--text", spoken, "--write-media", mp3], capture_output=True, timeout=120, creationflags=NO_WINDOW)
    except Exception:
        subprocess.run(["edge-tts", "--voice", VOICE, "--text", spoken, "--write-media", mp3], capture_output=True, timeout=120, creationflags=NO_WINDOW)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-c:a", "libopus", "-b:a", "32k", ogg], capture_output=True, timeout=120, creationflags=NO_WINDOW)
    if not os.path.exists(ogg):
        return False
    boundary = uuid.uuid4().hex
    body = ("--%s\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n%s\r\n" % (boundary, chat_id)).encode("utf-8")
    body += ("--%s\r\nContent-Disposition: form-data; name=\"voice\"; filename=\"jarvis.ogg\"\r\nContent-Type: audio/ogg\r\n\r\n" % boundary).encode("utf-8")
    body += open(ogg, "rb").read() + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendVoice" % tg.TELEGRAM_TOKEN.strip(), data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8")).get("ok", False)


SHOTS = os.path.join(os.path.expanduser("~"), "Pictures", "Jarvis")


def new_screenshots(since):
    return sorted(p for p in glob.glob(os.path.join(SHOTS, "screen_*.png")) if os.path.getmtime(p) >= since - 1)[-3:]


def send_photo(path, chat_id, caption="📸 الشاشة هلأ"):
    """sendPhoto (Telegram limit 10 MB; bigger screenshots go as a document)."""
    method, field = ("sendPhoto", "photo") if os.path.getsize(path) < 9.5e6 else ("sendDocument", "document")
    boundary = uuid.uuid4().hex
    body = b""
    for k, v in (("chat_id", str(chat_id)), ("caption", caption)):
        body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode("utf-8")
    body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: image/png\r\n\r\n"
             % (boundary, field, os.path.basename(path))).encode("utf-8")
    body += open(path, "rb").read() + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
    req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (tg.TELEGRAM_TOKEN.strip(), method), data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8")).get("ok", False)
    except Exception as e:
        tg.send_telegram("📸 صوّرت الشاشة بس تيليغرام ما قبل ياخدها: %s" % str(e)[:150])
        return False


def on_voice(msg):
    chat = str((msg.get("chat") or {}).get("id"))
    if chat != ME:
        return
    v = msg.get("voice") or msg.get("audio") or {}
    if not v.get("file_id"):
        return
    try:
        src = _download(v["file_id"], os.path.join(tempfile.mkdtemp(prefix="jv_"), "in.ogg"))
        text, lang = transcribe(src)
        if not text:
            tg.send_telegram("🎙 ما فهمت التسجيل، جرّب مرة تانية.")
            return
        tg.send_telegram("🎙 سمعتك: " + text)
        t0 = time.time()
        reply = ask_jarvis(text, lang)
        tg.send_telegram(reply[:4000])
        send_new_files(t0, chat)                  # screenshot photo / Anschreiben PDF, not just a path
        send_voice(reply, chat)
    except Exception as e:
        tg.send_telegram("❌ ما قدرت عالج الرسالة الصوتية: %s" % str(e)[:200])


def on_callback(cq):
    if str((cq.get("from") or {}).get("id")) != ME:
        return
    data = cq.get("data") or ""
    msg = cq.get("message") or {}
    try:
        _api("answerCallbackQuery", {"callback_query_id": cq["id"]})
        _api("editMessageReplyMarkup", {"chat_id": msg["chat"]["id"], "message_id": msg["message_id"], "reply_markup": {"inline_keyboard": []}})
    except Exception:
        pass
    sys.path.insert(0, HERE)
    import publish_common as pc
    import importlib, publish_manager
    publish_manager = importlib.reload(publish_manager)       # always the current code, no bot restart needed
    if data.startswith("mdl_"):                 # /model buttons: switch Jarvis' brain
        import jarvis_commands as jc
        tg.send_telegram(jc.on_model_button(data))
        return
    if data.startswith(("hf_ok_", "hf_no_")):   # Higgsfield (browser) request: Yamen's go / no for the generation
        import higgsfield_bridge
        tg.send_telegram(higgsfield_bridge.on_button(data))
        return
    if data.startswith("img_cancel_"):          # cancel a scheduled image post
        import gta_autopilot
        tg.send_telegram(gta_autopilot.cancel_image(data) or "؟")
        return
    if data.startswith("trend_"):               # trend radar pick -> render queue
        import gta_autopilot
        tg.send_telegram(gta_autopilot.on_trend_button(data) or "؟")
        return
    if publish_manager.is_button(data):         # clipper buttons: GTA / general / both / cancel (publish_manager.py)
        if not data.startswith(("clip:skip:", "dismiss_", "pub_sched_", "pub_img_")):
            tg.send_telegram("📤 عم انشر الريلز...")
        ans = publish_manager.on_button(data)
        if ans != "":                               # "" = the button already answered with its own message (photo preview)
            tg.send_telegram(ans or "؟")
        return
    if data.startswith("yt:pub:"):              # buttons on videos sent before the multi-platform update
        data = "pub:yt:" + data[7:]
    elif data.startswith("yt:skip:"):
        data = "pub:skip:" + data[8:]
    parts = data.split(":")
    if len(parts) != 3 or parts[0] != "pub":
        return
    where, qid = parts[1], parts[2]
    if where == "skip":
        pc.queue_set(qid, status="skipped")
        tg.send_telegram("تمام، تجاهلت الفيديو. ما انتشر.")
        return
    import publish_youtube, publish_instagram, publish_tiktok
    targets = {"yt": ("YouTube", publish_youtube), "ig": ("Instagram", publish_instagram), "tt": ("TikTok", publish_tiktok)}
    for key in (["yt", "ig", "tt"] if where == "all" else [where]):
        name, mod = targets[key]
        tg.send_telegram("🚀 عم انشر على %s..." % name)
        r = mod.publish(qid)
        tg.send_telegram("✅ %s: %s" % (name, r.get("url", "تم")) if r.get("ok") else "❌ %s ما انتشر: %s" % (name, r.get("error", "?")))


def _hq(state, status=""):
    try:
        import hq_telemetry
        hq_telemetry.report("jarvis", state, status)
    except Exception:
        pass


def _ceo(fn, status, done):
    """Jarvis at the CEO desk is busy while a Telegram task is handled."""
    def run(*a):
        _hq("active", status)
        try:
            fn(*a)
            _hq("done", done)
        except Exception as e:
            _hq("error", "%s: %s" % (type(e).__name__, e))
            raise
    return run


def _send_gta_waiting(txt="", limit=5):
    """Newest waiting reels (video file still on disk) -> one message each with the publish buttons.
    Nothing is published here; publishing happens only when Yamen taps a button."""
    import publish_common as pc, publish_manager
    n = re.search(r"\d+", txt or "")
    limit = max(1, min(int(n.group(0)), 15)) if n else limit
    items = [(qid, it) for qid, it in pc.queue_all().items()
             if it.get("status") == "waiting" and os.path.exists(it.get("path") or "")]
    items.sort(key=lambda kv: str(kv[1].get("at") or ""), reverse=True)
    if not items:
        tg.send_telegram("🎮 ما في ريلز بالطابور هلق. ابعتلي رابط فيديو وبقصّلك ريل جديد.")
        return
    tg.send_telegram("🎮 عندك %d ريل بالطابور. هي أحدث %d، اكبس الزر تحت اللي بدك تنشره:" % (len(items), min(limit, len(items))))
    for qid, it in items[:limit]:
        _api("sendMessage", {"chat_id": ME, "text": "🎬 %s\n🕒 %s" % ((it.get("title") or qid)[:200], str(it.get("at") or "")[:16].replace("T", " ")),
                             "reply_markup": publish_manager.buttons(qid)})
    if len(items) > limit:
        tg.send_telegram("لتشوف أكتر اكتب: Publish GTA 10")


def dispatch(update):
    """Called by vega_trade_bot for every update; returns True if handled here (runs in its own thread)."""
    m = update.get("message") or {}
    if m.get("voice") or m.get("audio"):
        threading.Thread(target=_ceo(on_voice, "Telegram: voice note", "Voice note answered"), args=(m,), daemon=True).start()
        return True
    if update.get("callback_query"):
        threading.Thread(target=_ceo(on_callback, "Telegram: button tap", "Button handled"), args=(update["callback_query"],), daemon=True).start()
        return True
    # typed messages for Jarvis (never trade orders): links ("قص لي هالفيديو https://...") and job/application requests
    txt = m.get("text") or ""
    mine = str((m.get("chat") or {}).get("id")) == ME
    # "Publish GTA" / "نشر GTA" / /gta typed as text: resend the waiting reels with their real publish buttons
    if mine and re.match(r"(?i)^\s*/(clip|reel)(@\S+)?\s*$", txt):   # bare /clip: ask for the link (never the order parser)
        threading.Thread(target=tg.send_telegram, args=("🎬 ابعتلي الرابط لحاله (يوتيوب، تيك توك، X، تويتش، بث مباشر...) "
                                                       "وبرجعلك ريل 9:16 مع الوصف والهاشتاغات وأزرار النشر.",), daemon=True).start()
        return True
    if mine and re.match(r"(?i)^\s*(/gta\b|publish\s*gta|نشر\s*(gta|جي ?تي ?اي))", txt):
        threading.Thread(target=_ceo(_send_gta_waiting, "Telegram: Publish GTA", "Waiting reels sent"), args=(txt,), daemon=True).start()
        return True
    if mine and re.match(r"(?i)^/niche\b", txt.strip()):
        def _niche(m):
            import niche_ai_history as nh
            idea = re.sub(r"(?i)^/niche(@\S+)?", "", (m.get("text") or "")).strip()
            n, idea, known = nh.add(idea, "telegram")
            tg.send_telegram("🌌 %s\nالفكرة: %s\n(محلي بـ MoneyPrinterTurbo، بيوصلك الريل عبوت الحساب التاني مع أزرار النشر)" % (
                "موجودة بالطابور من قبل" if known else "دخلت طابور الحساب التاني (رقم %d)" % n, idea))
        threading.Thread(target=_ceo(_niche, "Telegram: /niche", "Niche idea queued"), args=(m,), daemon=True).start()
        return True
    if mine and re.match(r"(?i)^/deep_research\b", txt.strip()):
        def _dr(m):
            q = re.sub(r"(?i)^/deep_research(@\S+)?", "", (m.get("text") or "")).strip()
            if not q:
                tg.send_telegram("🔎 اكتب سؤال البحث بعد /deep_research")
                return
            tg.send_telegram("🔎 عم يبحث عميق محلياً (Ollama)… بوصلك أول ما يجهز.")
            import deep_research
            r = deep_research.run(q)
            out = ("🔎 بحث عميق: %s\n\n%s" % (q, r.get("summary", ""))) if r.get("ok") else ("🔎 البحث فشل: %s" % r.get("error"))
            tg.send_telegram(out[:3800])
        threading.Thread(target=_ceo(_dr, "Telegram: /deep_research", "Deep research done"), args=(m,), daemon=True).start()
        return True
    if mine and re.match(r"(?i)^/mobile\b", txt.strip()):
        threading.Thread(target=on_mobile, args=(m,), daemon=True).start()
        return True
    if mine and re.match(r"(?i)^/trends?\b", txt.strip()):
        def _trends(m):
            import gta_autopilot
            tg.send_telegram("📡 عم دوّر على أقوى فيديوهات GTA 6 هلأ...")
            if not gta_autopilot.trends():
                tg.send_telegram("📡 ما لقيت شي هلأ، جرّب بعد شوي.")
        threading.Thread(target=_ceo(_trends, "Telegram: /trends", "Trend list sent"), args=(m,), daemon=True).start()
        return True
    if mine and re.match(r"(?i)^/(wake_up|work)\b", txt.strip()):
        threading.Thread(target=_ceo(on_wake, "Telegram: /wake_up", "Team is awake"), args=(m,), daemon=True).start()
        return True
    cmd = re.match(r"(?i)^/(render_hero|hero|render|waiting|status|model)(?:@\S+)?\s*(.*)$", txt.strip()) if mine else None
    if cmd:                                              # Jarvis control: render / publish buttons / system report / Higgsfield hero
        import jarvis_commands as jc
        fn = {"render": lambda m: jc.render(cmd.group(2)), "waiting": lambda m: jc.waiting(), "status": lambda m: jc.status(), "model": lambda m: jc.model(),
              "hero": lambda m: jc.hero(cmd.group(2)), "render_hero": lambda m: jc.render_hero(cmd.group(2))}[cmd.group(1).lower()]
        threading.Thread(target=_ceo(fn, "Telegram: /%s" % cmd.group(1).lower(), "Done"), args=(m,), daemon=True).start()
        return True
    pub = re.match(r"(?i)^/publish_(tiktok|insta|both)(?:@\S+)?\s+([0-9a-fA-F]+)", txt.strip()) if mine else None
    if pub:                                              # manual publish of a finished hero reel: Yamen's own tap
        import jarvis_commands as jc
        kind, qid = pub.group(1).lower(), pub.group(2).lower()
        threading.Thread(target=_ceo(lambda m: jc.publish_job(kind, qid), "Telegram: /publish_%s" % kind, "Publish handled"),
                         args=(m,), daemon=True).start()
        return True
    if mine and txt.strip().lower().startswith("/generate_video"):
        threading.Thread(target=_ceo(on_generate_video, "Telegram: /generate_video -> Studio", "Video request handled"),
                         args=(m,), daemon=True).start()
        return True
    if mine and txt.strip().lower().startswith("/test_publish"):
        threading.Thread(target=_ceo(on_test_publish, "Telegram: /test_publish", "Test publish handled"), args=(m,), daemon=True).start()
        return True
    only_link = re.fullmatch(r"\s*https?://\S+\s*", txt or "")   # a bare link of any site -> try to make a reel from it
    if mine and (VIDEO_LINK.search(txt) or only_link) and not JOB_WORDS.search(txt):
        threading.Thread(target=_ceo(on_video_link, "Telegram: video link -> Clipper", "Link handled"), args=(m,), daemon=True).start()
        return True
    if mine and (re.search(r"https?://", txt) or JOB_WORDS.search(txt)):
        threading.Thread(target=_ceo(on_jarvis_text, "Telegram: thinking about your message", "Answered"), args=(m,), daemon=True).start()
        return True
    return False


JOB_WORDS = re.compile(r"(?i)(وظيف|وظائف|فرص عمل|دور(لي)? على شغل|anschreiben|lebenslauf|bewerbung|سيرة ذاتية|سي في|\bcv\b|stellen(angebot|anzeige)?\b|\bjobs?\b)")
DOCS = os.path.join(os.path.expanduser("~"), "Documents", "Jarvis", "Bewerbungen")


def new_docs(since):
    return sorted(p for p in glob.glob(os.path.join(DOCS, "*.pdf")) if os.path.getmtime(p) >= since - 1)[-3:]


def _doc_card(path):
    from team.report import card
    kind = "Anschreiben" if "anschreiben" in os.path.basename(path).lower() else "Lebenslauf" if "lebenslauf" in os.path.basename(path).lower() else "مستند"
    return card("%s جاهز (PDF)" % kind, path, "راجعه قبل ما تبعته لأي حدا (أنا ما ببعت شي لأي شركة)",
                "قلّي إذا بدك تعديل، أو اطلب Anschreiben لوظيفة تانية")


def send_document(path, chat_id, caption=None):
    caption = caption or _doc_card(path)
    boundary = uuid.uuid4().hex
    body = b""
    for k, v in (("chat_id", str(chat_id)), ("caption", caption)):
        body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode("utf-8")
    body += ("--%s\r\nContent-Disposition: form-data; name=\"document\"; filename=\"%s\"\r\nContent-Type: application/pdf\r\n\r\n"
             % (boundary, os.path.basename(path))).encode("utf-8")
    body += open(path, "rb").read() + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendDocument" % tg.TELEGRAM_TOKEN.strip(), data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8")).get("ok", False)
    except Exception as e:
        tg.send_telegram("📄 الملف جاهز على اللابتوب بس تيليغرام ما قبله: %s" % str(e)[:150])
        return False


def send_new_files(t0, chat):
    """Screenshots and PDFs Jarvis made while answering go to Yamen as real files."""
    for shot in new_screenshots(t0):
        send_photo(shot, chat)
    for doc in new_docs(t0):
        send_document(doc, chat)


def on_jarvis_text(msg):
    try:
        chat = str(msg["chat"]["id"])
        tg.send_telegram("🔗 وصلني الرابط، عم فرجيه لجارفيس..." if re.search(r"https?://", msg["text"]) else "🧠 عم اشتغل عليها...")
        t0 = time.time()
        tg.send_telegram(ask_jarvis(msg["text"], "ar")[:4000])
        send_new_files(t0, chat)
    except Exception as e:
        tg.send_telegram("❌ جارفيس ما رد: %s" % str(e)[:200])


# ---------- video links -> clipper directly (no LLM in between), every failure reported ----------

VIDEO_LINK = re.compile(r"(?i)https?://(?:www\.|m\.)?(?:youtube\.com/|youtu\.be/|tiktok\.com/|vm\.tiktok\.com/|instagram\.com/(?:reel|reels|p|tv)/|"
                        r"(?:x|twitter)\.com/\S+/status/|twitch\.tv/|clips\.twitch\.tv/|kick\.com/|fb\.watch/|facebook\.com/\S*(?:video|watch|reel)|"
                        r"vimeo\.com/|streamable\.com/|reddit\.com/r/\S+/comments/|dailymotion\.com/)\S*")
CLIP_JOBS = os.path.join(HERE, "logs", "clip_jobs")
CLIPS = os.path.join(HERE, "logs", "clips")
PY = os.path.join(os.path.dirname(sys.executable), "python.exe")


def _channel_hint(txt):
    t = txt.lower()
    if re.search(r"\bgta\b|جي ?تي ?اي|قناة الألعاب|قناة الالعاب", t):
        return "gta"
    if re.search(r"\b(main|general)\b|العامة", t):
        return "main"
    return "auto"


def on_video_link(msg):
    """Link -> gta_autopilot render queue (one render at a time) -> reel + buttons, or the exact error (worker reports)."""
    txt = msg.get("text") or ""
    hit = VIDEO_LINK.search(txt) or re.search(r"https?://\S+", txt)
    url = hit.group(0).rstrip(").,>")
    import gta_autopilot
    was_busy = gta_autopilot.busy() or bool(gta_autopilot._load(gta_autopilot.RQ, []))
    pos, known = gta_autopilot.enqueue(url, _channel_hint(txt), source="telegram")
    if known:
        tg.send_telegram("🔁 هالرابط بالطابور أو انقص هالأسبوع:\n" + url)
    elif was_busy:
        tg.send_telegram("⏳ جاري تحميل وقص الفيديو... بالدور رقم %d (في رندر شغّال هلأ)\n%s" % (pos, url))
    else:
        tg.send_telegram("⏳ جاري تجهيز الريل... (تحميل، أحلى لقطات، قص 9:16 على كرت الشاشة)\n"
                         "إذا كان بث مباشر باخد آخر 10 دقايق منه.\n" + url)


def latest_clip():
    clips = sorted(glob.glob(os.path.join(CLIPS, "*", "clip.mp4")), key=os.path.getmtime)
    return clips[-1] if clips else None


def on_test_publish(msg):
    """/test_publish: newest clip -> publish_manager.upload_gta_reel() via ig_session.json -> exact result back."""
    import importlib, traceback, publish_manager
    pm = importlib.reload(publish_manager)
    try:
        path = latest_clip()
        if not path:
            tg.send_telegram("🧪 ما في ولا كليب بـ logs/clips. ابعتلي رابط أول.")
            return
        import publish_common as pc
        item = next((v for v in pc.queue_all().values() if os.path.normcase(str(v.get("path"))) == os.path.normcase(path)), {})
        caption = pm._gta_caption(item) if item else None
        tg.send_telegram("🧪 test_publish: عم انشر %s\nالجلسة: %s" % (
            os.path.relpath(path, HERE), "ig_session.json ✅" if os.path.exists(pm.IG_SESSION) else "ما في ig_session.json ❌"))
        r = pm.upload_gta_reel(path, caption)
        if r.get("ok"):
            from team.report import card
            tg.send_telegram(card("نشر تجريبي على Instagram (@%s) عبر الجلسة" % (r.get("account") or "?"), r.get("url") or path,
                                  None, "شوف الريل على الحساب، وبعدين كمّل بالأزرار العادية"))
        else:
            tg.send_telegram("❌ النشر فشل:\n%s" % str(r.get("error"))[:3500])
    except Exception:
        tg.send_telegram("❌ test_publish crash:\n" + traceback.format_exc()[-3500:])


# ---------- /generate_video <idea> -> local MoneyPrinterTurbo (never an external video API) ----------

def on_generate_video(msg):
    txt = (msg.get("text") or "").strip()
    prompt = re.sub(r"^/generate_video(@\S+)?", "", txt, flags=re.I).strip()
    ch = "auto"
    m = re.search(r"(?i)(?:^|\s)--?(gta|main)\b", prompt)
    if m:
        ch, prompt = m.group(1).lower(), (prompt[:m.start()] + prompt[m.end():]).strip()
    if len(prompt) < 3:
        tg.send_telegram("🎬 اكتب الفكرة بعد الأمر، مثلاً:\n/generate_video أسرار خريطة GTA 6\n(أو حط سكربت عربي جاهز، أو حوار [role]: ...)")
        return
    tg.send_telegram("🎬 عم اعمل الفيديو محلياً عبر MoneyPrinterTurbo...\nالفكرة: %s\n(بياخد 3-10 دقايق، بيوصلك مع أزرار النشر)" % prompt[:300])
    import importlib, local_video_generator as lvg
    lvg = importlib.reload(lvg)
    r = lvg.generate_video(prompt, ch)
    if not r.get("ok"):
        tg.send_telegram("❌ الفيديو ما طلع: %s" % str(r.get("error"))[:800])
        return
    tele = (r.get("route") or {}).get("telegram") or {}
    if not tele.get("sent"):
        tg.send_telegram("⚠️ الفيديو جاهز بس ما انبعت لتيليغرام: %s\n%s" % (
            str(tele.get("error") or tele.get("response") or tele)[:300], r.get("video")))


# ---------- /wake_up, /work: boss whip in the Pixel HQ + safe status sweep (team/wake.py) ----------

def _hq_url():
    """Tailscale URL of the Pixel HQ (written by web_hq/server.py at start), else the Wi-Fi one."""
    try:
        lines = open(os.path.join(HERE, "logs", "hq_urls.txt"), encoding="utf-8").read().splitlines()
        pick = [l for l in lines if "Tailscale" in l] or [l for l in lines if "Mobile" in l]
        return re.search(r"https?://\S+", pick[0]).group(0) if pick else ""
    except Exception:
        return ""


def on_wake(msg):
    from team import wake
    from team.report import card
    r = wake.wake_up("telegram")
    if not r.get("ok"):
        tg.send_telegram("⚡ %s" % r.get("error"))
        return
    waiting = any(a == "publisher" and s == "waiting" for a, s, t in r["sweep"])
    url = _hq_url()
    tg.send_telegram(card("⚡ صحّيت الفريق! " + wake.MESSAGE + "\n" + wake.summary(r), url or None,
                          "في ريلز ناطرة كبستك على أزرارها" if waiting else None,
                          ("تفرّج عالمكتب: " + url) if url else "ابعتلي رابط جديد للقص"))


# ---------- /mobile: the Pixel HQ links (with the private key for the CEO chat) ----------

def on_mobile(msg):
    try:
        lines = open(os.path.join(HERE, "logs", "hq_urls.txt"), encoding="utf-8").read().splitlines()
        key = open(os.path.join(HERE, "logs", "hq_key.txt"), encoding="utf-8").read().strip()
    except Exception:
        tg.send_telegram("🏢 المقر مش شغّال هلأ. شغّله على اللابتوب: web_hq\\start_hq.cmd")
        return
    urls = [re.search(r"https?://\S+", l).group(0) for l in lines if "Mobile" in l and re.search(r"https?://\S+", l)]
    out = ["🏢 Jarvis HQ — Live Office"]
    for u, l in zip(urls, [l for l in lines if "Mobile" in l]):
        out.append("%s %s/?key=%s" % ("🌐 Tailscale (من أي مكان):" if "Tailscale" in l else "📶 نفس الـ Wi-Fi:", u.rstrip("/"), key))
    out.append("\nالمفتاح بالرابط بيفتحلك شات جارفيس من المقر. لا تبعت الرابط لحدا.")
    tg.send_telegram("\n".join(out))


# ---------- Telegram bot 2 (niche channel): its own buttons + answers, only Yamen may press them ----------

def _bot2_loop():
    import importlib, multi_config as mc
    offset = None
    while True:
        if not mc.bot2_ready():
            time.sleep(300)
            continue
        try:
            d = mc.tg2_api("getUpdates", {"timeout": 30, "offset": offset, "allowed_updates": ["callback_query", "message"]}, timeout=45)
            owners = {ME, mc.bot2()[1]}
            for u in d.get("result", []):
                offset = u["update_id"] + 1
                cq = u.get("callback_query")
                if cq and str((cq.get("from") or {}).get("id")) in owners:
                    mc.tg2_api("answerCallbackQuery", {"callback_query_id": cq["id"]})
                    msg = cq.get("message") or {}
                    try:
                        mc.tg2_api("editMessageReplyMarkup", {"chat_id": msg["chat"]["id"], "message_id": msg["message_id"],
                                                             "reply_markup": {"inline_keyboard": []}})
                    except Exception:
                        pass
                    import publish_manager
                    pm = importlib.reload(publish_manager)
                    data = cq.get("data") or ""
                    if pm.is_button(data):
                        if not data.startswith(("dismiss_", "pub_sched_", "pub_img_")):
                            mc.tg2_send("📤 عم انشر...")
                        ans = pm.on_button(data)
                        if ans:
                            mc.tg2_send(ans)
                m = u.get("message") or {}
                if m and str((m.get("chat") or {}).get("id")) in owners and (m.get("text") or "").startswith("/start"):
                    mc.tg2_send("🌌 بوت الحساب التاني شغّال: هون بيوصلك ريلز سايبربنك ديستوبيا (إنجليزي) مع أزرار النشر.\n"
                                "ابعت /niche لفكرة عشوائية، أو /niche What if ... لفكرتك.")
                elif m and str((m.get("chat") or {}).get("id")) in owners and (m.get("text") or "").startswith("/niche"):
                    import niche_ai_history as nh
                    n, idea, known = nh.add(re.sub(r"(?i)^/niche(@\S+)?", "", m.get("text") or "").strip(), "bot2")
                    mc.tg2_send("🌌 %s\n%s" % ("موجودة من قبل" if known else "دخلت الطابور (رقم %d)" % n, idea))
        except Exception as e:
            print("bot2:", e, flush=True)
            time.sleep(15)

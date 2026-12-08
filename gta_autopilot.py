"""
gta_autopilot.py - the 24/7 GTA engine. 100% local + free: yt-dlp, ffmpeg, video_clipper.py, MoneyPrinterTurbo.

What runs on its own (thread inside the Telegram bot, started by jarvis_telegram):
  * render worker   logs/render_queue.json -> video_clipper (9:16, raw GTA style, 192k audio) -> Telegram video + buttons.
                    One render at a time, non-stop while the queue has links. Telegram links also go through this queue.
  * trend radar     13:30 and 19:30 (and /trends): top GTA 6 videos from YouTube (yt-dlp search) and r/GTA6 (official
                    RSS feed) -> a numbered list on Telegram with [✂️ n] buttons. Yamen picks; nothing is queued by itself
                    (they are other people's videos: only Yamen decides what he has the right to cut and post).
  * image posts     14:30 and 20:30: a 1080x1350 still of one of OUR reels, only after Yamen tapped [🖼] on that reel
                    (he gets the exact photo + caption first, with a ❌ to cancel). Max 2 per day, GTA account.
  * publish slots   14:00 and 20:00: the reel Yamen tapped [⏰ بالموعد] on is posted in the next slot
                    (CLAUDE.md: publish only on Yamen's tap - the tap is the schedule button). Max 2 per day.
                    Cooldown + The Void's back-off hold still apply (publish_manager).
  * dashboard       logs/autopilot_state.json -> web_hq "Live Tasks & Missions" board.

  python gta_autopilot.py trends            scan now and send the list
  python gta_autopilot.py enqueue <url> [gta|main|auto]
  python gta_autopilot.py state
"""
import datetime, html, json, os, re, socket, subprocess, sys, threading, time, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

LOGS = os.path.join(HERE, "logs")
RQ = os.path.join(LOGS, "render_queue.json")
DONE = os.path.join(LOGS, "render_done.json")
SCHED = os.path.join(LOGS, "publish_schedule.json")
STATE = os.path.join(LOGS, "autopilot_state.json")
TRENDS = os.path.join(LOGS, "trends.json")
JOBS = os.path.join(LOGS, "clip_jobs")
PY = os.path.join(os.path.dirname(sys.executable), "python.exe")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SLOTS = ("14:00", "20:00")                 # reels
IMG_SLOTS = ("14:30", "20:30")             # image posts (a still of our own reel), 30 min after the reel = past the cooldown
MAX_IMAGES_PER_DAY = 2
TREND_TIMES = ("13:30", "19:30")
MAX_POSTS_PER_DAY = 2
UA = "JarvisLocal/1.0 (personal dashboard)"
_lock = threading.Lock()
_cur = {"job": None}


# ---------- small json store ----------

def _load(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def _save(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _tg(text, keyboard=None):
    try:
        import gold_alert
        if keyboard is None:
            return gold_alert.send_telegram(text[:4000])
        body = json.dumps({"chat_id": str(gold_alert.TELEGRAM_CHAT_ID).strip(), "text": text[:4000],
                           "reply_markup": keyboard}).encode("utf-8")
        req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % gold_alert.TELEGRAM_TOKEN.strip(),
                                     data=body, method="POST", headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()
    except Exception as e:
        print("autopilot tg:", e, flush=True)


# ---------- render queue ----------

def enqueue(url, channel="auto", title="", source="telegram"):
    """-> (position 1-based, already_known). Same URL twice (queued or rendered in the last 7 days) is skipped."""
    with _lock:
        q = _load(RQ, [])
        done = _load(DONE, [])
        # only links that became a reel count as "known"; failed tries and live streams can always be sent again
        recent = {d.get("url") for d in done if d.get("ok") and not d.get("live") and time.time() - d.get("ts", 0) < 7 * 86400}
        if url in recent or any(j.get("url") == url for j in q) or (_cur["job"] or {}).get("url") == url:
            return 0, True
        q.append({"url": url, "channel": channel or "auto", "title": title[:120], "source": source,
                  "added": datetime.datetime.now().isoformat(timespec="seconds")})
        _save(RQ, q)
        pos = len(q) + (1 if _cur["job"] else 0)
    hq.report("clipper", "waiting" if _cur["job"] else "active", "Queue: %d waiting" % len(q))
    write_state()
    return pos, False


def busy():
    return _cur["job"] is not None


def run_job(job):
    """One clip from the queue -> video_clipper --job (it sends the reel + buttons, or the exact error)."""
    _cur["job"] = dict(job, started=time.time())
    write_state()
    os.makedirs(JOBS, exist_ok=True)
    f = os.path.join(JOBS, time.strftime("%Y%m%d_%H%M%S") + "_auto.json")
    args = {"url": job["url"], "channel": job.get("channel", "auto")}
    if job.get("channel") == "gta":
        args["style"] = "raw"
    if job.get("title"):
        args["title"] = job["title"]
    json.dump(args, open(f, "w", encoding="utf-8"), ensure_ascii=False)
    ok = live = False
    try:
        p = subprocess.run([PY, os.path.join(HERE, "video_clipper.py"), "--job", f], cwd=HERE, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=3600, creationflags=NO_WINDOW,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        res_file = f[:-5] + ".result.json"
        if not os.path.exists(res_file):
            tail = "\n".join((p.stderr or p.stdout or "no output").strip().splitlines()[-6:])
            _tg("❌ القص وقع قبل ما يخلص (exit %s):\n%s" % (p.returncode, tail[-900:]))
            hq.report("clipper", "error", "Clipper crashed (exit %s)" % p.returncode)
        else:
            r = json.load(open(res_file, encoding="utf-8"))
            ok = bool(r.get("ok"))
            live = bool(r.get("live"))
            tele = (r.get("route") or {}).get("telegram") or {}
            if ok and not tele.get("sent"):
                _tg("⚠️ الريل جاهز بس ما انبعت لتيليغرام: %s\n%s" % (str(tele.get("error") or tele)[:300], r.get("video")))
    except subprocess.TimeoutExpired:
        _tg("❌ القص أخد أكتر من ساعة ووقفته: " + job["url"])
        hq.report("clipper", "error", "Render timed out (60 min)")
    except Exception as e:
        _tg("❌ معالجة الرابط فشلت: %s: %s" % (type(e).__name__, str(e)[:300]))
    with _lock:
        done = _load(DONE, [])
        done.append({"url": job["url"], "ts": time.time(), "ok": ok, "live": live, "title": job.get("title", "")})
        _save(DONE, done[-500:])
    _cur["job"] = None
    write_state()


def _next_job():
    with _lock:
        q = _load(RQ, [])
        if not q:
            return None
        job, rest = q[0], q[1:]
        _save(RQ, rest)
        return job


# ---------- trend radar (suggestions only) ----------

def _youtube(n=8):
    import yt_dlp
    out = []
    with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True, "skip_download": True, "no_warnings": True}) as y:
        for q in ("ytsearch15:GTA 6 #shorts", "ytsearch15:GTA 6 news today"):
            try:
                for e in (y.extract_info(q, download=False) or {}).get("entries") or []:
                    if e and e.get("url") and (e.get("duration") or 999) <= 900:
                        out.append({"src": "YouTube", "title": e.get("title") or "", "url": e["url"],
                                    "score": int(e.get("view_count") or 0), "dur": e.get("duration")})
            except Exception as ex:
                print("yt search:", ex, flush=True)
    seen, uniq = set(), []
    for v in sorted(out, key=lambda x: -x["score"]):
        if v["url"] not in seen:
            seen.add(v["url"]); uniq.append(v)
    return uniq[:n]


def _reddit(n=6):
    """r/GTA6 top of the day via the official RSS feed (the JSON API blocks bots; we do not work around that)."""
    req = urllib.request.Request("https://www.reddit.com/r/GTA6/top.rss?t=day", headers={"User-Agent": UA})
    xml = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    out = []
    for ent in re.findall(r"<entry>(.*?)</entry>", xml, re.S):
        title = html.unescape(re.sub(r"<.*?>", "", (re.search(r"<title>(.*?)</title>", ent, re.S) or [None, ""])[1]))
        link = (re.search(r'<link href="([^"]+)"', ent) or [None, ""])[1]
        content = html.unescape((re.search(r"<content[^>]*>(.*?)</content>", ent, re.S) or [None, ""])[1])
        if re.search(r"v\.redd\.it|youtu\.?be|streamable|clips\.twitch", content) and link:
            out.append({"src": "Reddit r/GTA6", "title": title, "url": link, "score": 0})
    return out[:n]


def trends(send=True):
    items = []
    for fn in (_youtube, _reddit):
        try:
            items += fn()
        except Exception as e:
            print("trends %s: %s" % (fn.__name__, e), flush=True)
    items = items[:10]
    for it in items:
        it["id"] = uuid.uuid4().hex[:8]
    _save(TRENDS, {"at": time.time(), "items": items})
    hq.report("jarvis", "done", "Trend radar: %d GTA videos found" % len(items))
    if send and items:
        from team.report import card
        lines = ["%d. [%s] %s%s" % (i + 1, it["src"], it["title"][:70], ("  👁 %s" % f"{it['score']:,}") if it["score"] else "")
                 for i, it in enumerate(items)]
        kb = {"inline_keyboard": [[{"text": "✂️ %d" % (i + 1), "callback_data": "trend_" + it["id"]} for i, it in
                                   enumerate(items[r:r + 5], r)] for r in range(0, len(items), 5)]}
        _tg(card("رادار GTA 6: أقوى %d فيديو هلأ\n%s" % (len(items), "\n".join(lines)), TRENDS,
                 "اكبس ✂️ على اللي بدك ينقص (هي فيديوهات ناس تانيين: اختار بس اللي عندك حق تنشره أو بتضيف عليه تعليقك)",
                 "اللي بتختاره بيدخل الطابور وبيوصلك ريل جاهز مع أزرار النشر"), kb)
    return items


def on_trend_button(data):
    m = re.match(r"^trend_([0-9a-f]{8})$", str(data or ""))
    if not m:
        return None
    it = next((x for x in _load(TRENDS, {}).get("items", []) if x.get("id") == m.group(1)), None)
    if not it:
        return "هالاقتراح قديم، اطلب /trends من جديد"
    pos, known = enqueue(it["url"], "gta", it["title"], it["src"])
    return "✂️ موجود من قبل بالطابور أو انعمل هالأسبوع." if known else "✂️ دخل الطابور (رقم %d): %s" % (pos, it["title"][:80])


# ---------- publish slots (only reels Yamen tapped ⏰ on) ----------

def next_slot(after=None, slots=SLOTS):
    now = after or datetime.datetime.now()
    for day in (0, 1):
        for s in slots:
            h, m = map(int, s.split(":"))
            t = (now + datetime.timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)
            if t > now:
                return t
    return None


def _sched(kind):
    return [x for x in _load(SCHED, []) if x.get("kind", "reel") == kind]


def schedule(qid, channel="gta"):
    sch = _load(SCHED, [])
    if any(x.get("qid") == qid and x.get("kind", "reel") == "reel" for x in sch):
        return "⏰ هالريل مجدول من قبل."
    sch.append({"qid": qid, "kind": "reel", "channel": channel, "added": time.time()})
    _save(SCHED, sch)
    write_state()
    slot = next_slot()
    from team.report import card
    return card("انجدول الريل للنشر (%d بالدور)" % len(_sched("reel")), None, None,
                "بينزل بموعد %s (14:00 و 20:00، أقصى %d باليوم)" % (slot.strftime("%H:%M %d.%m") if slot else "?", MAX_POSTS_PER_DAY))


# ---------- image posts: a still frame of our own reel (4:5, 1080x1350) ----------

STILLS = os.path.join(LOGS, "stills")


def make_still(video, out):
    """Most representative frame of the reel (ffmpeg 'thumbnail' filter) -> 1080x1350 portrait JPG for an Instagram photo."""
    import video_clipper
    ff = video_clipper.ffmpeg()
    dur = video_clipper.probe_duration(video) or 10
    os.makedirs(os.path.dirname(out), exist_ok=True)
    vf = "thumbnail=90,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1350:(iw-1080)/2:(ih-1350)/2,eq=contrast=1.06:saturation=1.12"
    subprocess.run([ff, "-y", "-v", "error", "-ss", "%.2f" % max(0, dur * 0.25), "-t", "%.2f" % max(2, dur * 0.6), "-i", video,
                    "-vf", vf, "-frames:v", "1", "-q:v", "2", out], capture_output=True, timeout=180, creationflags=NO_WINDOW)
    if not os.path.exists(out) or os.path.getsize(out) < 5000:
        raise RuntimeError("ffmpeg could not make a still from %s" % video)
    return out


def _send_photo(path, caption, keyboard=None):
    import gold_alert
    boundary = uuid.uuid4().hex
    fields = [("chat_id", str(gold_alert.TELEGRAM_CHAT_ID).strip()), ("caption", caption[:1024])]
    if keyboard:
        fields.append(("reply_markup", json.dumps(keyboard)))
    body = b"".join(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode("utf-8") for k, v in fields)
    body += ("--%s\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"%s\"\r\nContent-Type: image/jpeg\r\n\r\n"
             % (boundary, os.path.basename(path))).encode("utf-8") + open(path, "rb").read() + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendPhoto" % gold_alert.TELEGRAM_TOKEN.strip(), data=body,
                                 method="POST", headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8")).get("ok", False)


def schedule_image(qid):
    """Yamen tapped 🖼 on a reel: make the still, queue it for the next image slot, show him the exact photo + caption."""
    import publish_common as pc, publish_manager as pm
    item = pc.queue_get(qid) or {}
    if not item or not os.path.exists(str(item.get("path"))):
        return "🖼 ما لقيت الريل الأصلي على اللابتوب."
    if (item.get("channel") or "gta") != "gta":
        return "🖼 الصور بتنزل بس على قناة GTA (@gta6zone3) هلأ."
    if any(x.get("qid") == qid and x.get("kind") == "image" for x in _load(SCHED, [])):
        return "🖼 صورة هالريل مجدولة من قبل."
    try:
        img = make_still(item["path"], os.path.join(STILLS, qid + ".jpg"))
    except Exception as e:
        return "🖼 ما قدرت طلّع صورة: %s" % e
    caption = pm._gta_caption(item)
    sch = _load(SCHED, [])
    sch.append({"qid": qid, "kind": "image", "image": img, "caption": caption, "channel": "gta", "added": time.time()})
    _save(SCHED, sch)
    write_state()
    slot = next_slot(slots=IMG_SLOTS)
    from team.report import card
    cap = card("صورة من الريل جاهزة (1080x1350) وانجدولت", img, "هيدي الصورة والكابشن بالضبط. ما بدك ياها؟ اكبس ❌",
               "بتنزل بموعد %s على @gta6zone3\n\nالكابشن:\n%s" % (slot.strftime("%H:%M %d.%m") if slot else "?", caption))
    try:
        _send_photo(img, cap, {"inline_keyboard": [[{"text": "❌ لا تنشر هالصورة", "callback_data": "img_cancel_" + qid}]]})
        return None                                          # the photo message is the answer
    except Exception as e:
        return cap + "\n(ما قدرت ابعت المعاينة: %s)" % e


def cancel_image(data):
    m = re.match(r"^img_cancel_([0-9a-f]+)$", str(data or ""))
    if not m:
        return None
    sch = _load(SCHED, [])
    rest = [x for x in sch if not (x.get("qid") == m.group(1) and x.get("kind") == "image")]
    _save(SCHED, rest)
    write_state()
    return "🖼 تمام، شلت الصورة من الجدول." if len(rest) < len(sch) else "🖼 مش مجدولة أصلاً (يمكن انتشرت)."


def _publish_slot(slot_key, kind="reel"):
    st = _load(STATE, {})
    done_slots = st.get("slots_done", {})
    if done_slots.get(slot_key):
        return
    today, slot_set = slot_key[:10], SLOTS if kind == "reel" else IMG_SLOTS
    posted_today = sum(1 for k, v in done_slots.items() if k.startswith(today) and v == "posted" and k[11:] in slot_set)
    sch_all = _load(SCHED, [])
    mine = [x for x in sch_all if x.get("kind", "reel") == kind]
    if posted_today >= (MAX_POSTS_PER_DAY if kind == "reel" else MAX_IMAGES_PER_DAY):
        done_slots[slot_key] = "limit"
    elif not mine:
        done_slots[slot_key] = "empty"
        if kind == "reel":
            import publish_common as pc
            waiting = [v for v in pc.queue_all().values() if v.get("status") == "waiting"]
            if waiting:
                _tg("⏰ موعد %s فاضي: في %d ريلز ناطرة. اكبس ⏰ بالموعد على واحد منهن للموعد الجاي." % (slot_key[11:], len(waiting)))
    else:
        item = mine[0]
        _save(SCHED, [x for x in sch_all if x is not item])
        import importlib, publish_manager
        pm = importlib.reload(publish_manager)
        from team.report import card
        if kind == "reel":
            hq.report("publisher", "active", "Slot %s: posting scheduled reel" % slot_key[11:])
            out = pm.publish(item["qid"], item.get("channel", "gta"))
            ok = bool(out.get("ok"))
            urls = [x.get("url") for r in (out.get("channels") or {}).values() for x in (r.get("results") or []) if x.get("url")]
            detail = pm.report(out)
        else:
            out = pm.upload_gta_photo(item["image"], item.get("caption"))
            ok = bool(out.get("ok"))
            urls = [out.get("url")] if out.get("url") else [item["image"]]
            detail = "🖼 صورة على @%s" % (out.get("account") or "gta6zone3") if ok else str(out.get("error"))
        done_slots[slot_key] = "posted" if ok else "failed"
        if ok:
            _tg(card("نشر موعد %s:\n%s" % (slot_key[11:], detail), urls, None, "جدول %s تاني للموعد الجاي" % ("ريل" if kind == "reel" else "صورة")))
        else:
            _tg("❌ موعد %s ما انتشر:\n%s" % (slot_key[11:], detail))
            sch_now = _load(SCHED, [])
            sch_now.insert(0, item)                        # keep it for the next slot
            _save(SCHED, sch_now)
    st["slots_done"] = {k: v for k, v in done_slots.items() if k[:10] >= (datetime.date.today() - datetime.timedelta(days=2)).isoformat()}
    _save(STATE, dict(_load(STATE, {}), slots_done=st["slots_done"]))


# ---------- state for the dashboard ----------

def write_state():
    q = _load(RQ, [])
    st = _load(STATE, {})
    today = datetime.date.today().isoformat()
    done = [d for d in _load(DONE, []) if datetime.date.fromtimestamp(d.get("ts", 0)).isoformat() == today]
    slot = next_slot()
    cur = _cur["job"]
    st.update({
        "updated": time.time(),
        "current": {"url": cur["url"], "title": cur.get("title") or "", "source": cur.get("source", ""),
                    "started": cur.get("started")} if cur else None,
        "queue": len(q), "queue_items": [(j.get("title") or j["url"])[:70] for j in q[:5]],
        "scheduled": len(_sched("reel")), "scheduled_images": len(_sched("image")), "next_slot": slot.timestamp() if slot else None,
        "next_img_slot_label": (next_slot(slots=IMG_SLOTS) or datetime.datetime.now()).strftime("%H:%M"),
        "next_slot_label": slot.strftime("%H:%M") if slot else "",
        "today_rendered": sum(1 for d in done if d.get("ok")), "today_failed": sum(1 for d in done if not d.get("ok")),
        "today_posted": sum(1 for k, v in st.get("slots_done", {}).items() if k.startswith(today) and v == "posted"),
    })
    try:
        _save(STATE, st)
    except Exception:
        pass


# ---------- the loop ----------

def loop():
    hq.report("clipper", "idle", "Autopilot on: waiting for links")
    last_min = None
    while True:
        try:
            now = datetime.datetime.now()
            hm = now.strftime("%H:%M")
            if hm != last_min:
                last_min = hm
                if hm in TREND_TIMES:
                    threading.Thread(target=trends, daemon=True).start()
                elif now.hour % 2 == 0 and now.minute == 5:            # every 2 h: refresh the Top 10 for the HQ drawer (no message)
                    threading.Thread(target=trends, kwargs={"send": False}, daemon=True).start()
                for kind, slots in (("reel", SLOTS), ("image", IMG_SLOTS)):
                    for s in slots:
                        if s <= hm < "%02d:%s" % (int(s[:2]) + 1, s[3:]):     # inside the slot hour
                            _publish_slot("%s %s" % (now.date().isoformat(), s), kind)
                write_state()
            if not busy():
                job = _next_job()
                if job:
                    run_job(job)
                    continue
        except Exception as e:
            print("autopilot:", e, flush=True)
        time.sleep(3)


_started = [False]
_guard = []


def start_in_background():
    """One autopilot per PC (port 8791 is the lock), started by jarvis_telegram with the bot."""
    try:
        __import__("env_check").require("GTA_Publisher")   # logs which .env field is empty
    except Exception as _e:
        print("env_check failed:", _e)
    if _started[0]:
        return True
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 8791))
        _guard.append(s)
    except OSError:
        return False                                      # another process already runs it
    _started[0] = True
    threading.Thread(target=loop, daemon=True, name="gta-autopilot").start()
    return True


if __name__ == "__main__":
    for st_ in (sys.stdout, sys.stderr):
        try:
            st_.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if a[:1] == ["trends"]:
        for it in trends(send="--quiet" not in a):
            print(it["src"], it["score"], it["title"][:70], it["url"])
    elif a[:1] == ["enqueue"] and len(a) > 1:
        print(enqueue(a[1], a[2] if len(a) > 2 else "auto", source="cli"))
    elif a[:1] == ["state"]:
        write_state()
        print(json.dumps(_load(STATE, {}), ensure_ascii=False, indent=1))
    else:
        print(__doc__)

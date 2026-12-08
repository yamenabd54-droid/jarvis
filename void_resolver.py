"""
void_resolver.py - Bob (The Void / Sentry Core): reads every error event from logs/hq_events.jsonl, finds the root cause,
applies a SAFE fix, writes a post-mortem to logs/void_memory.json and tells Yamen on Telegram.

Fixes it may apply on its own (FIXER PROTOCOL: small, reversible, max 3 tries, deletions -> Recycle Bin):
  session   Instagram SessionExpired / logout / login_required / challenge
            -> refresh ig_session.json from a browser where Yamen is logged in (cookies only, NEVER the password,
               so Instagram never asks for a challenge). If no browser has a login: the exact command for Yamen.
  download  yt-dlp / link failure -> broken half-downloads of failed clip jobs go to the Recycle Bin,
            then the next link from logs/render_queue.json (if Yamen queued any) is started.
  ratelimit 429 / "please wait" / feedback_required -> back-off hold (15, 30, 60 min ...) in logs/void_backoff.json.
            The Security bot shows the hold and publish_manager refuses to post until it ends.
  network   timeouts / connection errors -> short back-off (5 min) only.
  render    ffmpeg / MoneyPrinterTurbo -> jarvis_toolkit.mpt_ensure_api() (restart in its venv if needed) + temp clean-up.
  input     bad link / not a video / private video -> nothing to repair (Clipper already told Yamen), logged only.
  integrity Warden alert (protected file changed, code does not compile, new open port) -> logged + told to Yamen;
            Bob never "fixes" a protected file (that is Yamen's call).
GitHub scout: once a day Bob searches GitHub for trending open-source AI agent / LLM tools (public search API,
read-only), logs the top ones in void_memory.json and sends Yamen a short list. He never installs anything.
Never publishes, never sends anything to anyone but Yamen, never touches protected files.

  python void_resolver.py --watch          tail the event log forever (started by jarvis_telegram with the bot)
  python void_resolver.py diagnose "text"  classify one error message (no action)
"""
import datetime, glob, json, os, re, shutil, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

MEMORY = os.path.join(HERE, "logs", "void_memory.json")
BACKOFF = os.path.join(HERE, "logs", "void_backoff.json")
RENDER_QUEUE = os.path.join(HERE, "logs", "render_queue.json")
CLIPS = os.path.join(HERE, "logs", "clips")
PY = os.path.join(os.path.dirname(sys.executable), "python.exe")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SKIP_AGENTS = ("sentry", "security", "publisher")   # publisher reports its own failures with a retry button
SCOUT_STATE = os.path.join(HERE, "logs", "void_scout.json")
HEALTH_EVERY = 30 * 60                 # bots + session files every 30 min
LIVE_IG_EVERY = 6 * 3600               # ask Instagram itself only every 6 h (do not look like a bot)
SCOUT_EVERY = 24 * 3600            # never react to our own events
TG_QUIET_S = 600                                # same kind of error -> one Telegram report per 10 min

RULES = [  # (kind, regex, root cause) - first match wins
    ("guard", r"cooldown|back-off|holding traffic|استنى \d+ دقيقة", "our own safety hold (cooldown / back-off), not a fault"),
    ("integrity", r"integrity:|ملف محمي|كود مكسور|بورت جديد", "the Warden found a local integrity problem"),
    ("session", r"sessionexpired|logged out|logout_reason|login_required|loginrequired|challenge|checkpoint|ig_session",
     "Instagram ended the saved session (logout / challenge)"),
    ("ratelimit", r"\b429\b|rate.?limit|please ?wait|feedback_required|too many requests|spam",
     "the platform is throttling us (rate limit)"),
    ("input", r"مش رابط فيديو|not a link|unsupported url|private video|الفيديو خاص|unavailable|انحذف|region|مقفول|حقوق النشر|copyright",
     "the link itself is bad (private / removed / not a video)"),
    ("download", r"download|yt-dlp|yt_dlp|http error|unable to download|تحميل|signed-in account|cookies",
     "the video download failed"),
    ("network", r"timed? ?out|timeout|connection|urlopen|getaddrinfo|network|نت وقت",
     "network problem"),
    ("render", r"ffmpeg|libass|encoder|render|moneyprinter|mpt|conversion failed|الرندر",
     "the video render failed (ffmpeg / MoneyPrinterTurbo)"),
]


def classify(text):
    t = str(text or "").lower()
    for kind, rx, cause in RULES:
        if re.search(rx, t):
            return kind, cause
    return "unknown", "unknown error"


# ---------- memory + reporting ----------

def _load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def remember(entry):
    mem = _load(MEMORY, [])
    mem.append(entry)
    os.makedirs(os.path.dirname(MEMORY), exist_ok=True)
    tmp = "%s.%d.tmp" % (MEMORY, os.getpid())      # own temp file per process: two bots may save at once
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(mem[-300:], fh, ensure_ascii=False, indent=1)
    for _i in range(10):                              # Windows: the target may be open in another process
        try:
            os.replace(tmp, MEMORY)
            return
        except PermissionError:
            time.sleep(0.2)
    try:
        os.remove(tmp)                                # give up quietly; the next remember() saves it all again
    except OSError:
        pass


_last_tg = {}


def tell_yamen(kind, fixed, fix_text):
    if time.time() - _last_tg.get(kind, 0) < TG_QUIET_S:
        return False
    _last_tg[kind] = time.time()
    if fixed:
        msg = "🌑 The Void: تم رصد خطأ [%s] - جرى التصحيح التلقائي وتأمين النظام.\n🔧 %s" % (kind, fix_text)
    else:
        msg = "🌑 The Void: تم رصد خطأ [%s] - ما قدرت صلّحه لحالي.\n👉 %s" % (kind, fix_text)
    try:
        import gold_alert
        gold_alert.send_telegram(msg[:3500])
        return True
    except Exception:
        return False


# ---------- back-off hold (read by publish_manager before every post) ----------

def hold_left():
    b = _load(BACKOFF, {})
    return max(0, int(b.get("until", 0) - time.time())), b.get("reason", "")


def engage_backoff(reason, minutes=None):
    b = _load(BACKOFF, {})
    level = b.get("level", 0) + 1 if time.time() - b.get("at", 0) < 6 * 3600 else 1
    minutes = minutes or min(15 * 2 ** (level - 1), 240)          # 15, 30, 60, 120, 240
    b = {"until": time.time() + minutes * 60, "minutes": minutes, "level": level, "reason": reason[:200], "at": time.time()}
    os.makedirs(os.path.dirname(BACKOFF), exist_ok=True)
    json.dump(b, open(BACKOFF, "w", encoding="utf-8"), ensure_ascii=False)
    hq.report("security", "active", "🛑 Holding traffic %d min: %s" % (minutes, reason[:60]), action="hold", minutes=minutes)
    return minutes


# ---------- fixes ----------

def _recycle(path):
    """Deletions go to the Recycle Bin (FIXER PROTOCOL)."""
    try:
        ps = ("Add-Type -AssemblyName Microsoft.VisualBasic; "
              "[Microsoft.VisualBasic.FileIO.FileSystem]::Delete%s('%s','OnlyErrorDialogs','SendToRecycleBin')"
              % ("Directory" if os.path.isdir(path) else "File", path.replace("'", "''")))
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60, creationflags=NO_WINDOW)
        return not os.path.exists(path)
    except Exception:
        return False


def clean_broken_clips(min_age_s=120):
    """Clip work folders without a finished clip.mp4 (failed downloads / renders) -> Recycle Bin."""
    gone = []
    for d in glob.glob(os.path.join(CLIPS, "*")):
        if not os.path.isdir(d) or os.path.exists(os.path.join(d, "clip.mp4")):
            continue
        newest = max([os.path.getmtime(d)] + [os.path.getmtime(f) for f in glob.glob(os.path.join(d, "**", "*"), recursive=True)])
        if time.time() - newest < min_age_s:
            continue                                  # a file inside is still being written: job still running
        if _recycle(d):
            gone.append(os.path.basename(d))
    return gone


def next_from_render_queue():
    """logs/render_queue.json = [{"url": ..., "channel": "auto|gta|main"}, ...] -> start the first one."""
    q = _load(RENDER_QUEUE, [])
    if not q:
        return None
    job, rest = q[0], q[1:]
    json.dump(rest, open(RENDER_QUEUE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    jobs = os.path.join(HERE, "logs", "clip_jobs")
    os.makedirs(jobs, exist_ok=True)
    f = os.path.join(jobs, time.strftime("%Y%m%d_%H%M%S") + "_void.json")
    json.dump({"url": job.get("url"), "channel": job.get("channel", "auto")}, open(f, "w", encoding="utf-8"), ensure_ascii=False)
    subprocess.Popen([PY, os.path.join(HERE, "video_clipper.py"), "--job", f], cwd=HERE, creationflags=NO_WINDOW,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return job.get("url")


def fix_session():
    import publish_manager as pm
    r = pm.ig_login_from_browser()
    if r.get("ok"):
        return True, "ig_session.json اتجدد من %s (@%s) بدون كلمة السر." % (r.get("browser"), r.get("user"))
    return False, ("فوت على instagram.com بـ Opera GX أو Firefox، سكّر المتصفح كلياً، وشغّل:\n"
                   "python publish_manager.py ig-login --browser operagx")


def resolve(ev):
    """One error event -> diagnosis + fix + memory + Telegram. Returns the memory entry."""
    text = ev.get("status", "")
    kind, cause = classify(text)
    hq.report("sentry", "active", "Analyzing failure root cause... (%s)" % ev.get("agent"))
    time.sleep(1.5)                                   # let the HQ show the analysis
    hq.report("sentry", "active", "جارٍ تفكيك الخطأ وتحليله... [%s]" % kind)
    fixed, fix = False, ""
    try:
        if kind == "session":
            fixed, fix = fix_session()
        elif kind == "ratelimit":
            m = engage_backoff(text)
            fixed, fix = True, "وقفت النشر %d دقيقة (back-off) و Security ماسك الباب." % m
        elif kind == "network":
            m = engage_backoff(text, minutes=5)
            fixed, fix = True, "مشكلة نت: هدّيت الطلبات %d دقايق." % m
        elif kind == "download":
            gone = clean_broken_clips()
            nxt = next_from_render_queue()
            fixed = True
            fix = "نظّفت %d ملف تحميل مكسور (سلة المحذوفات)." % len(gone)
            fix += (" وبلّشت الرابط التالي من render_queue: %s" % nxt) if nxt else " ما في روابط ناطرة بـ render_queue."
        elif kind == "render":
            import jarvis_toolkit as tk
            h = tk.mpt_ensure_api()
            gone = clean_broken_clips()
            fixed = bool(h.get("ok"))
            fix = "MoneyPrinterTurbo %s، ونظّفت %d مجلد مكسور." % (h.get("status", "down"), len(gone)) if fixed else \
                  "MoneyPrinterTurbo ما رجع يقوم: %s" % str(h.get("error"))[:150]
        elif kind == "integrity":
            fixed, fix = False, ("%s\nإذا انت اللي غيّرته، كل شي تمام (شغّل python integrity_guard.py --rebaseline). "
                                 "إذا لا، قلّي فوراً وما تشغّل شي." % text[:300])
        elif kind == "guard":
            fixed, fix = True, "هاد قفل الأمان تبعنا (cooldown / back-off)، مش عطل."
        elif kind == "input":
            fixed, fix = True, "الرابط نفسه مش صالح، ما في شي ينصلّح. ابعت رابط تاني."
        else:
            fix = "ما عرفت السبب. الخطأ: %s" % text[:200]
    except Exception as e:
        fixed, fix = False, "التصليح نفسه فشل: %s: %s" % (type(e).__name__, e)
    entry = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "agent": ev.get("agent"), "error": text[:300],
             "kind": kind, "root_cause": cause, "fix": fix, "fixed": fixed}
    remember(entry)
    hq.report("sentry", "done" if fixed else "idle",
              ("Fixed [%s]: %s" % (kind, fix) if fixed else "Needs Yamen [%s]" % kind)[:150])
    if kind not in ("input", "guard"):
        tell_yamen(kind, fixed, fix)
    return entry


# ---------- GitHub scout (read-only) ----------

def github_scout(n=6, send=True):
    """Trending new open-source AI agent / LLM repos of the last 2 weeks (GitHub public search API, no token)."""
    import urllib.parse, urllib.request
    since = (datetime.date.today() - datetime.timedelta(days=14)).isoformat()
    hq.report("sentry", "active", "Scouting GitHub for new AI tools...")
    found, seen = [], set()
    for q in ("topic:ai-agents created:>%s" % since, "topic:llm created:>%s" % since, "topic:local-llm pushed:>%s" % since):
        url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode({"q": q, "sort": "stars", "order": "desc", "per_page": 8})
        req = urllib.request.Request(url, headers={"User-Agent": "JarvisLocal/1.0", "Accept": "application/vnd.github+json"})
        try:
            items = json.load(urllib.request.urlopen(req, timeout=20)).get("items") or []
        except Exception as e:
            print("scout:", e, flush=True)
            continue
        for it in items:
            if it["full_name"] in seen:
                continue
            seen.add(it["full_name"])
            found.append({"repo": it["full_name"], "stars": it.get("stargazers_count", 0), "url": it.get("html_url"),
                          "about": (it.get("description") or "")[:140], "lang": it.get("language") or ""})
    found = sorted(found, key=lambda x: -x["stars"])[:n]
    json.dump({"at": time.time(), "found": found}, open(SCOUT_STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    remember({"at": datetime.datetime.now().isoformat(timespec="seconds"), "agent": "sentry", "kind": "scout",
              "error": "", "root_cause": "daily GitHub scout", "fix": "; ".join("%s (%d★)" % (f["repo"], f["stars"]) for f in found),
              "fixed": True})
    hq.report("sentry", "done", "GitHub scout: %d new AI tools noted" % len(found))
    if send and found:
        try:
            import gold_alert
            gold_alert.send_telegram("🌑 Bob (GitHub scout): أدوات AI جديدة عم تطلع هالأسبوعين\n" + "\n".join(
                "• %s ⭐%s %s\n  %s\n  %s" % (f["repo"], f["stars"], ("[" + f["lang"] + "]") if f["lang"] else "", f["about"], f["url"])
                for f in found) + "\n\n(بس قائمة للقراءة. ما نزّلت ولا ثبّتت شي.)")
        except Exception:
            pass
    return found


def _scout_due():
    try:
        return time.time() - json.load(open(SCOUT_STATE, encoding="utf-8")).get("at", 0) > SCOUT_EVERY
    except Exception:
        return True


# ---------- multi-platform watch: both bots, both Instagram sessions, TikTok tokens ----------

_health_prev = {}


def watch_accounts(live_ig=False):
    import multi_config as mc
    hq.report("sentry", "active", "Checking bots, Instagram sessions, TikTok tokens...")
    h = mc.health(live_ig)
    problems = []
    for k, v in h["bots"].items():
        if not v.get("ok") and not (k == "bot2" and v.get("why") == "no token in .env"):
            problems.append(("bot:" + k, "Telegram %s ما عم يرد (%s)" % (k, v.get("why", "?")), ""))
    for acc, a in h["accounts"].items():
        ig = a["instagram"]
        if not ig.get("ok") and not (acc == "niche" and ig.get("why") == "no session file"):
            problems.append(("ig:" + acc, "%s: جلسة انستغرام %s" % (a["label"], ig.get("why", "dead")), ig.get("fix", "")))
        tt = a.get("tiktok")
        if tt and not tt.get("ok") and tt.get("why") not in ("not connected", "TIKTOK_CLIENT_KEY missing"):
            problems.append(("tt:" + acc, "%s: TikTok %s" % (a["label"], tt.get("why", "token expired")), tt.get("fix", "")))
    new = [p for p in problems if p[0] not in _health_prev]
    _health_prev.clear(); _health_prev.update({p[0]: True for p in problems})
    for key, text, fix in new:                        # only report what just broke (no spam every 30 min)
        remember({"at": datetime.datetime.now().isoformat(timespec="seconds"), "agent": "sentry", "kind": "health",
                  "error": text, "root_cause": "account / bot health check", "fix": fix or "-", "fixed": False})
        msg = "🌑 Bob: %s%s" % (text, ("\n👉 " + fix) if fix else "")
        try:
            import gold_alert
            gold_alert.send_telegram(msg)
            if key.endswith("niche") and mc.bot2_ready():
                mc.tg2_send(msg)
        except Exception:
            pass
    hq.report("sentry", "done" if not problems else "idle",
              "Accounts OK: 2 bots, %d sessions" % len(h["accounts"]) if not problems else "%d account problem(s) reported" % len(problems))
    return h


# ---------- watcher ----------

_started = [False]


def watch(poll=1.0):
    """Tail logs/hq_events.jsonl from its current end; every new error event (not ours) -> resolve()."""
    pos = os.path.getsize(hq.EVENTS) if os.path.exists(hq.EVENTS) else 0
    hq.report("sentry", "idle", "Watching the logs from the dark")
    last_scout_try, last_health, last_live = 0, time.time() - HEALTH_EVERY + 90, 0
    while True:
        try:
            if time.time() - last_health > HEALTH_EVERY:
                last_health = time.time()
                live = time.time() - last_live > LIVE_IG_EVERY
                if live:
                    last_live = time.time()
                threading.Thread(target=watch_accounts, kwargs={"live_ig": live}, daemon=True).start()
            if _scout_due() and time.time() - last_scout_try > 3600:
                last_scout_try = time.time()
                threading.Thread(target=github_scout, daemon=True).start()
            size = os.path.getsize(hq.EVENTS) if os.path.exists(hq.EVENTS) else 0
            if size < pos:
                pos = 0                               # log rotated
            if size > pos:
                with open(hq.EVENTS, encoding="utf-8") as f:
                    f.seek(pos)
                    chunk = f.read()
                    pos = f.tell()
                for line in chunk.splitlines():
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if ev.get("state") == "error" and ev.get("agent") not in SKIP_AGENTS and not ev.get("demo"):
                        try:
                            resolve(ev)
                        except Exception as e:
                            print("void:", e, flush=True)
        except Exception as e:
            print("void watch:", e, flush=True)
        time.sleep(poll)


def start_in_background():
    """Called once by jarvis_telegram when the bot starts."""
    if _started[0]:
        return
    _started[0] = True
    threading.Thread(target=watch, daemon=True, name="the-void").start()


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if a[:1] == ["--watch"]:
        watch()
    elif a[:1] == ["diagnose"]:
        print(json.dumps(dict(zip(("kind", "root_cause"), classify(" ".join(a[1:])))), ensure_ascii=False))
    else:
        print(__doc__)

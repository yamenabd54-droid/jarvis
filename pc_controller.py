"""
pc_controller.py - real Windows actions for Jarvis (tool pc_control in server.ps1).

Every function returns a dict {"ok": bool, "msg": "<short Arabic line for Yamen>", ...}. Nothing raises.
Missing light dependencies (psutil, Pillow, pycaw) are pip-installed on first use.

  python pc_controller.py health
  python pc_controller.py screenshot
  python pc_controller.py volume mute | unmute | set 40
  python pc_controller.py close_window
  python pc_controller.py close_browser [all|chrome|edge|brave|firefox|opera]
  python pc_controller.py power lock | sleep | restart | cancel
  python pc_controller.py call <action> <args.json> <out.json>        (bridge used by server.ps1)
"""
import ctypes, datetime, glob, importlib, json, os, subprocess, sys, time
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
NO_WINDOW = 0x08000000
DETACHED = 0x00000008
SHOTS = os.path.join(os.path.expanduser("~"), "Pictures", "Jarvis")
MPT_TASKS = os.path.join(r"C:\Users\yamen\Downloads\MoneyPrinterTurbo-main\MoneyPrinterTurbo-main", "storage", "tasks")
BROWSERS = {"chrome": "chrome.exe", "edge": "msedge.exe", "brave": "brave.exe", "firefox": "firefox.exe", "opera": "opera.exe"}
# windows close_active_window must never touch (Jarvis' own page, the taskbar, the desktop)
SKIP_TITLES = ("jarvis", "j.a.r.v.i.s", "program manager")
SKIP_CLASSES = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "Windows.UI.Core.CoreWindow")
user32 = ctypes.WinDLL("user32", use_last_error=True)


def ok(msg, **kw):
    kw.update(ok=True, msg=msg)
    return kw


def fail(msg, err=None, **kw):
    kw.update(ok=False, msg=msg)
    if err is not None:
        kw["error"] = str(err)[:300]
    return kw


def need(module, pip_name=None):
    """Import a module; if missing, pip-install it once into this Python and import again."""
    try:
        return importlib.import_module(module)
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", pip_name or module],
                       capture_output=True, timeout=600, creationflags=NO_WINDOW)
        importlib.invalidate_caches()
        return importlib.import_module(module)


# ---------- browsers / windows ----------

def close_browser(target="all"):
    """Close browsers gracefully (like clicking X, so tabs can be restored), then force the leftovers.
    Runs detached after 2 s so Jarvis' answer still reaches the page before the browser goes away."""
    t = str(target or "all").lower().strip()
    names = list(BROWSERS.values()) if t in ("all", "", "*", "browser", "browsers") else \
        [BROWSERS.get(t, t if t.endswith(".exe") else t + ".exe")]
    if not all(n in BROWSERS.values() for n in names):
        return fail("هاد مش متصفح بعرفه 🤔 بقدر سكّر: chrome, edge, brave, firefox, opera.")
    psutil = need("psutil")
    running = sorted({p.info["name"].lower() for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in names})
    if not running:
        return ok("ما في ولا متصفح مفتوح أصلاً، الساحة نظيفة 😎", closed=[])
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "_kill_later", ",".join(running)],
                     creationflags=NO_WINDOW | DETACHED, close_fds=True)
    return ok("تمام، عم سكّر %s خلال ثانيتين 🧹 (التبويبات بترجع إذا فتحته من جديد)." % "، ".join(running), closed=running)


def _kill_later(names):
    time.sleep(2)
    for n in names:
        subprocess.run(["taskkill", "/IM", n, "/T"], capture_output=True, creationflags=NO_WINDOW)   # graceful
    time.sleep(4)
    psutil = need("psutil")
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() in names:
            try:
                p.kill()
            except Exception:
                pass


def _title(h):
    n = user32.GetWindowTextLengthW(h)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(h, buf, n + 1)
    return buf.value


def _cls(h):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, buf, 256)
    return buf.value


def _target_window():
    """Frontmost real window, skipping Jarvis' own page, the taskbar and the desktop."""
    user32.GetTopWindow.restype = wintypes.HWND
    user32.GetWindow.restype = wintypes.HWND
    h = user32.GetForegroundWindow()
    order = [h] if h else []
    w = user32.GetTopWindow(None)
    while w:
        order.append(w)
        w = user32.GetWindow(w, 2)          # GW_HWNDNEXT = z-order below
    for w in order:
        if not w or not user32.IsWindowVisible(w) or user32.IsIconic(w):
            continue
        title, cls = _title(w), _cls(w)
        if not title.strip() or cls in SKIP_CLASSES or any(s in title.lower() for s in SKIP_TITLES):
            continue
        if user32.GetWindow(w, 4):           # GW_OWNER: tool popups belong to another window
            continue
        return w, title
    return None, ""


def close_active_window():
    h, title = _target_window()
    if not h:
        return fail("ما لقيت شباك أسكّره (غير جارفيس نفسه، وأنا ما بسكّر حالي 😄).")
    user32.PostMessageW(h, 0x0010, 0, 0)      # WM_CLOSE: same as clicking X, the app may still ask to save
    return ok("سكّرت الشباك: «%s» ✅ (إذا فيه شغل مش محفوظ، البرنامج رح يسألك)." % title[:60], window=title)


# ---------- screen ----------

def take_screenshot():
    try:
        ImageGrab = need("PIL.ImageGrab", "Pillow")
        os.makedirs(SHOTS, exist_ok=True)
        path = os.path.join(SHOTS, "screen_%s.png" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
        ImageGrab.grab(all_screens=False).save(path)          # primary screen
        return ok("📸 صوّرت الشاشة. الصورة جاهزة.", path=path)
    except Exception as e:
        return fail("الكاميرا الافتراضية تبعي غمّضت عيونها 🙈 ما قدرت صوّر الشاشة.", e)


# ---------- sound ----------

def _endpoint():
    need("comtypes")
    pycaw = need("pycaw.pycaw", "pycaw")
    spk = pycaw.AudioUtilities.GetSpeakers()
    if hasattr(spk, "EndpointVolume"):                       # pycaw >= 2024
        return spk.EndpointVolume
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    iface = spk.Activate(pycaw.IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(iface, POINTER(pycaw.IAudioEndpointVolume))


def manage_volume(action="set", level=None):
    a = str(action or "set").lower()
    try:
        vol = _endpoint()
        if a == "mute":
            vol.SetMute(1, None)
            return ok("🔇 كتمت الصوت. هدوء تام، متل مكتبة الساعة 3 الفجر.")
        if a == "unmute":
            vol.SetMute(0, None)
            return ok("🔊 رجّعت الصوت.", level=round(vol.GetMasterVolumeLevelScalar() * 100))
        if a in ("set", "up", "down"):
            cur = round(vol.GetMasterVolumeLevelScalar() * 100)
            if a == "set":
                if level is None:
                    return ok("🔊 الصوت هلأ على %d%%." % cur, level=cur)
                new = int(float(level))
            else:
                new = cur + (10 if a == "up" else -10)
            new = max(0, min(100, new))
            vol.SetMute(0, None)
            vol.SetMasterVolumeLevelScalar(new / 100.0, None)
            return ok("🔊 حطّيت الصوت على %d%%." % new, level=new)
        return fail("الأوامر يلي بفهمها للصوت: mute, unmute, set, up, down.")
    except Exception as e:
        if a == "mute" or a == "unmute":                       # fallback: media key toggles mute
            user32.keybd_event(0xAD, 0, 0, 0)
            user32.keybd_event(0xAD, 0, 2, 0)
            return ok("🔇 بدّلت كتم الصوت بزر الوسائط (pycaw ما زبط).", fallback=True, error=str(e)[:200])
        return fail("سمّاعات الكمبيوتر عم تتدلّع 🎧 ما قدرت غيّر الصوت.", e)


# ---------- power ----------

def system_power(action="lock"):
    a = str(action or "lock").lower()
    try:
        if a == "lock":
            ctypes.windll.user32.LockWorkStation()
            return ok("🔒 قفلت الشاشة. ما حدا بيفوت بدون باسوردك.")
        if a == "sleep":
            subprocess.Popen(["cmd", "/c", "timeout /t 3 /nobreak >nul & rundll32.exe powrprof.dll,SetSuspendState 0,1,0"],
                             creationflags=NO_WINDOW | DETACHED)
            return ok("😴 اللابتوب رح ينام خلال 3 ثواني. تصبح على خير يا لابتوب.")
        if a == "restart":
            subprocess.run(["shutdown", "/r", "/t", "60", "/c", "Jarvis: restart in 60 s (shutdown /a to cancel)"],
                           capture_output=True, creationflags=NO_WINDOW, check=True)
            return ok("🔄 إعادة تشغيل بعد 60 ثانية. احفظ شغلك! لتلغيها قلّي «الغي إعادة التشغيل».")
        if a == "cancel":
            r = subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=NO_WINDOW)
            return ok("✋ لغيت إعادة التشغيل.") if r.returncode == 0 else ok("ما كان في إعادة تشغيل مجدولة، كل شي هادي 👌")
        return fail("أوامر الطاقة يلي بعرفها: lock, sleep, restart, cancel.")
    except Exception as e:
        return fail("زر الطاقة عاند معي ⚡ ما زبط %s." % a, e)


# ---------- health ----------

def _mpt_jobs():
    """Renders still running: task folders touched in the last 40 min without a final video and not failed."""
    jobs = []
    for d in glob.glob(os.path.join(MPT_TASKS, "*")):
        try:
            if time.time() - os.path.getmtime(d) > 2400 or glob.glob(os.path.join(d, "final-*.mp4")):
                continue
            st = os.path.join(d, "jarvis_state.json")
            if os.path.exists(st) and json.load(open(st, encoding="utf-8")).get("state") == -1:
                continue
            jobs.append(os.path.basename(d))
        except Exception:
            pass
    return jobs


def system_health():
    try:
        psutil = need("psutil")
        cpu = psutil.cpu_percent(interval=0.5)
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage("C:\\")
        jobs = _mpt_jobs()
        ff = sum(1 for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "ffmpeg.exe")
        mood = "🟢 كل شي تمام" if cpu < 80 and ram.percent < 85 else "🟠 اللابتوب عم يعرق شوي"
        msg = "%s\nCPU: %.0f%% | RAM: %.0f%% (%.1f/%.1f GB) | C: فاضي %.0f GB\nرندرات MPT شغالة: %d" % (
            mood, cpu, ram.percent, ram.used / 2**30, ram.total / 2**30, disk.free / 2**30, len(jobs))
        return ok(msg, cpu=cpu, ram_percent=ram.percent, disk_free_gb=round(disk.free / 2**30, 1),
                  mpt_jobs=jobs, ffmpeg_running=ff)
    except Exception as e:
        return fail("ميزان الحرارة تبعي انكسر 🌡️ ما قدرت إقرا حالة اللابتوب.", e)


ACTIONS = {
    "close_browser": lambda a: close_browser(a.get("target", "all")),
    "close_window": lambda a: close_active_window(),
    "screenshot": lambda a: take_screenshot(),
    "volume": lambda a: manage_volume(a.get("mode") or a.get("volume_action") or "set", a.get("level")),
    "power": lambda a: system_power(a.get("mode") or a.get("power_action") or "lock"),
    "health": lambda a: system_health(),
}


def run(action, args=None):
    f = ACTIONS.get(str(action or "").lower())
    if not f:
        return fail("ما بعرف هالأمر: %s. الموجود: %s" % (action, ", ".join(ACTIONS)))
    try:
        return f(args or {})
    except Exception as e:
        return fail("صار شي غريب وأنا عم نفّذ %s 🤖💥" % action, e)


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        sys.exit(0)
    if a[0] == "_kill_later":
        _kill_later(a[1].split(","))
        sys.exit(0)
    if a[0] == "call":                                   # server bridge: UTF-8 JSON in/out
        args = json.load(open(a[2], encoding="utf-8-sig")) if len(a) > 2 and os.path.exists(a[2]) else {}
        r = run(a[1], args)
        json.dump(r, open(a[3], "w", encoding="utf-8"), ensure_ascii=False)
        sys.exit(0)
    act, rest = a[0], a[1:]
    cli = {"volume": {"mode": rest[0] if rest else "set", "level": rest[1] if len(rest) > 1 else None},
           "power": {"mode": rest[0] if rest else "lock"},
           "close_browser": {"target": rest[0] if rest else "all"}}.get(act, {})
    r = run(act, cli)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0 if r.get("ok") else 1)

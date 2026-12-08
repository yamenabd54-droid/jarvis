"""
idle_activities.py - Idle Activities System for the Pixel HQ (runs inside the Telegram bot, very light).

Only when the PC has NO real work (no MPT render, no niche/GTA render): every few minutes each office shows a real,
cheap background activity. Real work always wins: the moment a render starts, this loop says nothing and does nothing.

  architect   "Drafting Backlog Scripts..."        vault status; the actual drafting is media_engine (also idle-only)
  higgsfield  "Cleaning Temp Render Cache..."      our own leftover ffmpeg/motion temp folders (> 2 h old) -> Recycle Bin
  sentry      "Health Check: Services & Sessions OK"  bot / HQ / MPT / Ollama answer + login files present
  publisher   "Awaiting Algorithm Peak Window..."  next Western peak window (12:00-14:00 / 19:00-22:00 local)

  python idle_activities.py      one round now (prints what it would show)
"""
import datetime, glob, os, subprocess, sys, tempfile, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

EVERY = 300                                   # seconds between idle rounds
PEAKS = [(12, 14), (19, 22)]                  # local hours: EU lunch + evening (US East morning / afternoon)
NO_WINDOW = 0x08000000


def busy():
    """True while real work runs (then the idle system stays silent)."""
    try:
        import jarvis_toolkit as tk
        if tk.mpt_rendering():
            return True
    except Exception:
        pass
    for mod in ("niche_ai_history", "gta_autopilot"):
        try:
            if sys.modules.get(mod) and sys.modules[mod].busy():
                return True
        except Exception:
            pass
    return False


def _up(url, timeout=4):
    try:
        urllib.request.urlopen(url, timeout=timeout)
        return True
    except urllib.error.HTTPError as e:
        return e.code < 500
    except Exception:
        return False


def health():
    bad = []
    if not _up("http://127.0.0.1:8780/"):
        bad.append("HQ")
    if not _up("http://127.0.0.1:8090/docs", 8):
        bad.append("MPT")
    if not _up("http://127.0.0.1:11434/api/tags"):
        bad.append("Ollama")
    for f, name in (("ig_session.json", "IG GTA session"), ("session_insta.json", "IG account-2 session")):
        if not os.path.exists(os.path.join(HERE, f)):
            bad.append(name + " missing")
    return "Health Check: Services & Sessions OK" if not bad else "Health Check: " + ", ".join(bad)


def clean_cache():
    """Our own temp work folders (motion_*, bgm_part*.wav) older than 2 h -> Recycle Bin. -> (count, MB)."""
    tmp = tempfile.gettempdir()
    old = [p for p in glob.glob(os.path.join(tmp, "motion_*")) + glob.glob(os.path.join(tmp, "bgm_part*.wav"))
           if time.time() - os.path.getmtime(p) > 7200]
    if not old:
        return 0, 0.0
    size = 0
    for p in old:
        for root, _, files in (os.walk(p) if os.path.isdir(p) else [(os.path.dirname(p), [], [os.path.basename(p)])]):
            size += sum(os.path.getsize(os.path.join(root, f)) for f in files if os.path.exists(os.path.join(root, f)))
    lst = ",".join("'%s'" % p.replace("'", "''") for p in old[:50])
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName Microsoft.VisualBasic; @(%s) | ForEach-Object { "
                    "if (Test-Path -LiteralPath $_ -PathType Container) { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($_,'OnlyErrorDialogs','SendToRecycleBin') } "
                    "else { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($_,'OnlyErrorDialogs','SendToRecycleBin') } }" % lst],
                   capture_output=True, timeout=120, creationflags=NO_WINDOW)
    return len(old), size / 1e6


def next_peak(now=None):
    now = now or datetime.datetime.now()
    for d in range(2):
        day = now.date() + datetime.timedelta(days=d)
        for a, b in PEAKS:
            start, end = datetime.datetime.combine(day, datetime.time(a)), datetime.datetime.combine(day, datetime.time(b))
            if now < end:
                return ("now (until %02d:00)" % b) if now >= start else start.strftime("%H:%M")
    return "tomorrow"


def vault_line():
    try:
        import media_engine
        s = media_engine.state()
        return "Drafting Backlog Scripts... vault %d ready" % s["counts"].get("ready", 0)
    except Exception:
        return "Drafting Backlog Scripts..."


def round_once(report=True):
    if busy():
        return {"busy": True}
    n, mb = clean_cache()
    lines = {
        "architect": vault_line(),
        "higgsfield": "Cleaning Temp Render Cache..." + (" freed %.0f MB" % mb if n else " clean"),
        "sentry": health(),
        "publisher": "Awaiting Algorithm Peak Window... next %s" % next_peak(),
    }
    if report:
        for agent, text in lines.items():
            if busy():                              # a real job started meanwhile: stop at once
                break
            hq.report(agent, "idle", text)
    return lines


_started = [False]


def _loop():
    time.sleep(180)
    while True:
        try:
            round_once()
        except Exception as e:
            print("idle_activities:", e, flush=True)
        time.sleep(EVERY)


def start_in_background():
    if _started[0]:
        return
    _started[0] = True
    threading.Thread(target=_loop, daemon=True, name="idle-activities").start()


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    print(round_once(report=False))

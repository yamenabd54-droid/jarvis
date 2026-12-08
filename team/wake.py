"""
team/wake.py - "⚡ انزل اشتغل": the boss whip for the Pixel HQ.

wake_up(source) does two things:
  1. one telemetry event {"agent": "security", "action": "whip_alert", "message": ...} -> every open HQ page
     plays the 8-bit whip, robots jump, lamps flicker on and they type like crazy for ~12 s.
  2. a SAFE status sweep: every agent re-checks its own queue and reports a fresh state. It only reads queues
     and runs the MoneyPrinterTurbo health fixer. It never publishes, never re-sends buttons, never starts a job.

  python -m team.wake          (from the Jarvis folder)
"""
import datetime, glob, json, os, sys, threading, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import hq_telemetry as hq

MESSAGE = "المعلم عم يراقب! الكل يرجع للشغل"
_last = [0.0]
_lock = threading.Lock()


def _age(ts):
    m = int((time.time() - ts) // 60)
    return "%d min" % m if m < 120 else "%d h" % (m // 60)


def sweep():
    """-> list of (agent, state, status) after each agent looked at its own queue."""
    out = []

    def rep(agent, state, status):
        hq.report(agent, state, status, sweep=True)
        out.append((agent, state, status))

    # Publisher: reels waiting for Yamen's tap
    try:
        import publish_common as pc
        waiting = [v for v in pc.queue_all().values() if v.get("status") == "waiting" and os.path.exists(str(v.get("path")))]
        rep("publisher", "waiting" if waiting else "idle",
            "%d reels waiting for your tap" % len(waiting) if waiting else "Inbox empty, ready to post")
    except Exception as e:
        rep("publisher", "error", "queue unreadable: %s" % e)
    # Clipper: jobs started in the last 2 h without a result yet
    jobs = os.path.join(HERE, "logs", "clip_jobs")
    running = [f for f in glob.glob(os.path.join(jobs, "*.json")) if not f.endswith(".result.json")
               and not os.path.exists(f[:-5] + ".result.json") and time.time() - os.path.getmtime(f) < 7200]
    rep("clipper", "active" if running else "idle", "%d clip jobs in progress" % len(running) if running else "Ready for a link")
    # Studio: MoneyPrinterTurbo health (fixer protocol: restarts it in its venv if it is down)
    try:
        import jarvis_toolkit as tk
        h = tk.mpt_ensure_api()
        pend = [f for f in glob.glob(os.path.join(HERE, "jobs", "*.req")) if not os.path.exists(f[:-4] + ".seen")]
        if h.get("ok"):
            rep("higgsfield", "active" if pend else "idle",
                "%d video requests queued" % len(pend) if pend else "MoneyPrinterTurbo %s, ready" % h.get("status", "ok"))
        else:
            rep("higgsfield", "error", "MoneyPrinterTurbo down: %s" % str(h.get("error"))[:100])
    except Exception as e:
        rep("higgsfield", "error", "health check failed: %s" % e)
    # Jobs: how old is the last search
    last = os.path.join(HERE, "logs", "jobs", "last.json")
    rep("jobs", "idle", "Last search %s ago" % _age(os.path.getmtime(last)) if os.path.exists(last) else "No search yet")
    # Docs: newest PDF
    pdfs = sorted(glob.glob(os.path.join(os.path.expanduser("~"), "Documents", "Jarvis", "Bewerbungen", "*.pdf")), key=os.path.getmtime)
    rep("docs", "idle", "Last PDF %s ago" % _age(os.path.getmtime(pdfs[-1])) if pdfs else "No PDF yet")
    rep("jarvis", "done", "Everyone is back at the desk")
    return out


def wake_up(source="hq", min_gap=10):
    """Whip event now + sweep. Rate-limited (one per min_gap seconds). -> {"ok", "sweep": [...]} or {"ok": False, "error"}"""
    with _lock:
        if time.time() - _last[0] < min_gap:
            return {"ok": False, "error": "calm down boss, they are already working (%d s)" % min_gap}
        _last[0] = time.time()
    hq.report("security", "active", MESSAGE, action="whip_alert", message=MESSAGE, source=source)
    return {"ok": True, "sweep": sweep()}


def summary(res):
    if not res.get("ok"):
        return res.get("error", "?")
    icon = {"idle": "💤➡️💻", "active": "⌨️", "waiting": "⏳", "done": "✅", "error": "❌"}
    return "\n".join("%s %s: %s" % (icon.get(s, "•"), a, t) for a, s, t in res["sweep"])


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(summary(wake_up("cli")))

"""
hq_telemetry.py - tells the Pixel HQ (web_hq/) what every Jarvis agent is doing.

Each report is one JSON line appended to logs/hq_events.jsonl (append-only: safe from many processes at once).
web_hq/server.py tails that file and pushes the live state to the browser (SSE).
Telemetry never raises: a broken log must never break a clip, a post or a job search.

Agents: jarvis (CEO desk), clipper, publisher, jobs, docs, higgsfield, sentry
States: idle | active | waiting | done | error

  import hq_telemetry as hq
  hq.report("clipper", "active", "Rendering 9:16 cut...")
  hq.report("clipper", "done", "Clip ready", artifact="clip.mp4")
  search = hq.traced("jobs", "Scraping jobs...")(search)          # wrap a function: active -> done / error

  python hq_telemetry.py demo        fake a busy day (to look at the HQ without real work)
  python hq_telemetry.py tail        print the last events
"""
import functools, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
EVENTS = os.path.join(HERE, "logs", "hq_events.jsonl")
MAX_BYTES = 2 * 1024 * 1024
AGENTS = ("jarvis", "clipper", "publisher", "jobs", "docs", "higgsfield", "sentry", "security", "warden",
          "architect", "motion", "arabic", "gpu")   # architect + motion = MOTION & SCRIPT STUDIO (motion_studio.py)   # security = boss whip events, warden = integrity guard
STATES = ("idle", "active", "waiting", "done", "error")


def report(agent, state, status="", artifact=None, **extra):
    try:
        if agent not in AGENTS or state not in STATES:
            return
        os.makedirs(os.path.dirname(EVENTS), exist_ok=True)
        try:
            if os.path.getsize(EVENTS) > MAX_BYTES:
                os.replace(EVENTS, EVENTS + ".1")
        except OSError:
            pass
        ev = {"ts": round(time.time(), 3), "agent": agent, "state": state, "status": str(status or "")[:160],
              "pid": os.getpid()}
        if artifact:
            ev["artifact"] = os.path.basename(str(artifact))[:80]
        for k, v in extra.items():
            if isinstance(v, (str, int, float, bool)) or v is None:
                ev[k] = v if not isinstance(v, str) else v[:200]
        with open(EVENTS, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _text(x, args, kwargs, res=None):
    try:
        return x(*args, **kwargs) if res is None and callable(x) else (x(res) if callable(x) else x)
    except Exception:
        return ""


def traced(agent, status, done=None, artifact=None):
    """Decorator: active(status) before the call, done(done) after, error if it raises or returns {"ok": False}.
    status: text or fn(*args, **kwargs); done / artifact: text or fn(result)."""
    def deco(fn):
        if getattr(fn, "_hq_traced", False):
            return fn

        @functools.wraps(fn)
        def wrap(*args, **kwargs):
            report(agent, "active", _text(status, args, kwargs))
            try:
                res = fn(*args, **kwargs)
            except Exception as e:
                report(agent, "error", "%s: %s" % (type(e).__name__, e))
                raise
            if isinstance(res, dict) and res.get("ok") is False:
                report(agent, "error", res.get("error") or res.get("msg") or "failed")
            else:
                report(agent, "done", _text(done, (), {}, res) if done else "Done",
                       artifact=_text(artifact, (), {}, res) if artifact else None)
            return res
        wrap._hq_traced = True
        return wrap
    return deco


def tail(n=20):
    try:
        with open(EVENTS, encoding="utf-8") as f:
            return [json.loads(l) for l in f.readlines()[-n:] if l.strip()]
    except Exception:
        return []


def demo():
    steps = [
        ("jarvis", "active", "Telegram: new YouTube link"), ("jarvis", "done", "Routed to Clipper"),
        ("clipper", "active", "Downloading video..."), ("jobs", "active", "Scraping jobs: Koch Stuttgart"),
        ("clipper", "active", "Finding the highlight..."), ("jobs", "done", "12 jobs found"),
        ("clipper", "active", "Rendering 9:16 cut..."), ("docs", "active", "Writing Anschreiben..."),
        ("clipper", "done", "Clip ready: GTA 6 trailer"), ("docs", "done", "Anschreiben ready"),
        ("publisher", "waiting", "Waiting for Yamen's tap"), ("publisher", "active", "Uploading Reel to @gta6zone3..."),
        ("publisher", "error", "SessionExpired: You've been logged out"), ("publisher", "idle", ""),
    ]
    for a, s, t in steps:
        report(a, s, t, artifact="clip.mp4" if s == "done" and a == "clipper" else None, demo=True)
        print(a, s, t, flush=True)
        time.sleep(4)


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    cmd = (sys.argv[1:] or ["tail"])[0]
    if cmd == "demo":
        demo()
    else:
        for e in tail(int(sys.argv[2]) if len(sys.argv) > 2 else 20):
            print(json.dumps(e, ensure_ascii=False))

"""
web_hq/live.py - REAL live state for the new HQ (GET /api/live). Read-only: it never starts, stops or changes anything.

Sources (all local, all read-only):
  services        TCP probe of every Jarvis port on 127.0.0.1 (+ comms /health)          -> the "N / M شغّالين" counter
  keepa radar     JarvisStudio data/logs/comms.out.log ("deals: X fetched, Y match, Z new"), data/deal_config.json,
                  data/deals_seen.json (posted deals)                                     -> last scan, next scan, last deals
  keepa tokens    Keepa /token (free, 0 tokens) with the key from JarvisStudio backend/.env - server side only, cached 2 min
  render          GPU lock C:\\RenderNode\\engine_output\\commerce\\.gpu.lock (+ pid alive), studio.db jobs, vault videos
  publishing      JarvisStudio data/publish_queue.json (pending / approved), "approvals: card sent" log lines
The Keepa key never leaves this process.
"""
import json, os, re, socket, sqlite3, time, urllib.request
from datetime import datetime, timezone

JS = r"C:\Users\yamen\JarvisStudio"
DATA = os.path.join(JS, "data")
LOG = os.path.join(DATA, "logs", "comms.out.log")
LOCK = r"C:\RenderNode\engine_output\commerce\.gpu.lock"
VAULT = r"C:\RenderNode\Higgsfield_Vault\videos"

SERVICES = [  # id, port, Arabic label, host
    ("api", 8800, "Studio API", "127.0.0.1"), ("jarvis", 8810, "جارفيس (الشات)", "127.0.0.1"),
    ("neo", 8811, "neo · الأمان", "127.0.0.1"), ("lucy", 8812, "lucy · المتجر", "127.0.0.1"),
    ("vega", 8813, "vega · مراقبة", "127.0.0.1"), ("forge", 8814, "forge · الرندر", "127.0.0.1"),
    ("comms", 8815, "comms · رادار وتليغرام", "127.0.0.1"), ("supervisor", 8819, "المراقب", "127.0.0.1"),
    ("app", 8770, "تطبيق جارفيس", "127.0.0.1"), ("hq", 8780, "المقر", "127.0.0.1"),
    ("gev", 4173, "عين الإله", "::1"), ("ollama", 11434, "Ollama", "127.0.0.1"),
]
SCAN_RX = re.compile(r"^(\S+Z) \[\w+\] deals: (\d+) fetched, (\d+) match, (\d+) new(.*)$")
MEGA_RX = re.compile(r"^(\S+Z) \[\w+\] mega deal alert: (\d+)% (.+)$")
REEL_RX = re.compile(r"^(\S+Z) \[\w+\] promo reel (\S+) \((\w+)\) delivered: EN \"(.*?)\"")
CARD_RX = re.compile(r"^(\S+Z) \[\w+\] approvals: card sent for (.+)$")
_TOK = {"at": 0, "data": None}


def _up(port, host="127.0.0.1"):
    try:
        with socket.create_connection((host, port), timeout=0.35):
            return True
    except OSError:
        return False


def _json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _ts(z):
    """'2026-11-13T15:49:36.579Z' -> epoch seconds."""
    try:
        return datetime.strptime(z[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return 0


def _tail(path, size=200_000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - size))
            return f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []


def _env(key):
    try:
        for line in open(os.path.join(JS, "backend", ".env"), encoding="utf-8"):
            k, sep, v = line.strip().partition("=")
            if sep and k.strip() == key:
                return v.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def keepa_tokens():
    if time.time() - _TOK["at"] < 120 and _TOK["data"] is not None:
        return _TOK["data"]
    data = None
    k = _env("KEEPA_API_KEY")
    if k:
        try:
            import gzip
            req = urllib.request.Request("https://api.keepa.com/token?key=" + k, headers={"Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=8) as r:
                raw = r.read()
            j = json.loads((gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8"))
            data = {"left": j.get("tokensLeft"), "rate": j.get("refillRate"), "refill_in_s": round((j.get("refillIn") or 0) / 1000)}
        except Exception:
            data = None
    _TOK.update(at=time.time(), data=data)
    return data


def _short(t, n=46):
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def snapshot():
    now = time.time()
    svc = [{"id": i, "port": p, "label": l, "up": _up(p, h)} for i, p, l, h in SERVICES]
    comms = None
    try:
        with urllib.request.urlopen("http://127.0.0.1:8815/health", timeout=2) as r:
            comms = json.loads(r.read().decode("utf-8"))
    except Exception:
        pass

    cfg = _json(os.path.join(DATA, "deal_config.json"), {})
    lines = _tail(LOG)
    scans, megas, reels, cards = [], [], [], []
    for ln in lines:
        m = SCAN_RX.match(ln)
        if m:
            err = re.search(r"errors: (.*)$", m.group(5) or "")
            scans.append({"at": _ts(m.group(1)), "fetched": int(m.group(2)), "match": int(m.group(3)), "new": int(m.group(4)),
                          "error": err.group(1)[:120] if err else None})
            continue
        m = MEGA_RX.match(ln)
        if m:
            megas.append({"at": _ts(m.group(1)), "pct": int(m.group(2)), "title": _short(m.group(3))})
            continue
        m = REEL_RX.match(ln)
        if m:
            reels.append({"at": _ts(m.group(1)), "kind": m.group(3), "title": _short(m.group(4))})
            continue
        m = CARD_RX.match(ln)
        if m:
            cards.append({"at": _ts(m.group(1)), "video": m.group(2)[-60:]})
    seen = _json(os.path.join(DATA, "deals_seen.json"), {})
    posted = sorted((r for r in seen.values() if r.get("source") == "Keepa"), key=lambda r: r.get("at", ""))
    today = time.strftime("%Y-%m-%d")
    last_deals = [{"title": _short(r.get("title")), "pct": r.get("discount_pct"), "price": r.get("price"), "was": r.get("was"),
                   "at": datetime.fromisoformat(r["at"]).timestamp() if r.get("at") else 0} for r in posted[-8:]][::-1]
    rt = cfg.get("routing") or {}
    def chan(name):
        rows = [r for r in posted if r.get("channel") == name]      # only since the 2-channel routing (13.11.2026 17:55)
        t = rt.get(name) or {}
        return {"chat": t.get("chat") or ("@JarvisOS_SEAE_bot" if name == "family" else None),
                "range": [t.get("min"), t.get("max")] if t else None,
                "today": sum(1 for r in rows if str(r.get("at", "")).startswith(today)),
                "last": [{"title": _short(r.get("title")), "pct": r.get("discount_pct"), "price": r.get("price"),
                          "at": datetime.fromisoformat(r["at"]).timestamp() if r.get("at") else 0} for r in rows[-6:]][::-1]}
    channels = {"public": chan("public"), "family": chan("family"), "routing": bool(rt),
                "state": _json(os.path.join(DATA, "deal_routing_state.json"), {})}
    poll = int(cfg.get("keepa_poll_s") or 360)
    last_scan = scans[-1] if scans else None

    lock = _json(LOCK, None)
    if lock and lock.get("pid"):
        try:
            import psutil
            if not psutil.pid_exists(int(lock["pid"])):
                lock = None
        except Exception:
            pass
    jobs = {"running": 0, "queued": 0, "title": None, "progress": None}
    try:
        c = sqlite3.connect("file:%s?mode=ro" % os.path.join(DATA, "studio.db").replace("\\", "/"), uri=True, timeout=2)
        for st, n in c.execute("SELECT status, COUNT(*) FROM jobs WHERE status IN ('running','queued') GROUP BY status"):
            jobs[st] = n
        row = c.execute("SELECT title, progress FROM jobs WHERE status='running' ORDER BY started DESC LIMIT 1").fetchone()
        if row:
            jobs["title"], jobs["progress"] = _short(row[0], 40), row[1]
        c.close()
    except Exception:
        pass
    vids = []
    try:
        vids = sorted((f for f in os.listdir(VAULT) if f.endswith(".mp4")), key=lambda f: os.path.getmtime(os.path.join(VAULT, f)))
    except OSError:
        pass
    vault_today = [f for f in vids if f.startswith(today)]
    queue = (_json(os.path.join(DATA, "publish_queue.json"), {}) or {}).get("items", [])

    up = sum(1 for s in svc if s["up"])
    return {
        "ok": True, "now": now,
        "services": svc, "up": up, "total": len(svc),
        "comms": {"up": bool(comms and comms.get("ok")), "uptime_s": (comms or {}).get("uptime_s"), "last_tick": (comms or {}).get("last_tick")},
        "keepa": {
            "mode": cfg.get("sources", "all"), "min": cfg.get("min_discount"), "max_age_min": cfg.get("keepa_max_age_min"),
            "poll_s": poll, "per_scan": cfg.get("max_per_scan"), "tag": cfg.get("amazon_tag"),
            "last_scan": last_scan, "next_scan_at": (last_scan["at"] + poll) if last_scan else None,
            "scans": scans[-12:][::-1], "tokens": keepa_tokens(),
            "posted_today": sum(1 for r in posted if str(r.get("at", "")).startswith(today)), "posted_total": len(posted),
            "last_deals": last_deals, "megas": megas[-6:][::-1],
            "channels": channels,
        },
        "render": {
            "busy": bool(lock) or jobs["running"] > 0, "lock": (lock or {}).get("id"), "jobs": jobs,
            "vault_today": len(vault_today), "vault_total": len(vids), "last_video": vids[-1] if vids else None,
            "reels": reels[-5:][::-1],
        },
        "publish": {"pending": sum(1 for i in queue if i.get("status") == "pending"),
                    "approved": sum(1 for i in queue if i.get("status") == "approved"),
                    "cards": cards[-5:][::-1], "auto": False},
    }


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    s = snapshot()
    print(json.dumps({k: s[k] for k in ("up", "total", "comms", "render", "publish")}, ensure_ascii=False)[:900])
    print(json.dumps({k: v for k, v in s["keepa"].items() if k not in ("scans", "last_deals", "megas")}, ensure_ascii=False))
    print("last deals:", [d["title"] for d in s["keepa"]["last_deals"][:3]])

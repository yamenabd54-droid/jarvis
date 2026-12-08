"""
connector_manager.py - Jarvis HQ connectors registry (platforms / MCP tools like Higgsfield).

Runs on the LAPTOP only. Stores a central config connectors_config.json with, per connector:
  name, kind (inbox|mcp|api), mcp_url, cookie_path, tier_mode, free_quota, free_used, status.

SECURITY (hard rules, enforced here):
  * cookie_path is a POINTER ONLY. This module NEVER opens, reads, copies, prints or transmits the cookie file's
    contents - it only records the path so Yamen's own tools can use it. It may test that the path exists, nothing more.
  * No secrets are stored in the config (no cookie values, tokens or passwords) and the config is git-ignored.
  * Smart Tier picks the FREE tier automatically. It NEVER auto-spends: when the free tier is exhausted, a paid call
    is gated - pick_tier returns needs_approval=True (the Cost Gate), and Yamen must approve before any paid call.
  * Zero code or data goes on the PC.

  python connector_manager.py                 list connectors + live status
  python connector_manager.py add '<json>'    add/update one connector from a JSON object
  python connector_manager.py remove <name>
  python connector_manager.py check           re-check every connector's status
  python connector_manager.py tier <name>     show which tier would be used now
"""
import json, os, sys, time, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "connectors_config.json")
KINDS = ("inbox", "mcp", "api")
TIER_MODES = ("free_first", "free_only")        # never an auto "paid" mode: paid always goes through the Cost Gate


def _default():
    """Seed: the Higgsfield connector is the local drop-folder (inbox) pipeline - free, local, no cookies needed."""
    return {"connectors": [{
        "name": "Higgsfield", "kind": "inbox", "mcp_url": "", "cookie_path": "",
        "tier_mode": "free_first", "free_quota": None, "free_used": 0,
        "inbox_path": os.path.join(HERE, "Higgsfield_Inbox"),
        "status": "unknown", "checked": 0, "added": _now()}]}


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def load():
    try:
        d = json.load(open(CONFIG, encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("connectors"), list):
            return d
    except (OSError, ValueError):
        pass
    d = _default()
    save(d)
    return d


def save(d):
    tmp = CONFIG + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, CONFIG)


def _find(d, name):
    for c in d["connectors"]:
        if c.get("name", "").lower() == str(name).lower():
            return c
    return None


def _clean(c):
    """What leaves this module: the pointer path only, plus a flag whether that file exists. NEVER its contents."""
    out = dict(c)
    cp = c.get("cookie_path") or ""
    out["cookie_path"] = cp                               # pointer string, as stored
    out["cookie_present"] = bool(cp) and os.path.exists(cp)   # existence check only - the file is never opened
    return out


def add(name, mcp_url="", cookie_path="", tier_mode="free_first", free_quota=None, kind="mcp", inbox_path=""):
    name = str(name or "").strip()
    if not name:
        return {"ok": False, "error": "name required"}
    if kind not in KINDS:
        kind = "mcp"
    if tier_mode not in TIER_MODES:
        tier_mode = "free_first"
    d = load()
    c = _find(d, name)
    if not c:
        c = {"name": name, "added": _now()}
        d["connectors"].append(c)
    c.update({"kind": kind, "mcp_url": str(mcp_url or "").strip(), "cookie_path": str(cookie_path or "").strip(),
              "tier_mode": tier_mode, "inbox_path": str(inbox_path or "").strip() or c.get("inbox_path", "")})
    c.setdefault("free_used", 0)
    c["free_quota"] = free_quota if (free_quota in (None, "") or isinstance(free_quota, int)) else None
    st = status(c)
    c["status"], c["checked"] = st["status"], _now()
    save(d)
    return {"ok": True, "connector": _clean(c)}


def remove(name):
    d = load()
    n = len(d["connectors"])
    d["connectors"] = [c for c in d["connectors"] if c.get("name", "").lower() != str(name).lower()]
    save(d)
    return {"ok": len(d["connectors"]) < n, "removed": n - len(d["connectors"])}


def status(c):
    """Connected (green) / disconnected. inbox -> folder reachable; mcp/api -> the URL answers (<500)."""
    kind = c.get("kind")
    if kind == "inbox":
        p = c.get("inbox_path") or os.path.join(HERE, "Higgsfield_Inbox")
        ok = os.path.isdir(p)
        return {"status": "connected" if ok else "disconnected", "detail": p if ok else "folder not reachable"}
    url = c.get("mcp_url") or ""
    if not url:
        return {"status": "disconnected", "detail": "no MCP URL"}
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "Jarvis-HQ"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return {"status": "connected" if r.status < 500 else "disconnected", "detail": "MCP active (%s)" % r.status}
    except urllib.error.HTTPError as e:
        return {"status": "connected" if e.code < 500 else "disconnected", "detail": "HTTP %s" % e.code}
    except Exception as e:
        return {"status": "disconnected", "detail": str(e)[:80]}


def reconnect(name):
    d = load()
    c = _find(d, name)
    if not c:
        return {"ok": False, "error": "no connector %s" % name}
    st = status(c)
    c["status"], c["checked"] = st["status"], _now()
    save(d)
    return {"ok": st["status"] == "connected", "status": st["status"], "detail": st["detail"]}


def check_all():
    d = load()
    for c in d["connectors"]:
        st = status(c)
        c["status"], c["checked"] = st["status"], _now()
    save(d)
    return [_clean(c) for c in d["connectors"]]


def listing():
    return [_clean(c) for c in load()["connectors"]]


def pick_tier(name):
    """Smart Tier: use FREE automatically; when free is gone, a paid call is gated by the Cost Gate (never auto-spend)."""
    d = load()
    c = _find(d, name)
    if not c:
        return {"ok": False, "error": "no connector %s" % name}
    quota, used = c.get("free_quota"), int(c.get("free_used") or 0)
    free_left = (quota is None) or (used < quota)        # quota None = unlimited/unknown free -> treat as available
    if free_left:
        return {"ok": True, "tier": "free", "free_used": used, "free_quota": quota}
    if c.get("tier_mode") == "free_only":
        return {"ok": False, "tier": "free", "reason": "free quota exhausted and tier_mode is free_only"}
    return {"ok": False, "tier": "paid", "needs_approval": True,
            "reason": "الرصيد المجاني خلص لـ %s. النداء المدفوع لازم موافقتك (Cost Gate) قبل أي صرف." % name}


def record_use(name, n=1):
    """Count one FREE-tier use (for the smart-tier accounting). Paid use is never recorded here - it goes via the Cost Gate."""
    d = load()
    c = _find(d, name)
    if c:
        c["free_used"] = int(c.get("free_used") or 0) + int(n)
        save(d)
        return {"ok": True, "free_used": c["free_used"]}
    return {"ok": False, "error": "no connector %s" % name}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] == ["add"] and len(a) > 1:
        try:
            o = json.loads(a[1])
        except ValueError as e:
            print(json.dumps({"ok": False, "error": "bad json: %s" % e})); sys.exit(1)
        print(json.dumps(add(o.get("name"), o.get("mcp_url", ""), o.get("cookie_path", ""), o.get("tier_mode", "free_first"),
                             o.get("free_quota"), o.get("kind", "mcp"), o.get("inbox_path", "")), ensure_ascii=False, indent=1))
    elif a[:1] == ["remove"] and len(a) > 1:
        print(json.dumps(remove(a[1]), ensure_ascii=False))
    elif a[:1] == ["check"]:
        print(json.dumps(check_all(), ensure_ascii=False, indent=1))
    elif a[:1] == ["tier"] and len(a) > 1:
        print(json.dumps(pick_tier(a[1]), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(listing(), ensure_ascii=False, indent=1))

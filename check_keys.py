"""
check_keys.py - read-only health check of every key in C:\\Users\\yamen\\Jarvis\\.env

Calls only "who am I / list / usage" endpoints: it never sends a message, places a trade,
starts a call, publishes or logs in with a password. Prints OK / DEAD / EMPTY per field,
never the key value. Run:  python check_keys.py   (or double-click check_keys.bat)
"""
import base64, json, os, re, sys, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(HERE, ".env")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def read_env():
    env = {}
    with open(ENV, encoding="utf-8-sig") as fh:
        for line in fh:
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line.strip())
            if m:
                env[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return env


def http(url, headers=None, data=None, timeout=20):
    req = urllib.request.Request(url, headers=dict({"User-Agent": "jarvis-keycheck"}, **(headers or {})), data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, str(e)


def verdict(code, body="", ok_codes=(200,)):
    if code in ok_codes:
        return "OK", ""
    if code in (401, 403):
        return "DEAD", "rejected (%d)" % code
    if code == 0:
        return "NO NET", body[:80]
    return "ERROR", "HTTP %d %s" % (code, re.sub(r"\s+", " ", body)[:80])


def tg(v):
    c, b = http("https://api.telegram.org/bot%s/getMe" % v)
    s, n = verdict(c, b)
    if s == "OK":
        n = "@" + json.loads(b)["result"]["username"]
    return s, n


CHECKS = {
    "TELEGRAM_TOKEN":     tg,
    "TELEGRAM_BOT_TOKEN_2": tg,
    "TRAP_BOT_TOKEN":     tg,
    "TELEGRAM_API_KEY":   tg,
    "ANTHROPIC_API_KEY":  lambda v: verdict(*http("https://api.anthropic.com/v1/models",
                                       {"x-api-key": v, "anthropic-version": "2023-06-01"})),
    "OPENROUTER_API_KEY": lambda v: verdict(*http("https://openrouter.ai/api/v1/auth/key",
                                       {"Authorization": "Bearer " + v})),
    "GEMINI_API_KEY":     lambda v: verdict(*http("https://generativelanguage.googleapis.com/v1beta/models?key=" + v)),
    "ELEVENLABS_API_KEY": lambda v: verdict(*http("https://api.elevenlabs.io/v1/voices?page_size=1", {"xi-api-key": v})),
    "TWELVEDATA_KEY":     lambda v: _twelve(v),
    "BLAND_API_KEY":      lambda v: verdict(*http("https://api.bland.ai/v1/calls?page_size=1", {"authorization": v})),
    "IG_ACCESS_TOKEN":    lambda v: verdict(*http("https://graph.facebook.com/me?access_token=" + v)),
}


def _twelve(v):
    c, b = http("https://api.twelvedata.com/api_usage?apikey=" + v)
    if c == 200 and '"status":"error"' in b.replace(" ", ""):
        return "DEAD", "rejected"
    return verdict(c, b)


def t212(env):
    k, s = env.get("TRADING212_KEY", ""), env.get("TRADING212_SECRET", "")
    if not k or not s:
        return "EMPTY", "fill TRADING212_KEY and TRADING212_SECRET"
    host = {"demo": "https://demo.trading212.com", "live": "https://live.trading212.com"}.get(
        env.get("TRADING212_MODE", "live").lower(), "https://live.trading212.com")
    auth = "Basic " + base64.b64encode(("%s:%s" % (k, s)).encode()).decode()
    return verdict(*http(host + "/api/v0/equity/account/summary", {"Authorization": auth}))


def render_node(env):
    url = env.get("RENDER_NODE_URL", "")
    if not url:
        return "EMPTY", ""
    c, b = http(url.rstrip("/") + "/", {"Authorization": "Bearer " + env.get("RENDER_NODE_TOKEN", "")}, timeout=8)
    return ("OK", "reachable (HTTP %d)" % c) if c else ("OFFLINE", "render PC not reachable")


# keys that cannot be checked without logging in / sending something
NOT_CHECKED = {
    "GMAIL_APP_PASSWORD": "needs a mail login - not tested",
    "IG_GTA_PASSWORD": "needs an Instagram login - not tested",
    "IG_NICHE_PASSWORD": "needs an Instagram login - not tested",
    "ZERNIO_KEY": "no read-only endpoint known - not tested",
    "HIGGSFIELD_API_KEY": "no read-only endpoint known - not tested",
    "ZAPIER_MCP_TOKEN": "not tested",
    "TIKTOK_CLIENT_SECRET": "not tested", "TIKTOK_CLIENT_KEY": "not tested",
    "KEEPA_API_KEY": "not tested", "GOOGLE_PLACES_KEY": "same check as Gemini key family - not tested",
}


def main():
    env = read_env()
    rows = []
    for k, fn in CHECKS.items():
        if k not in env:
            continue
        v = env[k]
        rows.append((k,) + (("EMPTY", "") if not v else fn(v)))
    rows.append(("TRADING212_KEY/SECRET",) + t212(env))
    rows.append(("RENDER_NODE_URL/TOKEN",) + render_node(env))
    for k, why in NOT_CHECKED.items():
        if k in env:
            rows.append((k, "EMPTY" if not env[k] else "-", why if env[k] else ""))
    w = max(len(r[0]) for r in rows)
    for k, s, n in rows:
        print("%-*s  %-7s %s" % (w, k, s, n))
    bad = [r[0] for r in rows if r[1] in ("DEAD", "ERROR")]
    print("\nDEAD/ERROR:", ", ".join(bad) if bad else "none")


if __name__ == "__main__":
    main()

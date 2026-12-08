"""
web_hq/server.py - Jarvis Pixel HQ: live pixel-art office of every Jarvis agent.

  python web_hq\\server.py            -> http://127.0.0.1:8780 (this PC); phones use private Tailscale Serve on :8443
  Listens on 127.0.0.1 only. --lan opens it to loopback, private LAN and Tailscale.
  Key-protected (X-HQ-Key = logs/hq_key.txt, sent to Yamen by the Telegram /mobile command):
    POST /api/chat      -> CEO Jarvis (127.0.0.1:8770/api/chat, agent jarvis; risky tools still need Confirm in Jarvis)
    POST /api/enqueue   -> put one Top-10 trend (by id from logs/trends.json, never a free URL) into the render queue
  Open (LAN/Tailscale only): GET /api/trends (Top 10 list), POST /api/wake.
  Otherwise read-only, with ONE exception: POST /api/wake (the "⚡ انزل اشتغل" button) -> team/wake.py: a whip event for the
  animation + a status sweep that only reads queues and health-checks MoneyPrinterTurbo. Rate-limited, never publishes.  --local = 127.0.0.1 only.
  python web_hq\\server.py --port 8781

Reads logs/hq_events.jsonl (written by hq_telemetry.report) and streams it to the page with Server-Sent Events.
  GET /             the office (index.html + hq.js)
  GET /api/state    current state of every agent + recent events + error log (JSON)
  GET /events       SSE: "state" once on connect, then one "ev" per new event
"""
import hmac, ipaddress, json, os, secrets, socket, subprocess, sys, threading, time, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

WEB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(WEB)
sys.path.insert(0, ROOT)
sys.path.insert(0, WEB)                              # web_hq/live.py (new HQ live feed)
import hq_telemetry as hq

STATE = {a: {"agent": a, "state": "idle", "status": "", "ts": 0} for a in hq.AGENTS}
RECENT, ERRORS = [], []
WAKE_LOCK, WAKE_LAST = threading.Lock(), [0.0]
KEY_FILE = os.path.join(ROOT, "logs", "hq_key.txt")
ACTIVE_ACCOUNTS = ("gta", "niche", "power")      # FROZEN acct3: "arabic" paused from active queues/UI; re-add to un-freeze


def hq_key():
    """Private key for the CEO chat + queue actions (created once, 24 random url-safe chars)."""
    try:
        k = open(KEY_FILE, encoding="utf-8").read().strip()
        if len(k) >= 16:
            return k
    except OSError:
        pass
    os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
    k = secrets.token_urlsafe(18)
    open(KEY_FILE, "w", encoding="utf-8").write(k)
    return k
TODAY = {}                       # done events today per agent (CEO wall screen)
SEQ = [0]
COND = threading.Condition()
TYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".png": "image/png", ".ico": "image/x-icon"}


def apply(ev):
    a = ev.get("agent")
    if a not in STATE:
        return
    STATE[a] = dict(ev)
    if ev.get("state") == "done" and time.strftime("%Y-%m-%d", time.localtime(ev.get("ts", 0))) == time.strftime("%Y-%m-%d"):
        TODAY[a] = TODAY.get(a, 0) + 1
    RECENT.append(ev)
    del RECENT[:-60]
    if ev.get("state") == "error":
        ERRORS.append(ev)
        del ERRORS[:-40]


def tailer(pos=0):
    ino = None
    while True:
        try:
            st = os.stat(hq.EVENTS)
            if ino is not None and (st.st_size < pos):          # rotated
                pos = 0
            ino = st.st_ino
            if st.st_size > pos:
                with open(hq.EVENTS, encoding="utf-8") as f:
                    f.seek(pos)
                    chunk = f.read()
                    pos = f.tell()
                new = []
                for line in chunk.splitlines():
                    try:
                        new.append(json.loads(line))
                    except ValueError:
                        pass
                if new:
                    with COND:
                        for ev in new:
                            apply(ev)
                            SEQ[0] += 1
                            ev["_seq"] = SEQ[0]
                        COND.notify_all()
        except FileNotFoundError:
            pos = 0
        except Exception as e:
            print("tailer:", e, flush=True)
        time.sleep(0.4)


def snapshot():
    return {"agents": STATE, "recent": RECENT[-40:], "errors": ERRORS[-30:], "seq": SEQ[0], "now": time.time(),
            "today": TODAY}


ALLOWED = [ipaddress.ip_network(n) for n in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")]


_SYS = {"at": 0, "data": {}}


def sys_load():
    """{"cpu": %, "ram": %, "render": bool, "level": cool|busy|hot}. Cached 4 s; CPU % from psutil (no admin needed).
    Windows gives no CPU temperature without admin rights, so the heat level is driven by load + a running render."""
    import time as _t
    if _t.time() - _SYS["at"] < 4:
        return _SYS["data"]
    try:
        import psutil
        cpu, ram = psutil.cpu_percent(interval=None), psutil.virtual_memory().percent
    except Exception:
        cpu, ram = 0.0, 0.0
    try:
        import jarvis_toolkit as tk
        render = bool(tk.mpt_rendering())
    except Exception:
        render = False
    level = "hot" if cpu >= 80 else "busy" if (cpu >= 35 or render) else "cool"
    _SYS.update(at=_t.time(), data={"cpu": round(cpu), "ram": round(ram), "render": render, "level": level})
    return _SYS["data"]


def allowed(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        a = getattr(a, "ipv4_mapped", None) or a
        return any(a in n for n in ALLOWED)
    except ValueError:
        return False


def local_ips():
    """-> {"lan": [...], "tailscale": [...]} IPv4 addresses of this PC."""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        u.connect(("192.0.2.1", 9))                   # no packet is sent; picks the default-route interface
        ips.add(u.getsockname()[0])
        u.close()
    except OSError:
        pass
    try:
        out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5, creationflags=0x08000000).stdout
        ips.update(x.strip() for x in out.splitlines() if x.strip())
    except Exception:
        pass
    ips = sorted(i for i in ips if not i.startswith(("127.", "169.254.")))
    ts = ipaddress.ip_network("100.64.0.0/10")
    return {"tailscale": [i for i in ips if ipaddress.ip_address(i) in ts],
            "lan": [i for i in ips if ipaddress.ip_address(i) not in ts]}


def _brain(body=None):
    """GET/POST Jarvis' /api/brain on 8770 (loopback + X-Jarvis header). Never returns keys (only key yes/no flags)."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request("http://127.0.0.1:8770/api/brain", data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json; charset=utf-8", "X-Jarvis": "1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return {"ok": False, "error": "Jarvis (8770) did not answer: %s" % e}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def handle(self):
        if not allowed(self.client_address[0]):        # public addresses never get the office
            return
        super().handle()

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "frame-ancestors *")   # embeddable in the Jarvis app (no X-Frame-Options)
        self.end_headers()
        self.wfile.write(b)

    def _body(self, limit=8000):
        n = min(int(self.headers.get("Content-Length") or 0), limit)
        try:
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except ValueError:
            return {}

    def _keyed(self):
        return hmac.compare_digest((self.headers.get("X-HQ-Key") or "").strip(), hq_key())

    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/api/chat":
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            msg = str(self._body().get("message") or "").strip()[:2000]
            if not msg:
                return self._send(400, json.dumps({"ok": False, "error": "empty"}))
            if msg.lower().startswith("/deep_research") or msg.startswith("/بحث"):   # deep research -> local-deep-research (Ollama)
                q = msg.split(None, 1)[1].strip() if len(msg.split(None, 1)) > 1 else ""
                if not q:
                    return self._send(200, json.dumps({"ok": True, "text": "اكتب السؤال بعد /deep_research"}, ensure_ascii=False))

                def _dr():
                    import deep_research
                    r = deep_research.run(q)
                    out = ("🔎 بحث عميق: %s\n\n%s" % (q, r.get("summary", ""))) if r.get("ok") else ("🔎 البحث فشل: %s" % r.get("error"))
                    try:
                        import gold_alert
                        gold_alert.send_telegram(out[:3800])
                    except Exception:
                        pass
                threading.Thread(target=_dr, daemon=True).start()
                return self._send(200, json.dumps({"ok": True, "text": "🔎 عم يبحث عميق محلياً (Ollama)… النتيجة بتوصلك عالتيليغرام أول ما تجهز."}, ensure_ascii=False))
            body = json.dumps({"message": msg, "lang": "ar", "agent": "jarvis", "voice": False}).encode("utf-8")
            req = urllib.request.Request("http://127.0.0.1:8770/api/chat", data=body, method="POST",
                                         headers={"Content-Type": "application/json; charset=utf-8"})
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    j = json.loads(r.read().decode("utf-8"))
                txt = j.get("text") or ("خطأ: %s" % j.get("error", "no answer"))
                if j.get("confirms"):
                    txt += "\n\n🔐 في طلب بدو موافقتك: افتح جارفيس على اللابتوب واكبس Confirm."
                return self._send(200, json.dumps({"ok": True, "text": txt, "model": j.get("model") or "",
                                                   "fallback": j.get("fallback") or ""}, ensure_ascii=False))
            except Exception as e:
                return self._send(502, json.dumps({"ok": False, "error": "Jarvis (8770) did not answer: %s" % e}, ensure_ascii=False))
        if path == "/api/bob/fix":                        # Bob: auto-heal everything he can (Yamen's tap = key)
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            try:
                import jarvis_healer as jh
                threading.Thread(target=jh.fix_all, daemon=True).start()
                return self._send(200, json.dumps({"ok": True, "text": "🛠️ بوب عم يفحص ويصلّح... النتيجة بالسجل وعالتيليغرام"}, ensure_ascii=False))
            except Exception as e:
                return self._send(500, json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        if path in ("/api/connectors/add", "/api/connectors/remove", "/api/connectors/reconnect"):
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            try:
                import connector_manager as cm
                b = self._body()
                if path.endswith("/add"):
                    r = cm.add(b.get("name"), b.get("mcp_url", ""), b.get("cookie_path", ""), b.get("tier_mode", "free_first"),
                               b.get("free_quota"), b.get("kind", "mcp"), b.get("inbox_path", ""))
                elif path.endswith("/remove"):
                    r = cm.remove(b.get("name"))
                else:
                    r = cm.reconnect(b.get("name"))
                return self._send(200, json.dumps(r, ensure_ascii=False))
            except Exception as e:
                return self._send(500, json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        if path == "/api/niche":                          # account 2: queue one AI alternate-history idea (free, local MPT)
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            import niche_ai_history
            n, idea, known = niche_ai_history.add(str(self._body().get("idea") or "")[:300], "hq")
            return self._send(200, json.dumps({"ok": True, "text": ("موجودة من قبل: " if known else "🌌 دخلت الطابور (%d): " % n) + idea},
                                              ensure_ascii=False))
        if path == "/api/model":                         # model switcher (HQ dropdown): same brain.json as the Jarvis app (8770)
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            prov = str(self._body().get("provider") or "")
            if prov not in ("auto", "deepseek", "gemini", "claude", "orfree", "qwen"):
                return self._send(400, json.dumps({"ok": False, "error": "bad model"}))
            return self._send(200, json.dumps(_brain({"provider": prov}), ensure_ascii=False))
        if path == "/api/higgs/decide":                  # Higgsfield (browser) request: Yamen's confirm from the HQ (key) = same as hf_ok_/hf_no_
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            b = self._body()
            import higgsfield_bridge as hb
            ans = hb.decide(str(b.get("id") or "")[:16], bool(b.get("ok")))
            return self._send(200, json.dumps({"ok": True, "text": ans}, ensure_ascii=False))
        if path == "/api/publish":                       # HQ publish buttons = Yamen's own tap (key), same local code as Telegram
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            b = self._body()
            qid, dest = str(b.get("qid") or ""), str(b.get("dest") or "")
            data = {"gta": "pub_gta_", "niche": "pub_niche_", "nig": "pub_nig_", "ntt": "pub_ntt_", "skip": "dismiss_",
                    "redo": "redo_", "arab": "pub_arab_", "aig": "pub_aig_", "att": "pub_att_",
                    "ptt": "pub_ptt_", "pig": "pub_pig_", "pboth": "pub_pboth_"}.get(dest, "") + qid
            import publish_manager as pm
            if not pm.is_button(data):
                return self._send(400, json.dumps({"ok": False, "error": "bad request"}))

            def work():
                try:
                    ans = pm.on_button(data)
                except Exception as e:
                    ans = "❌ %s" % e
                try:
                    import gold_alert
                    gold_alert.send_telegram("🏢 من المقر: " + str(ans or "")[:3500])
                except Exception:
                    pass
            threading.Thread(target=work, daemon=True).start()
            return self._send(200, json.dumps({"ok": True, "text": "📤 عم نفّذ... النتيجة بتوصلك عالتيليغرام"}, ensure_ascii=False))
        if path == "/api/render/start":                  # HQ ⚡ button: answer at once, the work runs as its own process
            # no key: rendering never publishes, and do_POST already refuses anything outside loopback / LAN / Tailscale
            acc = str(self._body().get("account"))
            acc = acc if acc in ("niche", "power") else "gta"      # FROZEN acct3: arabic cannot be started from HQ
            log = open(os.path.join(ROOT, "logs", "render_now.log"), "a", encoding="utf-8")
            subprocess.Popen([sys.executable, os.path.join(ROOT, "render_now.py"), acc], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                             creationflags=0x08000000 | 0x00000008)
            hq.report({"niche": "motion", "arabic": "arabic", "power": "arabic"}.get(acc, "clipper"), "active", "⚡ Manual render requested (%s)" % acc)
            return self._send(200, json.dumps({"ok": True, "text": "⚡ انطلق (%s): المهمة بتبلّش هلأ، وبيوصلك تأكيد عالتيليغرام"
                                                % {"niche": "@cybe.rch", "arabic": "المسلسلات العربية", "power": "قواعد السلطة"}.get(acc, "GTA")},
                                              ensure_ascii=False))
        if path == "/api/render_now":                    # HQ button: start the next ready video for one account now
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            try:
                import render_now
                acc = "niche" if str(self._body().get("account")) == "niche" else "gta"
                return self._send(200, json.dumps(render_now.run(acc), ensure_ascii=False))
            except Exception as e:
                return self._send(500, json.dumps({"ok": False, "error": str(e)}))
        if path == "/api/enqueue":
            if not self._keyed():
                return self._send(403, json.dumps({"ok": False, "error": "key"}))
            try:
                import gta_autopilot
                r = gta_autopilot.on_trend_button("trend_" + str(self._body().get("id") or ""))
                return self._send(200, json.dumps({"ok": bool(r), "text": r or "?"}, ensure_ascii=False))
            except Exception as e:
                return self._send(500, json.dumps({"ok": False, "error": str(e)}))
        if path != "/api/wake":
            return self._send(404, "not found", "text/plain")
        try:
            from team import wake
        except Exception as e:
            return self._send(500, json.dumps({"ok": False, "error": str(e)}))
        with WAKE_LOCK:
            if time.time() - WAKE_LAST[0] < 10:
                return self._send(429, json.dumps({"ok": False, "error": "already awake"}))
            WAKE_LAST[0] = time.time()
        threading.Thread(target=wake.wake_up, args=("hq",), kwargs={"min_gap": 0}, daemon=True).start()
        self._send(202, json.dumps({"ok": True}))

    def _video(self, qid):
        """Stream a rendered reel (the 720p preview when there is one) so Yamen can watch it in Jarvis before publishing.
        Only reels in the publish queue, only to this PC / LAN / Tailscale (handle() already filters). Supports Range."""
        import publish_common as pc
        it = pc.queue_get(qid) or {}
        f = it.get("path") or ""
        prev = f[:-4] + "_tg.mp4" if f else ""
        f = prev if prev and os.path.exists(prev) else f
        if not f or not os.path.exists(f):
            return self._send(404, "not found", "text/plain")
        size = os.path.getsize(f)
        a, b = 0, size - 1
        rng = self.headers.get("Range") or ""
        if rng.startswith("bytes="):
            x, _, y = rng[6:].partition("-")
            a = int(x) if x.strip() else max(0, size - int(y or 0))
            b = int(y) if x.strip() and y.strip() else size - 1
            b = min(b, a + 4 * 1024 * 1024 - 1, size - 1)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1))
        if rng:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(a)
            left = b - a + 1
            while left > 0:
                chunk = fh.read(min(262144, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except Exception:
                    return
                left -= len(chunk)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/video/"):                   # watch a reel inside Jarvis / the HQ before publishing
            return self._video(path[7:].strip("/"))
        if path == "/api/key":                            # handle() already restricted us to loopback/LAN/Tailscale:
            return self._send(200, json.dumps({"key": hq_key()}))   # hand the current key to the trusted network so the chat never 403s on a stale ?key=
        if path == "/api/bob/scan":                       # Bob: read-only full sweep of every bot/service
            try:
                import jarvis_healer as jh
                return self._send(200, json.dumps({"bots": jh.scan_all()}, ensure_ascii=False))
            except Exception as e:
                return self._send(200, json.dumps({"bots": [], "error": str(e)}, ensure_ascii=False))
        if path == "/api/bob/log":                        # Bob: what broke and how it was fixed
            try:
                import jarvis_healer as jh
                return self._send(200, json.dumps({"log": jh.heal_log(30)}, ensure_ascii=False))
            except Exception as e:
                return self._send(200, json.dumps({"log": [], "error": str(e)}, ensure_ascii=False))
        if path == "/api/connectors":                     # connectors registry + live status (read-only)
            try:
                import connector_manager as cm
                return self._send(200, json.dumps({"connectors": cm.check_all()}, ensure_ascii=False))
            except Exception as e:
                return self._send(200, json.dumps({"connectors": [], "error": str(e)}, ensure_ascii=False))
        if path == "/api/live":                           # NEW HQ: real state of services, Keepa radar, render, publishing (read-only)
            try:
                import importlib, live
                return self._send(200, json.dumps(live.snapshot(), ensure_ascii=False))
            except Exception as e:
                return self._send(200, json.dumps({"ok": False, "error": str(e)[:200]}, ensure_ascii=False))
        if path == "/api/state":
            with COND:
                return self._send(200, json.dumps(snapshot(), ensure_ascii=False))
        if path == "/api/accounts":                       # platform switcher: health + waiting reels per account
            try:
                h = json.load(open(os.path.join(ROOT, "logs", "accounts_health.json"), encoding="utf-8"))
            except Exception:
                h = {"accounts": {}, "bots": {}}
            try:
                q = json.load(open(os.path.join(ROOT, "logs", "yt_queue.json"), encoding="utf-8"))
                for acc in ACTIVE_ACCOUNTS:            # FROZEN acct3: arabic excluded
                    chans = (acc,) if acc in ("niche", "power") else ("gta", "main", None, "")
                    h.setdefault("accounts", {}).setdefault(acc, {})["waiting"] = sum(
                        1 for v in q.values() if v.get("status") == "waiting" and v.get("channel") in chans)
            except Exception:
                pass
            try:
                import arabic_series                    # FROZEN acct3: keep Higgsfield status only, do not expose arabic as active account
                h["higgs"] = arabic_series.state()["higgs"]
            except Exception as e:
                h["higgs"] = {"locked": True, "why": "Higgsfield bridge did not answer", "error": str(e)}
            try:
                import niche_ai_history
                h["niche_ai"] = niche_ai_history.state()
            except Exception as e:
                h["niche_ai"] = {"error": str(e)}
            return self._send(200, json.dumps(h, ensure_ascii=False))
        if path == "/api/waiting":                        # reels waiting for Yamen's tap, split by project
            try:
                import publish_common as pc
                qa = pc.queue_all()
                items = qa.items() if isinstance(qa, dict) else [(x.get("id"), x) for x in qa]
                out = {"gta": [], "niche": [], "power": []}      # FROZEN acct3: arabic hidden from waiting
                for k, it in items:
                    if it.get("status") == "waiting" and it.get("channel") in out:
                        out[it["channel"]].append({"qid": k, "title": str(it.get("title") or "")[:90], "added": it.get("added") or it.get("ts")})
                for v in out.values():
                    v.sort(key=lambda x: str(x.get("added") or ""), reverse=True)
                    del v[6:]
                return self._send(200, json.dumps(out, ensure_ascii=False))
            except Exception as e:
                return self._send(200, json.dumps({"gta": [], "niche": [], "power": [], "error": str(e)}))
        if path == "/api/model":                         # active brain (read-only, no key needed: no secrets inside)
            b = _brain()
            return self._send(200, json.dumps({k: b.get(k) for k in ("provider", "label", "error")}, ensure_ascii=False))
        if path == "/api/gpu":                            # FORGE: GPU lane queue + render node load (read-only)
            try:
                import gpu_worker
                return self._send(200, json.dumps(gpu_worker.status(), ensure_ascii=False))
            except Exception as e:
                return self._send(200, json.dumps({"node": "down", "error": str(e)}))
        if path == "/api/sys":                            # CPU-reactive weather: load of this laptop (read-only, cheap)
            return self._send(200, json.dumps(sys_load()))
        if path == "/api/studio":                         # MOTION & SCRIPT STUDIO: architect + motion bots, pipeline jobs
            try:
                import motion_studio
                return self._send(200, json.dumps(motion_studio.state(), ensure_ascii=False))
            except Exception as e:
                return self._send(200, json.dumps({"error": str(e)}))
        if path == "/api/trends":
            try:
                t = json.load(open(os.path.join(ROOT, "logs", "trends.json"), encoding="utf-8"))
            except Exception:
                t = {"items": []}
            return self._send(200, json.dumps(t, ensure_ascii=False))
        if path == "/api/missions":                       # Live Tasks & Missions board (gta_autopilot state + clipper)
            try:
                ap = json.load(open(os.path.join(ROOT, "logs", "autopilot_state.json"), encoding="utf-8"))
            except Exception:
                ap = {}
            ap.pop("slots_done", None)
            with COND:
                ap["clipper"] = STATE.get("clipper")
                ap["studio"] = STATE.get("higgsfield")
                ap["publisher"] = STATE.get("publisher")
                ap["today_hq"] = TODAY
            ap["now"] = time.time()
            return self._send(200, json.dumps(ap, ensure_ascii=False))
        if path == "/events":
            return self.sse()
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        full = os.path.normpath(os.path.join(WEB, name))
        if not full.startswith(WEB) or not os.path.isfile(full) or full.endswith(".py"):
            return self._send(404, "not found", "text/plain")
        self._send(200, open(full, "rb").read(), TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

    def sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            with COND:
                snap, seen = json.dumps(snapshot(), ensure_ascii=False), SEQ[0]
            self.wfile.write(("event: state\ndata: %s\n\n" % snap).encode("utf-8"))
            self.wfile.flush()
            while True:
                with COND:
                    COND.wait(timeout=15)
                    new = [e for e in RECENT if e.get("_seq", 0) > seen]
                    seen = SEQ[0]
                if new:
                    for e in new:
                        self.wfile.write(("event: ev\ndata: %s\n\n" % json.dumps(e, ensure_ascii=False)).encode("utf-8"))
                else:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8780
    start = 0
    if os.path.exists(hq.EVENTS):
        with open(hq.EVENTS, encoding="utf-8") as f:
            lines = f.readlines()
            start = f.tell()
        for line in lines[-400:]:
            try:
                apply(json.loads(line))
            except ValueError:
                pass
    threading.Thread(target=tailer, args=(start,), daemon=True).start()
    host = "0.0.0.0" if "--lan" in sys.argv else "127.0.0.1"
    srv = ThreadingHTTPServer((host, port), H)
    srv.daemon_threads = True
    ips = local_ips()
    hq_key()
    lines = ["Jarvis Pixel HQ -> http://127.0.0.1:%d" % port]
    if host == "0.0.0.0":
        lines += ["\U0001F4F1 Mobile Access URL: http://%s:%d   (same Wi-Fi)" % (i, port) for i in ips["lan"]]
        lines += ["\U0001F4F1 Mobile Access URL: http://%s:%d   (Tailscale, works from anywhere)" % (i, port) for i in ips["tailscale"]]
    else:
        lines.append("\U0001F4F1 Mobile Access URL: https://miinm.tail769ce6.ts.net:8443   (private Tailscale)")
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    open(os.path.join(ROOT, "logs", "hq_urls.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    for l in lines:
        try:
            print(l, flush=True)
        except Exception:
            pass
    srv.serve_forever()


if __name__ == "__main__":
    main()

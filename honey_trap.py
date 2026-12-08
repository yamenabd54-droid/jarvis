"""
honey_trap.py - honeyport + canary file for Jarvis, with auto-block and Telegram alerts.

  1. Honeyport (default TCP 8080): any connection from a non-trusted IP is logged,
     the IP is blocked in Windows Firewall (inbound + outbound) and you get an alert.
  2. Canary file Desktop\\passwords.txt (fake content): change, delete, or (with
     Windows auditing on, set by start_trap.ps1) any open by another program -> alert.
     A local file access has no remote IP: the alert names the program instead.
  3. Telegram alert with two buttons (needs TRAP_BOT_TOKEN in .env = a SECOND bot,
     because Vega_Trade_Bot already polls the main bot):
       [ 🛑 إغلاق كافة السيرفرات والنظام ]  -> stops server.ps1 + Vega bots
       [ 🛡️ الإبقاء على الحظر فقط واستمرار العمل ] -> keeps the block, nothing else
     Only button presses from your own chat id (gold_alert.TELEGRAM_CHAT_ID) count.
     Without TRAP_BOT_TOKEN the alert goes through the main bot, without buttons.

Never blocked: loopback, this laptop's own IPs, your Tailscale net (100.64.0.0/10),
and anything in TRAP_ALLOW_IPS (.env, comma separated).

Usage (start_trap.ps1 runs it elevated - firewall + Security log need admin):
  pythonw honey_trap.py
  python  honey_trap.py --dry-run [--port 18080] [--canary PATH] [--simulate 203.0.113.5]
          dry run: prints alerts and firewall commands, sends and blocks nothing
"""
import ctypes, datetime, hashlib, ipaddress, json, os, re, socket, subprocess, sys, threading, time, urllib.request
import gold_alert as tg

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "logs", "honey_trap.log")
NO_WINDOW = 0x08000000
ARGS = sys.argv[1:]
DRY = "--dry-run" in ARGS
RULE_PREFIX = "HoneyTrap Block "
ALERT_GAP = 300          # same alert key at most every 5 min
IGNORE_PROCS = {"msmpeng.exe", "searchprotocolhost.exe", "searchindexer.exe", "searchfilterhost.exe",
                "mpdefendercoreservice.exe", "onedrive.exe"}
STOP_TASKS = ["Vega_Trade_Bot", "Vega_Position_Guard"]
STOP_PATTERN = r"Jarvis\\server\.ps1|vega_trade_bot\.py|vega_position_guard\.py"


def arg(name, default):
    return ARGS[ARGS.index(name) + 1] if name in ARGS and ARGS.index(name) + 1 < len(ARGS) else default


def read_env():
    env = {}
    try:
        for line in open(os.path.join(HERE, ".env"), encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    except OSError:
        pass
    return env


ENV = read_env()
PORT = int(arg("--port", ENV.get("TRAP_PORT", "8080")))
CANARY = arg("--canary", os.path.join(os.path.expanduser("~"), "Desktop", "passwords.txt"))
TRAP_TOKEN = ENV.get("TRAP_BOT_TOKEN", "").strip()
CHAT_ID = str(tg.TELEGRAM_CHAT_ID).strip()
EXTRA_ALLOW = [x.strip() for x in ENV.get("TRAP_ALLOW_IPS", "").split(",") if x.strip()]
last_alert = {}
lock = threading.Lock()


def log(msg):
    line = "%s %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def ps(command):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    return (r.stdout or "") + (r.stderr or "")


# ---------- who is trusted ----------
def own_ips():
    ips = {"127.0.0.1", "::1"}
    for line in ps("Get-NetIPAddress | Select-Object -ExpandProperty IPAddress").splitlines():
        if line.strip():
            ips.add(line.strip().split("%")[0])
    return ips


OWN = own_ips()


def trusted(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if a.is_loopback or ip in OWN or ip in EXTRA_ALLOW:
        return True
    return a.version == 4 and a in ipaddress.ip_network("100.64.0.0/10")   # own Tailscale devices


# ---------- response ----------
def block_ip(ip):
    name = RULE_PREFIX + ip
    cmd = ("if (-not (Get-NetFirewallRule -DisplayName '%s' -ErrorAction SilentlyContinue)) {"
           " New-NetFirewallRule -DisplayName '%s' -Direction Inbound -RemoteAddress %s -Action Block | Out-Null;"
           " New-NetFirewallRule -DisplayName '%s' -Direction Outbound -RemoteAddress %s -Action Block | Out-Null }; 'ok'"
           % (name, name, ip, name, ip))
    if DRY:
        log("[dry-run] would run: " + cmd)
        return "dry-run (not blocked)"
    out = ps(cmd)
    return "IP محظور بالجدار الناري" if "ok" in out else "فشل الحظر: " + out.strip()[:120]


def emergency_stop():
    cmd = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match '%s' } | "
           "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $_.ProcessId }; "
           "foreach ($t in @(%s)) { Stop-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue }"
           % (STOP_PATTERN, ", ".join("'%s'" % t for t in STOP_TASKS)))
    if DRY:
        log("[dry-run] would run emergency stop: " + cmd)
        return 0
    pids = [l for l in ps(cmd).splitlines() if l.strip().isdigit()]
    log("emergency stop: killed %d processes" % len(pids))
    return len(pids)


# ---------- telegram ----------
def bot(method, payload, token=None):
    url = "https://api.telegram.org/bot%s/%s" % (token or TRAP_TOKEN, method)
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


BUTTONS = {"inline_keyboard": [[{"text": "[ 🛑 إغلاق كافة السيرفرات والنظام ]", "callback_data": "trap:stop"}],
                               [{"text": "[ 🛡️ الإبقاء على الحظر فقط واستمرار العمل ]", "callback_data": "trap:keep"}]]}


def alert(key, kind, who, action):
    now = time.time()
    with lock:
        if now - last_alert.get(key, 0) < ALERT_GAP:
            return
        last_alert[key] = now
    text = ("🚨 فخ جارفيس\nالنوع: %s\nالمصدر: %s\nالوقت: %s\nالإجراء: %s"
            % (kind, who, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), action))
    log("ALERT " + text.replace("\n", " | "))
    if DRY:
        return
    try:
        if TRAP_TOKEN:
            bot("sendMessage", {"chat_id": CHAT_ID, "text": text, "reply_markup": BUTTONS})
        else:
            tg.send_telegram(text + "\n(الأزرار بدها TRAP_BOT_TOKEN)")
    except Exception as e:
        log("telegram failed: %s" % e)


def callbacks():
    """Long-poll the trap bot for button presses. Only Yamen's own chat may press."""
    offset = None
    while True:
        try:
            params = {"timeout": 30, "allowed_updates": ["callback_query"]}
            if offset is not None:
                params["offset"] = offset
            for u in bot("getUpdates", params).get("result", []):
                offset = u["update_id"] + 1
                cq = u.get("callback_query")
                if not cq:
                    continue
                if str(cq.get("from", {}).get("id")) != CHAT_ID:
                    bot("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "not allowed"})
                    log("button press from foreign id %s ignored" % cq.get("from", {}).get("id"))
                    continue
                msg = cq.get("message", {})
                bot("answerCallbackQuery", {"callback_query_id": cq["id"]})
                bot("editMessageReplyMarkup", {"chat_id": msg["chat"]["id"], "message_id": msg["message_id"],
                                               "reply_markup": {"inline_keyboard": []}})
                if cq.get("data") == "trap:stop":
                    n = emergency_stop()
                    bot("sendMessage", {"chat_id": CHAT_ID, "text": "🛑 تم الإيقاف الطارئ: سيرفر جارفيس وبوتات Vega موقفة (%d عملية). الفخ والحارس شغّالين." % n})
                elif cq.get("data") == "trap:keep":
                    bot("sendMessage", {"chat_id": CHAT_ID, "text": "🛡️ تمام: الحظر باقي، وكل شي شغّال."})
        except Exception as e:
            log("callback poll error: %s" % e)
            time.sleep(10)


# ---------- honeyport ----------
def intrusion(ip, src_port):
    if trusted(ip):
        log("honeyport: trusted %s:%s ignored" % (ip, src_port))
        return
    alert("port|" + ip, "اتصال على البورت الوهمي %d" % PORT, "IP %s (port %s)" % (ip, src_port), block_ip(ip))


def honeyport():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        s.bind(("0.0.0.0", PORT))
    except OSError as e:
        log("cannot open honeyport %d: %s - is the trap already running?" % (PORT, e))
        os._exit(1)
    s.listen(20)
    log("honeyport listening on %d" % PORT)
    while True:
        conn, (ip, src_port) = s.accept()
        try:
            conn.settimeout(2)
            conn.sendall(b"HTTP/1.1 401 Unauthorized\r\nServer: Microsoft-IIS/10.0\r\nContent-Length: 0\r\n\r\n")
        except OSError:
            pass
        finally:
            conn.close()
        threading.Thread(target=intrusion, args=(ip, src_port), daemon=True).start()


# ---------- canary file ----------
FAKE = ("# passwords - DO NOT SHARE\n"
        "gmail: yamen.backup@gmail.com / Winter2024!stg\n"
        "router: admin / FritzBox-7590-xK2\n"
        "bank-online: 4471209 / Pin 8812\n")   # all fake; real-looking bait only


def snap(path):
    try:
        st = os.stat(path)
        with open(path, "rb") as f:
            return (st.st_size, hashlib.sha256(f.read()).hexdigest())
    except OSError:
        return None


def canary_watch():
    if not os.path.exists(CANARY):
        with open(CANARY, "w", encoding="utf-8") as f:
            f.write(FAKE)
        log("canary created: " + CANARY)
    base = snap(CANARY)
    while True:
        time.sleep(3)
        now = snap(CANARY)
        if now is None:
            alert("file|deleted", "ملف الطُعم انحذف أو انتقل", CANARY, "رجّعت عملت الملف")
            with open(CANARY, "w", encoding="utf-8") as f:
                f.write(FAKE)
            base = snap(CANARY)
        elif now != base:
            alert("file|changed", "ملف الطُعم تعدّل", CANARY, "تنبيه فقط (محلي، ما في IP)")
            base = now


def audit_watch():
    """Reads Security event 4663 (needs admin + auditing set by start_trap.ps1)."""
    last = 0
    target = os.path.basename(CANARY).lower()
    me = os.getpid()
    while True:
        time.sleep(5)
        out = ps("Get-WinEvent -FilterHashtable @{LogName='Security';Id=4663;StartTime=(Get-Date).AddMinutes(-2)} "
                 "-ErrorAction SilentlyContinue | ForEach-Object { '{0}|{1}|{2}|{3}' -f $_.RecordId, "
                 "$_.Properties[6].Value, $_.Properties[11].Value, $_.Properties[10].Value }")
        for line in out.splitlines():
            parts = line.split("|")
            if len(parts) < 4 or not parts[0].isdigit():
                continue
            rid, obj, proc, pid = int(parts[0]), parts[1], parts[2], parts[3]
            if rid <= last or not obj.lower().endswith(target):
                continue
            last = max(last, rid)
            exe = os.path.basename(proc).lower()
            if exe in IGNORE_PROCS or str(me) == str(int(pid, 16) if pid.startswith("0x") else pid):
                continue
            alert("file|open|" + exe, "برنامج فتح ملف الطُعم", "%s (PID %s)" % (proc, pid), "تنبيه فقط (محلي، ما في IP)")


def main():
    try:
        __import__("env_check").require("Jarvis_Honey_Trap")   # logs which .env field is empty
    except Exception as _e:
        print("env_check failed:", _e)
    log("honey trap start (dry-run=%s, admin=%s, buttons=%s, port=%d)" % (DRY, is_admin(), bool(TRAP_TOKEN), PORT))
    if "--simulate" in ARGS:
        intrusion(arg("--simulate", "203.0.113.5"), 4444)
        return
    threading.Thread(target=canary_watch, daemon=True).start()
    if is_admin():
        threading.Thread(target=audit_watch, daemon=True).start()
    else:
        log("not admin: firewall blocks and file-open auditing will not work")
    if TRAP_TOKEN and not DRY:
        threading.Thread(target=callbacks, daemon=True).start()
    honeyport()


if __name__ == "__main__":
    main()

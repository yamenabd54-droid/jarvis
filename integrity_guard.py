"""
integrity_guard.py - "الحارس التقني" (WARDEN): strictly defensive, local-only checks of THIS PC and THIS project.

Every 10 minutes (thread in the Telegram bot, started by jarvis_telegram):
  1. File integrity  SHA256 of the protected / critical files (server.ps1, .env, agents.json, CLAUDE.md, the security +
                     trading scripts, MoneyPrinterTurbo config.toml). A change since the last check -> alert.
                     Only hashes are stored (logs/integrity.json), never file contents or secrets.
  2. Broken code     every tracked *.py must still compile; agents.json / config.toml must still parse.
  3. Open ports      new 0.0.0.0 / :: listeners that were not there at the baseline -> alert with the process name.
  4. Session backup  ig_session.json is copied to backup/sessions/ when it changed (keeps the last 5).
Alerts go to the HQ as a "warden" error event: Bob (void_resolver) picks it up, logs it and tells Yamen.
It never deletes, blocks, kills or changes anything.

  python integrity_guard.py            one check now (prints the report)
  python integrity_guard.py --rebaseline   accept the current state as the new normal
"""
import datetime, glob, hashlib, json, os, py_compile, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

STATE = os.path.join(HERE, "logs", "integrity.json")
SESS_BACKUP = os.path.join(HERE, "backup", "sessions")
MPT_CONFIG = os.path.join(os.path.expanduser("~"), "Downloads", "MoneyPrinterTurbo-main", "MoneyPrinterTurbo-main", "config.toml")
CRITICAL = ["server.ps1", ".env", "agents.json", "CLAUDE.md", "security_guard.py", "honey_trap.py", "gold_alert.py",
            "vega_trade_bot.py", "vega_position_guard.py", "trading212_check.py", MPT_CONFIG]
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
INTERVAL = 600


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {}


def _save(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(st, open(STATE, "w", encoding="utf-8"), indent=1)


def file_hashes():
    out = {}
    for f in CRITICAL:
        p = f if os.path.isabs(f) else os.path.join(HERE, f)
        if os.path.exists(p):
            out[os.path.basename(p) if os.path.isabs(f) else f] = _sha(p)
    return out


def broken_code():
    """Tracked .py files that no longer compile + config files that no longer parse."""
    bad = []
    try:
        files = subprocess.run(["git", "ls-files", "*.py"], cwd=HERE, capture_output=True, text=True, timeout=30,
                               creationflags=NO_WINDOW).stdout.split()
    except Exception:
        files = [os.path.basename(p) for p in glob.glob(os.path.join(HERE, "*.py"))]
    tmp = tempfile.mkdtemp(prefix="warden_")
    try:
        for f in files:
            p = os.path.join(HERE, f)
            if os.path.exists(p):
                try:
                    py_compile.compile(p, cfile=os.path.join(tmp, "x.pyc"), doraise=True)
                except py_compile.PyCompileError as e:
                    bad.append("%s: %s" % (f, str(e).splitlines()[-1][:120]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    try:
        json.load(open(os.path.join(HERE, "agents.json"), encoding="utf-8-sig"))
    except FileNotFoundError:
        pass
    except Exception as e:
        bad.append("agents.json does not parse: %s" % type(e).__name__)
    if os.path.exists(MPT_CONFIG):
        try:
            import tomllib
            tomllib.load(open(MPT_CONFIG, "rb"))
        except Exception as e:
            bad.append("MoneyPrinterTurbo config.toml does not parse: %s" % type(e).__name__)
    return bad


def listeners():
    """{"0.0.0.0:8780": "python.exe", ...} for sockets reachable from the network."""
    out = {}
    try:
        ps = ("Get-NetTCPConnection -State Listen | Where-Object { $_.LocalAddress -in '0.0.0.0','::' } | "
              "ForEach-Object { $_.LocalAddress + ':' + $_.LocalPort + '|' + (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName }")
        txt = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60,
                             creationflags=NO_WINDOW).stdout
        for line in txt.splitlines():
            if "|" in line:
                k, v = line.strip().split("|", 1)
                out[k] = v or "?"
    except Exception:
        pass
    return out


def backup_session():
    src = os.path.join(HERE, "ig_session.json")
    if not os.path.exists(src):
        return None
    os.makedirs(SESS_BACKUP, exist_ok=True)
    h = _sha(src)
    olds = sorted(glob.glob(os.path.join(SESS_BACKUP, "ig_session_*.json")))
    if olds and _sha(olds[-1]) == h:
        return None
    dst = os.path.join(SESS_BACKUP, "ig_session_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(src, dst)
    for old in olds[:-4]:                      # keep the newest 5 (backup/ is gitignored, stays on this PC)
        try:
            os.remove(old)
        except OSError:
            pass
    return dst


def check(rebaseline=False):
    hq.report("warden", "active", "Checking file integrity (SHA256)...")
    st = _load()
    alerts = []
    hashes = file_hashes()
    old = st.get("hashes") or {}
    if old and not rebaseline:
        for f, h in hashes.items():
            if f in old and old[f] != h:
                alerts.append("ملف محمي تغيّر: %s" % f)
        for f in old:
            if f not in hashes:
                alerts.append("ملف محمي اختفى: %s" % f)
    hq.report("warden", "active", "Compiling project code...")
    bad = broken_code()
    alerts += ["كود مكسور: %s" % b for b in bad]
    hq.report("warden", "active", "Scanning open ports...")
    ports = listeners()
    base = st.get("ports")
    if base is not None and not rebaseline:
        new = {k: v for k, v in ports.items() if k not in base
               and not 49152 <= int(k.rsplit(":", 1)[-1]) <= 65535}      # skip Windows dynamic RPC ports
        for k, v in new.items():
            alerts.append("بورت جديد مفتوح للشبكة: %s (%s)" % (k, v))
    saved = backup_session()
    st.update({"hashes": hashes, "ports": ports if (base is None or rebaseline) else base,
               "last": datetime.datetime.now().isoformat(timespec="seconds"), "last_alerts": alerts})
    _save(st)
    if alerts:
        hq.report("warden", "error", "integrity: " + " | ".join(alerts)[:150])
    else:
        hq.report("warden", "done", "All good: %d files, %d ports, code compiles%s" % (len(hashes), len(ports),
                                                                                     ", session backed up" if saved else ""))
    return {"alerts": alerts, "files": len(hashes), "ports": ports, "session_backup": saved}


_started = [False]


def _loop():
    time.sleep(20)
    while True:
        try:
            check()
        except Exception as e:
            hq.report("warden", "idle", "check skipped: %s" % str(e)[:80])
        time.sleep(INTERVAL)


def start_in_background():
    if _started[0]:
        return
    _started[0] = True
    threading.Thread(target=_loop, daemon=True, name="warden").start()


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(json.dumps(check(rebaseline="--rebaseline" in sys.argv), ensure_ascii=False, indent=1))

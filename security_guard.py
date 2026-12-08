"""
security_guard.py - watches the laptop for new persistence or suspicious processes
and sends one Telegram alert per new finding (via gold_alert.send_telegram).

Checks:
  1. processes running from Temp / Roaming / Downloads / Public / Windows\\Temp
  2. Run / RunOnce registry keys (HKCU + HKLM) - new or changed entries
  3. Startup folders - new files
  4. scheduled tasks - new tasks
  5. Discord desktop_core index.js - must stay the original one-liner

Usage:
  pythonw security_guard.py --init      save the current state as the trusted baseline
  python  security_guard.py --once --dry-run   one scan, print findings, send nothing
  pythonw security_guard.py             loop every INTERVAL seconds, alert on Telegram
"""
import csv, glob, io, json, os, subprocess, sys, time, winreg
import gold_alert as tg

HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(HERE, "security_guard_baseline.json")
STATE = os.path.join(HERE, "security_guard_state.json")
INTERVAL = 120

SUSPICIOUS_DIRS = ["\\appdata\\local\\temp\\", "\\appdata\\roaming\\", "\\downloads\\",
                   "\\users\\public\\", "\\windows\\temp\\"]
DISCORD_ORIGINAL = "module.exports = require('./core.asar');"
RUN_KEYS = [
    (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
    (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\RunOnce"),
    (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run"),
    (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\RunOnce"),
    (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"),
]
STARTUP_DIRS = [
    os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"),
    os.path.expandvars(r"%PROGRAMDATA%\Microsoft\Windows\Start Menu\Programs\StartUp"),
]
NO_WINDOW = 0x08000000


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=NO_WINDOW)
    return r.stdout


def processes():
    out = run(["powershell", "-NoProfile", "-Command",
               "Get-CimInstance Win32_Process | Select-Object ProcessId,Name,ExecutablePath | ConvertTo-Json -Compress"])
    try:
        data = json.loads(out or "[]")
    except ValueError:
        return {}
    found = {}
    for p in data if isinstance(data, list) else [data]:
        path = (p.get("ExecutablePath") or "")
        if any(d in path.lower() for d in SUSPICIOUS_DIRS):
            found[path] = p.get("Name") or ""
    return found


def run_keys():
    found = {}
    for hive, sub in RUN_KEYS:
        try:
            k = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        i = 0
        while True:
            try:
                name, value, _ = winreg.EnumValue(k, i)
            except OSError:
                break
            found["%s\\%s" % (sub.split("\\")[-1], name)] = str(value)
            i += 1
        winreg.CloseKey(k)
    return found


def startup_files():
    return sorted(f for d in STARTUP_DIRS for f in glob.glob(os.path.join(d, "*"))
                  if not f.lower().endswith("desktop.ini"))


def scheduled_tasks():
    out = run(["schtasks", "/query", "/fo", "csv", "/nh"])
    return sorted({row[0] for row in csv.reader(io.StringIO(out)) if row and row[0].startswith("\\")})


def discord_problems():
    bad = []
    for root in ("Discord", "DiscordPTB", "DiscordCanary"):
        pattern = os.path.expandvars(r"%%LOCALAPPDATA%%\%s\app-*\modules\discord_desktop_core-*\discord_desktop_core" % root)
        for core in glob.glob(pattern):
            idx = os.path.join(core, "index.js")
            try:
                text = open(idx, encoding="utf-8", errors="replace").read().strip()
            except OSError:
                continue
            if text != DISCORD_ORIGINAL:
                bad.append(idx)
            extra = [f for f in glob.glob(os.path.join(core, "*.js")) if os.path.basename(f) != "index.js"]
            bad += extra
    return bad


def snapshot():
    return {"run_keys": run_keys(), "startup": startup_files(), "tasks": scheduled_tasks()}


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def findings(base):
    now = snapshot()
    out = []
    for path, name in processes().items():
        out.append(("proc|" + path, "عملية شغّالة من مسار حساس: %s\n%s" % (name, path)))
    for key, val in now["run_keys"].items():
        if base["run_keys"].get(key) != val:
            out.append(("run|%s|%s" % (key, val), "مفتاح تشغيل تلقائي جديد أو متغيّر: %s\n%s" % (key, val)))
    for f in set(now["startup"]) - set(base["startup"]):
        out.append(("startup|" + f, "ملف جديد بمجلد Startup:\n%s" % f))
    for t in set(now["tasks"]) - set(base["tasks"]):
        out.append(("task|" + t, "مهمة مجدولة جديدة: %s" % t))
    for f in discord_problems():
        out.append(("discord|" + f, "ملف Discord متعدّل (ممكن سرقة توكن):\n%s" % f))
    return out


def scan(dry_run):
    base = load(BASELINE, None)
    if base is None:
        print("no baseline - run with --init first")
        return
    state = load(STATE, {"alerted": []})
    for key, text in findings(base):
        if key in state["alerted"]:
            continue
        msg = "\U0001F6E1 حارس الجهاز\n" + text + "\nإذا هاد إنت، شغّل security_guard.py --init لتحديث القائمة."
        print(msg + "\n")
        if not dry_run and tg.send_telegram(msg):
            state["alerted"].append(key)
    if not dry_run:
        save(STATE, state)


def main():
    try:
        __import__("env_check").require("Jarvis_Security_Guard")   # logs which .env field is empty
    except Exception as _e:
        print("env_check failed:", _e)
    args = sys.argv[1:]
    if "--init" in args:
        save(BASELINE, snapshot())
        save(STATE, {"alerted": []})
        print("baseline saved:", BASELINE)
        return
    if "--once" in args:
        scan("--dry-run" in args)
        return
    while True:
        try:
            scan(False)
        except Exception as e:
            print("scan failed:", e)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()

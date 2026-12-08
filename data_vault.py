"""
data_vault.py - the Memory & Data Vault Logger (the robot beside Bob in the HQ, agent id "warden").

Once a day it zips Jarvis' memory and records into  Documents\\Jarvis\\Vault\\YYYY-MM-DD.zip  and keeps the last 14:
  memory.md, brain.json, history/*.json, series/*.json, logs/*.json (queues, ledgers, health, healer state)
Never archived: .env*, sessions, cookies, tokens, keys (secrets stay only where they are).

  python data_vault.py          snapshot now
"""
import datetime, glob, os, sys, threading, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

VAULT = os.path.join(os.path.expanduser("~"), "Documents", "Jarvis", "Vault")
KEEP = 14
PATTERNS = ["memory.md", "brain.json", "history/*.json", "series/*.json", "logs/*.json"]
SECRET = ("session", "cookie", "token", "secret", "credential", ".env", "key")
_started = [False]


def _files():
    seen = set()
    for pat in PATTERNS:
        for f in glob.glob(os.path.join(HERE, pat)):
            name = os.path.basename(f).lower()
            if os.path.isfile(f) and not any(s in name for s in SECRET) and f not in seen:
                seen.add(f)
                yield f


def snapshot():
    os.makedirs(VAULT, exist_ok=True)
    day = datetime.date.today().isoformat()
    out = os.path.join(VAULT, day + ".zip")
    hq.report("warden", "active", "Data Vault: archiving memory + records")
    n = size = 0
    with zipfile.ZipFile(out + ".part", "w", zipfile.ZIP_DEFLATED) as z:
        for f in _files():
            try:
                z.write(f, os.path.relpath(f, HERE))
                n += 1
                size += os.path.getsize(f)
            except OSError:
                pass                                  # a file being written right now: next snapshot takes it
    os.replace(out + ".part", out)
    for old in sorted(glob.glob(os.path.join(VAULT, "*.zip")))[:-KEEP]:
        try:
            from void_resolver import _recycle         # deletions go to the Recycle Bin
            _recycle(old)
        except Exception:
            pass
    hq.report("warden", "done", "Vault %s: %d files, %.1f MB" % (day, n, size / 1e6), artifact=out)
    return {"ok": True, "file": out, "files": n, "mb": round(size / 1e6, 1)}


def _loop():
    time.sleep(300)
    while True:
        try:
            if not os.path.exists(os.path.join(VAULT, datetime.date.today().isoformat() + ".zip")):
                snapshot()
        except Exception as e:
            hq.report("warden", "error", "Vault: %s" % str(e)[:100])
        time.sleep(3600)


def start_in_background():
    if _started[0]:
        return
    _started[0] = True
    threading.Thread(target=_loop, daemon=True, name="data_vault").start()


if __name__ == "__main__":
    print(snapshot())

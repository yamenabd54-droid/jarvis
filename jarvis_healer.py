"""
jarvis_healer.py - Jarvis self-healing watchdog (own scheduled task "Jarvis_Healer", pythonw, starts at logon).

Bob (void_resolver) lives INSIDE the Telegram bot and fixes event-level errors (sessions, rate limits, renders).
The healer sits OUTSIDE every service, so it still works when a whole process is dead.

Every 60 s it checks (FIXER PROTOCOL: read the evidence first, fix, retry - max 3 attempts, then report plainly):
  bot      vega_trade_bot.py (Telegram bot + niche worker + Bob) must be running   -> schtasks /Run Vega_Trade_Bot
  hq       web_hq/server.py must answer on 127.0.0.1:8780                           -> start it again (hidden)
  mpt      MoneyPrinterTurbo API on 8090 (only when no render is running)           -> jarvis_toolkit.mpt_ensure_api()
  ollama   local Ollama on 11434 (Script Architect)                                  -> start "ollama serve" (hidden)
  crashes  new Python tracebacks in logs/*.log, grouped by file:line:exception.
           The same crash 3+ times in 6 h inside a Jarvis .py file -> local Qwen writes a PATCH PROPOSAL
           (find/replace, compile-checked on a copy). It is NOT applied by itself: Yamen applies it with
           `python jarvis_healer.py apply <id>` (backup first, compile check, automatic rollback).
  deps     once a day: missing imports seen in tracebacks + `pip list --outdated` -> logged (nothing is installed).

Telegram: silent while it works. ONE message after a successful repair:
  "🩺 تم اكتشاف عطل في <module> وتم إصلاحه"   - or one plain report after 3 failed attempts, or a patch proposal.
Never edits protected files (server.ps1, security, trading, .env, config.toml, agents.json, CLAUDE.md), never
installs or downloads code, never publishes, never sends anything to anyone but Yamen.

  python jarvis_healer.py            one check now (prints the report, sends nothing)
  python jarvis_healer.py --watch    run forever (the scheduled task)
  python jarvis_healer.py patches    list patch proposals
  python jarvis_healer.py apply ID   apply one proposal (backup + compile check + rollback)
  python jarvis_healer.py reject ID  drop one proposal
"""
import datetime, glob, hashlib, json, os, py_compile, re, shutil, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
STATE = os.path.join(HERE, "logs", "healer.json")
LOG = os.path.join(HERE, "logs", "healer.log")
PATCHES = os.path.join(HERE, "logs", "healer_patches")
BACKUP = os.path.join(HERE, "backup")
PY = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python", "Python313", "python.exe")
OLLAMA_EXE = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
HQ_URL = "http://127.0.0.1:8780/"
MAX_TRIES = 3
PROTECTED = re.compile(r"(server\.ps1|\.env|config\.toml|agents\.json|CLAUDE\.md|security|trade|trading|vega_|gold_|"
                       r"honey|integrity_guard|jarvis_healer)", re.I)
NO_WINDOW = 0x08000000


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 1024 * 1024:
            os.replace(LOG, LOG + ".1")
    except OSError:
        pass
    import log_mask                                  # one masking function for every log write
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (_now(), log_mask.mask(msg)))


def _load():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {"incidents": {}, "offsets": {}, "crashes": {}, "deps_day": ""}


def _save(d):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


def tell(text, quiet=False):
    """One Telegram message to Yamen (bot 1). quiet=True (one-off CLI run) -> only logged."""
    log("TELEGRAM " + text.replace("\n", " | ")[:300])
    if quiet:
        return
    try:
        import gold_alert
        gold_alert.send_telegram(text)
    except Exception as e:
        log("telegram failed: %s" % e)


# ---------- service probes + fixes ----------

def _procs(fragment):
    import psutil
    out = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            if any(fragment in (c or "") for c in (p.info["cmdline"] or [])):
                out.append(p.info["pid"])
        except Exception:
            pass
    return out


def _http_ok(url, timeout=8):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except urllib.error.HTTPError as e:
        return e.code < 500
    except Exception:
        return False


def check_bot():
    return (True, "running") if _procs("vega_trade_bot.py") else (False, "vega_trade_bot.py is not running")


def fix_bot():
    r = subprocess.run(["schtasks", "/Run", "/TN", "Vega_Trade_Bot"], capture_output=True, text=True, creationflags=NO_WINDOW)
    time.sleep(12)
    return check_bot()[0], (r.stdout or r.stderr).strip()[:120]


def check_hq():
    return (True, "answering") if _http_ok(HQ_URL) else (False, "web_hq/server.py does not answer on :8780")


def fix_hq():
    for pid in _procs(os.path.join("web_hq", "server.py")):     # a hung server holds the port
        try:
            import psutil
            psutil.Process(pid).kill()
        except Exception:
            pass
    time.sleep(2)
    err = open(os.path.join(HERE, "logs", "hq_server.err"), "a", encoding="utf-8")   # keep the traceback if it dies
    subprocess.Popen([PY, os.path.join(HERE, "web_hq", "server.py")], cwd=HERE, creationflags=NO_WINDOW,
                     stdout=subprocess.DEVNULL, stderr=err)
    time.sleep(6)
    return check_hq()[0], "server.py restarted"


def check_mpt():
    import jarvis_toolkit as tk
    if tk.mpt_rendering():
        return True, "rendering (not touched)"
    return (True, "API up") if _http_ok(tk.MPT_API.rsplit("/api", 1)[0] + "/docs", 15) else (False, "MPT API on :8090 is down")


def fix_mpt():
    import jarvis_toolkit as tk
    r = tk.mpt_ensure_api()
    time.sleep(5)
    return check_mpt()[0], str(r.get("status") or r.get("error") or r)[:120]


def check_ollama():
    if not os.path.exists(OLLAMA_EXE):
        return True, "not installed (skipped)"
    return (True, "up") if _http_ok("http://127.0.0.1:11434/api/tags", 5) else (False, "Ollama on :11434 is down")


def fix_ollama():
    subprocess.Popen([OLLAMA_EXE, "serve"], creationflags=NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(8)
    return check_ollama()[0], "ollama serve started"


def check_ui():
    return (True, "answering") if _http_ok("http://127.0.0.1:8770/api/status") else (False, "Jarvis app server (server.ps1) is down on :8770")


def fix_ui():
    """Start server.ps1 hidden, unchanged (the file itself is protected and never edited)."""
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File",
                      os.path.join(HERE, "server.ps1")], cwd=HERE, creationflags=NO_WINDOW,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(15)
    return check_ui()[0], "server.ps1 started"


SERVICES = {   # name: (label shown to Yamen, check, fix)
    "bot": ("بوت التيليغرام (vega_trade_bot)", check_bot, fix_bot),
    "hq": ("سيرفر المقر (web_hq)", check_hq, fix_hq),
    "ui": ("سيرفر تطبيق جارفيس (server.ps1)", check_ui, fix_ui),
    "mpt": ("MoneyPrinterTurbo", check_mpt, fix_mpt),
    "ollama": ("Ollama / Qwen", check_ollama, fix_ollama),
}
# Services retired on purpose (one name per line in healer_disabled.txt) are neither checked nor restarted.
# 2026-11-13: "hq" (web_hq :8780) retired - its job moved into the Jarvis desktop app (JarvisStudio :8800 /app.html).
try:
    for _name in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "healer_disabled.txt"), encoding="utf-8").read().split():
        SERVICES.pop(_name.strip(), None)
except OSError:
    pass


HEAL_LOG = os.path.join(HERE, "logs", "bob_heal_log.json")


def _heal_log_add(name, label, problem, action, fixed):
    """Append one entry to Bob's heal log (what the problem was and how it was fixed). Read by the HQ [sijil] button."""
    try:
        arr = json.load(open(HEAL_LOG, encoding="utf-8")) if os.path.exists(HEAL_LOG) else []
    except Exception:
        arr = []
    arr.append({"at": _now(), "bot": name, "label": label, "problem": str(problem)[:200],
                "action": str(action)[:200], "fixed": bool(fixed)})
    try:
        json.dump(arr[-200:], open(HEAL_LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception:
        pass


def heal_log(n=30):
    try:
        return list(reversed(json.load(open(HEAL_LOG, encoding="utf-8"))))[:n]
    except Exception:
        return []


def _check_inbox_ext():
    import higgsfield_inbox as hb
    bad = []
    for folder in hb.INBOXES:
        if os.path.isdir(folder):
            bad += [n for n in os.listdir(folder) if n.lower().endswith(".mp4.mp4")]
    return {"name": "higgs", "label": "مجلد Higgsfield (HIGGS)", "ok": not bad,
            "problem": "" if not bad else "امتداد مكرر .mp4.mp4: %s" % ", ".join(bad[:3])}


def _fix_inbox_ext():
    import higgsfield_inbox as hb
    fixed = []
    for folder in hb.INBOXES:
        if not os.path.isdir(folder):
            continue
        for n in list(os.listdir(folder)):
            if n.lower().endswith(".mp4.mp4"):
                new = hb._dedupe_ext(os.path.join(folder, n))
                if os.path.basename(new) != n:
                    fixed.append(os.path.basename(new))
    return fixed


def _check_power_cfg():
    try:
        import multi_config as mc
        acc = mc.ACCOUNTS.get("power", {})
    except Exception as e:
        return {"name": "pub", "label": "إعدادات نشر power (PUB)", "ok": False, "problem": "multi_config: %s" % e}
    miss = [f for f in (acc.get("ig_session"), acc.get("tiktok_token")) if f and not os.path.exists(os.path.join(HERE, f))]
    return {"name": "pub", "label": "إعدادات نشر power (PUB)", "ok": not miss,
            "problem": "" if not miss else "ملفات نشر ناقصة (يعملها يامن): %s" % ", ".join(miss)}


EXTRA_CHECKS = (_check_inbox_ext, _check_power_cfg)


def scan_all():
    """Read-only full sweep of every bot/service. -> [{name,label,ok,problem}] for the HQ [فحص شامل] button."""
    out = []
    for name, (label, check, _fix) in SERVICES.items():
        try:
            ok, why = check()
        except Exception as e:
            ok, why = False, "check failed: %s" % e
        out.append({"name": name, "label": label, "ok": bool(ok), "problem": "" if ok else str(why)[:200]})
    for extra in EXTRA_CHECKS:
        try:
            out.append(extra())
        except Exception as e:
            out.append({"name": "?", "label": "?", "ok": False, "problem": str(e)[:200]})
    return out


def fix_all(quiet=True):
    """Fix everything Bob can, record each repair to the heal log. For the HQ [إصلاح تلقائي] button (run in a thread)."""
    d = _load()
    rep = heal_services(d, quiet)                      # services: each successful fix is logged inside heal_services
    ext = _fix_inbox_ext()
    if ext:
        _heal_log_add("higgs", "مجلد Higgsfield (HIGGS)", "امتداد مكرر .mp4.mp4", "صلّحت الأسماء: %s" % ", ".join(ext), True)
    _save(d)
    return {"services": rep, "inbox_ext_fixed": ext}


def heal_services(d, quiet=False):
    report = []
    for name, (label, check, fix) in SERVICES.items():
        inc = d["incidents"].setdefault(name, {"tries": 0, "since": None, "reported": False})
        try:
            ok, why = check()
        except Exception as e:
            ok, why = False, "check failed: %s" % e
        if ok:
            if inc["since"]:
                log("%s healthy again" % name)
            d["incidents"][name] = {"tries": 0, "since": None, "reported": False}
            report.append("%s: OK (%s)" % (name, why))
            continue
        inc["since"] = inc["since"] or _now()
        if inc["tries"] >= MAX_TRIES:                 # gave up: one plain report, then wait for a human / 6 h
            if not inc["reported"]:
                tell("🩺 %s واقف، جرّبت أصلّحه %d مرات وما زبط.\nالسبب: %s\nشوف logs/healer.log" % (label, MAX_TRIES, why), quiet)
                _heal_log_add(name, label, why, "جرّبت %d مرات وما زبط — بدها نظرة يدوية" % MAX_TRIES, False)
                inc["reported"] = True
            report.append("%s: DOWN, gave up (%s)" % (name, why))
            continue
        inc["tries"] += 1
        log("%s down (%s) -> fix try %d/%d" % (name, why, inc["tries"], MAX_TRIES))
        try:
            fixed, how = fix()
        except Exception as e:
            fixed, how = False, "fix error: %s" % e
        log("%s fix: %s (%s)" % (name, "OK" if fixed else "failed", how))
        if fixed:
            tell("🩺 تم اكتشاف عطل في %s وتم إصلاحه.\nالمشكلة: %s\nالحل: %s" % (label, why, how), quiet)
            _heal_log_add(name, label, why, how, True)
            d["incidents"][name] = {"tries": 0, "since": None, "reported": False}
        report.append("%s: %s -> %s" % (name, why, "fixed" if fixed else "try %d failed" % inc["tries"]))
    return report


# ---------- crash watch: tracebacks in the logs ----------

TB = re.compile(r"Traceback \(most recent call last\):\n(?:[ \t].*\n)+?(\w[\w.]*(?:Error|Exception|Exit|Interrupt)[^\n]*)")
FRAME = re.compile(r'File "([^"]+)", line (\d+), in (\S+)')


def scan_crashes(d):
    """New tracebacks since the last scan -> d["crashes"][sig] = {count, times[], file, line, error, sample}."""
    found = []
    for path in glob.glob(os.path.join(HERE, "logs", "*.log")):
        if os.path.basename(path) == "healer.log":
            continue
        try:
            size = os.path.getsize(path)
            off = d["offsets"].get(path, size)       # first sight of a log: start at its end (old crashes are history)
            if off > size:
                off = 0                              # rotated
            with open(path, "rb") as f:
                f.seek(off)
                chunk = f.read(2 * 1024 * 1024).decode("utf-8", "replace").replace("\r\n", "\n")
            d["offsets"][path] = off + len(chunk.encode("utf-8")) if off + 2 * 1024 * 1024 < size else size
        except OSError:
            continue
        for m in TB.finditer(chunk):
            frames = [f for f in FRAME.findall(m.group(0)) if os.path.abspath(f[0]).lower().startswith(HERE.lower())]
            if not frames:
                continue
            fpath, line, func = frames[-1]
            err = m.group(1).strip()
            sig = "%s:%s:%s" % (os.path.relpath(fpath, HERE), line, err.split(":")[0])
            c = d["crashes"].setdefault(sig, {"count": 0, "times": [], "file": fpath, "line": int(line), "func": func})
            c["count"] += 1
            c["times"] = (c["times"] + [time.time()])[-10:]
            c["error"], c["sample"], c["log"] = err[:300], m.group(0)[-1800:], os.path.basename(path)
            found.append(sig)
    return found


def _qwen_patch(c):
    """Ask the local Qwen for one minimal find/replace fix. -> dict or None."""
    import motion_studio as ms                    # reuses its local-only Ollama call (cloud models refused)
    src = open(c["file"], encoding="utf-8").read().splitlines()
    lo, hi = max(0, c["line"] - 40), min(len(src), c["line"] + 25)
    excerpt = "\n".join("%d: %s" % (i + 1, src[i]) for i in range(lo, hi))
    sysmsg = ("You are a careful Python maintainer. Given a traceback and a code excerpt, propose ONE minimal fix. "
              "Reply ONLY with JSON {\"find\": exact lines copied from the excerpt WITHOUT the line-number prefixes, "
              "\"replace\": the fixed lines, \"reason\": one short sentence}. Keep indentation exact. Do not change "
              "behaviour beyond the bug. If you are not sure, reply {\"find\": \"\", \"replace\": \"\", \"reason\": \"unsure\"}.")
    user = "Traceback:\n%s\n\nFile %s, excerpt:\n%s" % (c["sample"], os.path.relpath(c["file"], HERE), excerpt)
    p = ms.llm_json(sysmsg, user, timeout=600)
    find, rep = str(p.get("find") or ""), str(p.get("replace") or "")
    whole = "\n".join(src)
    if not find.strip() or find == rep or whole.count(find) != 1:
        return None
    test = os.path.join(PATCHES, "_check.py")
    os.makedirs(PATCHES, exist_ok=True)
    open(test, "w", encoding="utf-8").write(whole.replace(find, rep, 1))
    try:
        py_compile.compile(test, doraise=True)
    except py_compile.PyCompileError:
        return None
    finally:
        try:
            os.remove(test)
        except OSError:
            pass
    return {"find": find, "replace": rep, "reason": str(p.get("reason") or "")[:200]}


def propose_patches(d, quiet=False):
    out = []
    for sig, c in d["crashes"].items():
        recent = [t for t in c.get("times", []) if time.time() - t < 6 * 3600]
        if len(recent) < 3 or c.get("proposed") or c.get("no_patch_until", 0) > time.time():
            continue
        rel = os.path.relpath(c["file"], HERE)
        if PROTECTED.search(rel) or not os.path.exists(c["file"]):
            c["proposed"] = "protected"
            tell("🩺 نفس العطل تكرر %d مرات بـ %s (ملف محمي، ما بلمسه):\n%s" % (len(recent), rel, c["error"][:200]), quiet)
            continue
        try:
            p = _qwen_patch(c)
        except Exception as e:
            p = None
            log("qwen patch failed for %s: %s" % (sig, e))
        if not p:
            c["no_patch_until"] = time.time() + 6 * 3600
            tell("🩺 عطل متكرر (%d مرات) بـ %s:%s\n%s\nQwen ما لقى تصليح أكيد، بدها نظرة منك أو من Claude." % (
                len(recent), rel, c["line"], c["error"][:200]), quiet)
            continue
        pid = hashlib.sha1((sig + p["find"]).encode("utf-8")).hexdigest()[:8]
        json.dump(dict(p, id=pid, sig=sig, file=c["file"], error=c["error"], created=_now(),
                       sha=hashlib.sha256(open(c["file"], "rb").read()).hexdigest()),
                  open(os.path.join(PATCHES, pid + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        c["proposed"] = pid
        tell("🩺 عطل متكرر (%d مرات) بـ %s:%s\n%s\n\nQwen جهّز تصليح (%s): %s\n- %s\n+ %s\n\nللتطبيق: python jarvis_healer.py apply %s" % (
            len(recent), rel, c["line"], c["error"][:160], pid, p["reason"], p["find"][:300], p["replace"][:300], pid), quiet)
        out.append(pid)
    return out


def apply_patch(pid):
    p = json.load(open(os.path.join(PATCHES, pid + ".json"), encoding="utf-8"))
    f = p["file"]
    if PROTECTED.search(os.path.relpath(f, HERE)):
        return "refused: protected file"
    if hashlib.sha256(open(f, "rb").read()).hexdigest() != p["sha"]:
        return "refused: %s changed since the proposal" % os.path.basename(f)
    src = open(f, encoding="utf-8").read()
    if src.count(p["find"]) != 1:
        return "refused: the code to replace is not there exactly once"
    os.makedirs(BACKUP, exist_ok=True)
    bak = os.path.join(BACKUP, "%s.%s.healer.bak" % (os.path.basename(f), time.strftime("%Y%m%d_%H%M%S")))
    shutil.copy2(f, bak)
    open(f, "w", encoding="utf-8").write(src.replace(p["find"], p["replace"], 1))
    try:
        py_compile.compile(f, doraise=True)
    except py_compile.PyCompileError as e:
        shutil.copy2(bak, f)
        return "rolled back (does not compile): %s" % str(e)[:200]
    os.replace(os.path.join(PATCHES, pid + ".json"), os.path.join(PATCHES, pid + ".applied.json"))
    log("patch %s applied to %s (backup %s)" % (pid, f, bak))
    return "applied to %s (backup %s). Restart the service that uses it." % (os.path.basename(f), os.path.basename(bak))


# ---------- dependencies: report only ----------

def deps_check(d):
    today = datetime.date.today().isoformat()
    if d.get("deps_day") == today:
        return None
    d["deps_day"] = today
    missing = sorted({re.sub(r"No module named '?([\w.]+)'?.*", r"\1", c["error"]) for c in d["crashes"].values()
                      if c.get("error", "").startswith("ModuleNotFoundError")})
    try:
        r = subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"), "-m", "pip", "list", "--outdated",
                            "--format=json"], capture_output=True, text=True, timeout=300, creationflags=NO_WINDOW)
        outdated = [x["name"] for x in json.loads(r.stdout or "[]")]
    except Exception:
        outdated = []
    d["deps"] = {"day": today, "missing": missing, "outdated": outdated[:40]}
    log("deps: missing=%s outdated=%d" % (missing, len(outdated)))
    return d["deps"]


# ---------- main loop ----------

def run_once(quiet=False):
    d = _load()
    rep = heal_services(d, quiet)
    new = scan_crashes(d)
    if new:
        log("new crashes: %s" % new)
    props = propose_patches(d, quiet)
    deps_check(d)
    d["last_run"] = _now()
    _save(d)
    return {"services": rep, "new_crashes": new, "patches": props, "deps": d.get("deps")}


def watch():
    others = [p for p in _procs("jarvis_healer.py") if p != os.getpid()]
    import psutil
    others = [p for p in others if "--watch" in " ".join(psutil.Process(p).cmdline())]
    if others:                                       # the task re-fires every 10 min: one healer only
        return
    log("healer started (pid %d)" % os.getpid())
    time.sleep(45)                                   # let the bot, HQ and MPT start after logon first
    while True:
        try:
            run_once()
        except Exception as e:
            log("loop error: %s" % e)
        time.sleep(60)


if __name__ == "__main__":
    try:
        __import__("env_check").require("Jarvis_Healer")   # logs which .env field is empty
    except Exception as _e:
        print("env_check failed:", _e)
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if a[:1] == ["--watch"]:
        watch()
    elif a[:1] == ["patches"]:
        for f in sorted(glob.glob(os.path.join(PATCHES, "*.json"))):
            p = json.load(open(f, encoding="utf-8"))
            print(os.path.basename(f), p.get("sig"), "|", p.get("reason"))
    elif a[:1] == ["apply"] and len(a) > 1:
        print(apply_patch(a[1]))
    elif a[:1] == ["reject"] and len(a) > 1:
        os.replace(os.path.join(PATCHES, a[1] + ".json"), os.path.join(PATCHES, a[1] + ".rejected.json"))
        print("rejected", a[1])
    else:
        print(json.dumps(run_once(quiet=True), ensure_ascii=False, indent=1))

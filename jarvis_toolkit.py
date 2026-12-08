"""
jarvis_toolkit.py - 15 tools for Jarvis: system, MoneyPrinterTurbo pipeline, media, SQLite memory, Telegram.

Every tool returns a dict: {"ok": bool, ...}. Errors never raise out of a tool.
Safety: destructive commands, file deletion and anything sent to Telegram need confirm=True
(Telegram also accepts dry_run=True to preview). No tool trades, pays or publishes publicly.

  python jarvis_toolkit.py selftest        run the safe checks (no messages, no renders)
  python jarvis_toolkit.py list            list the tools
"""
import datetime, glob, json, os, re, shutil, sqlite3, subprocess, sys, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
MPT_DIR = os.environ.get("MPT_DIR", r"C:\Users\yamen\Downloads\MoneyPrinterTurbo-main\MoneyPrinterTurbo-main")
MPT_API = os.environ.get("MPT_API", "http://127.0.0.1:8090/api/v1")      # config.toml listen_port (8080 = honeyport)
DB_PATH = os.path.join(HERE, "jarvis_toolkit.db")
SCAN_STATE = os.path.join(HERE, "logs", "mpt_scan_state.json")
RELEASES = os.path.join(HERE, "video", "releases")
ALLOWED_ROOTS = [HERE, MPT_DIR, os.path.join(os.path.expanduser("~"), "Desktop")]
NO_WINDOW = 0x08000000
DANGEROUS = re.compile(r"(?i)\b(remove-item|rm\s+-r|rmdir|del\s+/[sq]|format(-volume)?\s|diskpart|shutdown|restart-computer|"
                       r"stop-computer|reg\s+delete|bcdedit|cipher\s+/w|vssadmin|clear-recyclebin|set-mppreference|"
                       r"netsh\s+advfirewall|remove-netfirewallrule|invoke-webrequest.+\|\s*iex|iex\s*\()")


def ok(**kw):
    kw["ok"] = True
    return kw


def fail(msg, **kw):
    kw.update(ok=False, error=str(msg))
    return kw


def _inside(path):
    p = os.path.abspath(path).lower()
    return any(p == r.lower() or p.startswith(r.lower().rstrip("\\") + "\\") for r in ALLOWED_ROOTS)


# self-healing may patch project scripts, but never these (server, security, trading, secrets, rules, MPT keys)
PROTECTED = re.compile(r"(?i)(\\server\.ps1|\\jarvis_toolkit\.py|\\security_guard[^\\]*|\\honey_trap[^\\]*|\\(start|stop)_trap\.ps1|"
                       r"\\\.env|\\config\.json|\\config\.toml|\\gold_alert\.py|\\vega_[^\\]*\.py|\\trading212[^\\]*|"
                       r"\\agents\.json|\\claude\.md|\\\.gitignore|\\\.git\\|\.db$)")
BACKUPS = os.path.join(HERE, "logs", "selfheal_backups")


def _backup(path):
    if os.path.isfile(path):
        os.makedirs(BACKUPS, exist_ok=True)
        dst = os.path.join(BACKUPS, "%s.%s" % (os.path.basename(path), datetime.datetime.now().strftime("%Y%m%d_%H%M%S")))
        shutil.copy2(path, dst)
        return dst
    return None


# ---------------- 1-4 system & maintenance ----------------
def execute_command(command, timeout=60, confirm=False, shell="powershell"):
    """Tool 1. Run a PowerShell (default) or cmd command. Destructive patterns need confirm=True."""
    if not command or not str(command).strip():
        return fail("empty command")
    if DANGEROUS.search(command) and not confirm:
        return fail("blocked: looks destructive, call again with confirm=True after Yamen agrees", needs_confirm=True)
    argv = ["powershell", "-NoProfile", "-NonInteractive", "-Command", command] if shell == "powershell" else ["cmd", "/c", command]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=NO_WINDOW, cwd=HERE)
        return ok(code=r.returncode, stdout=r.stdout[-8000:], stderr=r.stderr[-4000:])
    except subprocess.TimeoutExpired:
        return fail("timeout after %ss" % timeout)
    except Exception as e:
        return fail(e)


def get_system_stats():
    """Tool 2. CPU, RAM, disk, battery via psutil."""
    try:
        import psutil
        d = psutil.disk_usage(os.path.splitdrive(HERE)[0] + "\\")
        bat = psutil.sensors_battery()
        return ok(cpu_percent=psutil.cpu_percent(interval=0.5), ram_percent=psutil.virtual_memory().percent,
                  ram_free_gb=round(psutil.virtual_memory().available / 1e9, 1), disk_percent=d.percent,
                  disk_free_gb=round(d.free / 1e9, 1), battery=bat.percent if bat else None,
                  charging=bat.power_plugged if bat else None)
    except Exception as e:
        return fail(e)


def manage_files(action, path, content=None, confirm=False):
    """Tool 3. action: read | write | append | exists | list | mkdir | delete (Recycle Bin, needs confirm=True).
    Only inside Jarvis, MoneyPrinterTurbo and the Desktop."""
    try:
        if not _inside(path):
            return fail("path outside the allowed folders: %s" % path)
        if action == "exists":
            return ok(exists=os.path.exists(path), is_dir=os.path.isdir(path))
        if action == "read":
            with open(path, encoding="utf-8", errors="replace") as f:
                return ok(content=f.read(200000))
        if action in ("write", "append", "delete") and PROTECTED.search(os.path.abspath(path)):
            return fail("protected file, Jarvis may not change it: %s" % path)
        if action in ("write", "append"):
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            bak = _backup(path)                     # every overwrite keeps a copy in logs/selfheal_backups
            with open(path, "w" if action == "write" else "a", encoding="utf-8") as f:
                f.write(content or "")
            return ok(path=path, bytes=os.path.getsize(path), backup=bak)
        if action == "list":
            return ok(items=sorted(os.listdir(path))[:500])
        if action == "mkdir":
            os.makedirs(path, exist_ok=True)
            return ok(path=path)
        if action == "delete":
            if not confirm:
                return fail("delete needs confirm=True after Yamen agrees", needs_confirm=True)
            method = "DeleteDirectory" if os.path.isdir(path) else "DeleteFile"
            r = execute_command("Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::%s('%s','OnlyErrorDialogs','SendToRecycleBin')"
                                % (method, path.replace("'", "''")), confirm=True)
            return ok(path=path, recycled=not os.path.exists(path)) if r["ok"] else r
        return fail("unknown action %s" % action)
    except Exception as e:
        return fail(e)


def git_auto_commit(repo_path=HERE, message=None, init=False):
    """Tool 4. git add -A + commit. init=True creates the repo first (with a .gitignore that keeps secrets out)."""
    try:
        if not os.path.isdir(os.path.join(repo_path, ".git")):
            if not init:
                return fail("not a git repo: %s (call with init=True to create one)" % repo_path)
            subprocess.run(["git", "init"], cwd=repo_path, capture_output=True, creationflags=NO_WINDOW)
            gi = os.path.join(repo_path, ".gitignore")
            if not os.path.exists(gi):
                with open(gi, "w", encoding="utf-8") as f:
                    f.write(".env\n*.db\nlogs/\nhistory/\nmemory_backups/\n__pycache__/\nvideo/\n*.mp4\nconfig.json\n")
        subprocess.run(["git", "add", "-A"], cwd=repo_path, capture_output=True, creationflags=NO_WINDOW)
        msg = message or "Jarvis auto backup %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        r = subprocess.run(["git", "commit", "-m", msg], cwd=repo_path, capture_output=True, text=True, creationflags=NO_WINDOW)
        if r.returncode != 0 and "nothing to commit" in (r.stdout + r.stderr):
            return ok(committed=False, note="nothing to commit")
        return ok(committed=r.returncode == 0, output=(r.stdout + r.stderr)[-2000:])
    except Exception as e:
        return fail(e)


# ---------------- 5-7 MoneyPrinterTurbo pipeline ----------------
ARABIC_VOICE = "ar-SA-HamedNeural-Male"
ENGLISH_VOICE = "en-US-AndrewMultilingualNeural-Male"   # account 2 (@cyber_chronos_ai): most natural English voice
_ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")


def clean_arabic(text):
    """Repair UTF-8 read as cp1252/latin-1 (e.g. 'Ù…Ø±Ø­Ø¨Ø§'), drop control/zero-width chars, NFC-normalise."""
    import unicodedata
    t = str(text or "")
    if not _ARABIC.search(t) and re.search(r"[ØÙÚÛ][\x80-\xbfŒ-™]", t):
        for enc in ("cp1252", "latin-1"):
            try:
                fixed = t.encode(enc).decode("utf-8")
                if _ARABIC.search(fixed):
                    t = fixed
                    break
            except UnicodeError:
                pass
    t = re.sub(r"[\u0000-\u0008\u000B\u000C\u000E-\u001F​‎‏‪-‮⁦-⁩﻿]", "", t)
    return unicodedata.normalize("NFC", t).strip()


MPT_STYLE_KEYS = ("video_clip_duration", "video_transition_mode", "font_size", "subtitle_position", "text_fore_color",
                  "stroke_width", "voice_rate", "bgm_type", "bgm_volume",
                  "subtitle_enabled")   # Motion Director may tune only these


def _mpt_post_task(payload):
    req = urllib.request.Request(MPT_API + "/videos", data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode("utf-8"))
    tid = (d.get("data") or {}).get("task_id")
    if tid:   # kept so the watcher can re-submit the same job if the render fails
        os.makedirs(MPT_JOBS, exist_ok=True)
        json.dump(payload, open(os.path.join(MPT_JOBS, tid + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    return ok(task_id=tid, response=d, payload=payload)


ENGLISH_FALLBACK_VOICES = ("en-US-AndrewMultilingualNeural", "en-US-ChristopherNeural", "en-US-GuyNeural")


def english_voice(offset=0):
    """The free edge-tts service drops requests now and then (30 s stream timeout / 'No audio'), and MPT then fails the
    whole render. Probe a short line first (with back-off) and take the first voice that answers. -> MPT voice name."""
    import time as _t
    py = MPT_VENV_PY if os.path.exists(MPT_VENV_PY) else sys.executable
    out = os.path.join(HERE, "logs", "tts_probe.mp3")
    for wait in (0, 15, 45):
        _t.sleep(wait)
        for v in ENGLISH_FALLBACK_VOICES[offset % 3:] + ENGLISH_FALLBACK_VOICES[:offset % 3]:   # retry n -> next voice first
            try:
                r = subprocess.run([py, "-m", "edge_tts", "--voice", v, "--text", "Signal check, the grid is listening.",
                                    "--write-media", out], capture_output=True, timeout=40, creationflags=NO_WINDOW)
                if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 2000:
                    return v + "-Male"
            except Exception:
                pass
    return ENGLISH_VOICE


def _mpt_english_task(script, keywords, subject, aspect, source, style, _retry, attempt=1):
    """English reel (account 2): English voice + English subtitles. Arabic letters are dropped from the spoken text."""
    import unicodedata
    script = unicodedata.normalize("NFC", re.sub(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", "", str(script or "")))
    script = re.sub(r"[ \t]{2,}", " ", script).strip()
    # edge-tts returns NO audio for "@" or "name.tld"-like handles: speak them ("@cybe.rch" -> "cybe dot R C H")
    script = re.sub(r"(?:@|\b(?=cybe\.rch\b))([A-Za-z0-9_]+)\.([A-Za-z]{2,4})\b",
                    lambda m: "%s dot %s" % (m.group(1).replace("_", " "), " ".join(m.group(2).upper())), script)
    script = re.sub(r"@([A-Za-z0-9_]+)", lambda m: m.group(1).replace("_", " "), script).replace("@", " at ")
    if len(re.findall(r"[A-Za-z]+", script)) < 12:
        return fail("video_script must be English text (got: %r...)" % script[:60])
    terms = keywords if isinstance(keywords, list) else [k.strip() for k in str(keywords or "").split(",") if k.strip()]
    payload = {"video_subject": re.sub(r"[^\x20-\x7E]", "", str(subject or "")).strip() or script[:60], "video_script": script,
               "video_terms": terms, "video_aspect": aspect, "voice_name": english_voice(attempt - 1),
               "video_source": source if source in ("pixabay", "pexels") else "pixabay", "video_language": "en",
               "video_count": 1, "subtitle_enabled": True, "subtitle_position": "bottom",
               "font_size": 60, "text_fore_color": "#FFFFFF", "stroke_color": "#000000", "stroke_width": 1.5}
    payload.update({k: v for k, v in (style or {}).items() if k in MPT_STYLE_KEYS and v is not None})
    # same 45-60 s for every fallback voice: Andrew ~2.5 words/s at 0.95, Christopher only ~1.6 (115 words -> 73 s)
    pace = {"Christopher": 1.35, "Guy": 1.15}
    for k, rate in pace.items():
        if k in payload["voice_name"]:
            payload["voice_rate"] = rate
    try:
        return _mpt_post_task(payload)
    except urllib.error.URLError as e:
        if not _retry and mpt_ensure_api().get("ok"):
            return _mpt_english_task(script, keywords, subject, aspect, source, style, True)
        return fail("MoneyPrinterTurbo API not reachable at %s (%s)" % (MPT_API, e.reason), payload=payload)
    except Exception as e:
        return fail(e, payload=payload)


def mpt_create_task(script, keywords=None, voice=ARABIC_VOICE, subject=None, aspect="9:16", source="pixabay", _retry=False,
                    style=None, lang="ar", attempt=1):
    """Tool 5. Start a MoneyPrinterTurbo video job (API port 8090). Always Arabic voice + subtitles; script must be clean Arabic.
    A script with [character]: lines (2+) is a multi-voice dialogue and goes to mpt_dialogue_task instead."""
    import dialogue_synth
    if lang == "en" or voice == ENGLISH_VOICE:            # account 2: English reel
        return _mpt_english_task(script, keywords, subject, aspect, source, style, _retry, attempt)
    if dialogue_synth.is_dialogue(script):
        return mpt_dialogue_task(script, keywords, subject, aspect, source)
    script = clean_arabic(script)
    letters = [c for c in script if c.isalpha()]
    if not letters or sum(1 for c in letters if _ARABIC.match(c)) / len(letters) < 0.6:
        return fail("video_script must be clean Arabic text (got: %r...)" % script[:60])
    # spoken text: Arabic only - drop Latin words so the Arabic voice never spells English
    script = re.sub(r"[ \t]{2,}", " ", re.sub(r"[A-Za-z][A-Za-z0-9'\-]*", "", script)).strip()
    if voice not in ("ar-SA-HamedNeural-Male", "ar-SY-AmanyNeural-Female", "ar-SA-HamedNeural", "ar-SY-AmanyNeural"):
        voice = ARABIC_VOICE
    if source not in ("pixabay", "pexels"):
        source = "pixabay"                       # free stock media only
    terms = keywords if isinstance(keywords, list) else [k.strip() for k in str(keywords or "").split(",") if k.strip()]
    payload = {"video_subject": clean_arabic(subject) or script[:60], "video_script": script, "video_terms": terms,
               "video_aspect": aspect, "voice_name": voice, "video_source": source, "video_language": "ar",
               "video_count": 1, "subtitle_enabled": True, "subtitle_position": "bottom",
               "font_size": 60, "text_fore_color": "#FFFFFF", "stroke_color": "#000000", "stroke_width": 1.5}
    payload.update({k: v for k, v in (style or {}).items() if k in MPT_STYLE_KEYS and v is not None})
    try:
        req = urllib.request.Request(MPT_API + "/videos", data=json.dumps(payload).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode("utf-8"))
        tid = (d.get("data") or {}).get("task_id")
        if tid:   # kept so the watcher can re-submit the same job if the render fails
            os.makedirs(MPT_JOBS, exist_ok=True)
            json.dump(payload, open(os.path.join(MPT_JOBS, tid + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
        return ok(task_id=tid, response=d, payload=payload)
    except urllib.error.URLError as e:
        if not _retry:                               # fixer: bring the API up in its venv, then try once more
            fix = mpt_ensure_api()
            if fix.get("ok"):
                return mpt_create_task(script, keywords, voice, subject, aspect, source, _retry=True, style=style)
        return fail("MoneyPrinterTurbo API not reachable at %s (%s). Start it: %s\\venv\\Scripts\\python.exe main.py"
                    % (MPT_API, e.reason, MPT_DIR), payload=payload)
    except Exception as e:
        return fail(e, payload=payload)


MPT_JOBS = os.path.join(HERE, "logs", "mpt_jobs")


def mpt_dialogue_task(script, keywords=None, subject=None, aspect="9:16", source="pixabay"):
    """Multi-voice dialogue video: every [character] line gets its own edge-tts voice (dialogue_synth.py), turns are
    merged with pauses into one audio + exact SRT, then MoneyPrinterTurbo renders it with that audio
    (mpt_dialogue_runner.py, MPT venv, no MPT file changed). Same task_id/watcher/Telegram flow as tool 5."""
    import dialogue_synth
    turns = dialogue_synth.parse(clean_arabic(script))
    for t in turns:     # spoken text: Arabic only, like tool 5
        t["text"] = re.sub(r"[ \t]{2,}", " ", re.sub(r"[A-Za-z][A-Za-z0-9'\-]*", "", t["text"])).strip()
    turns = [t for t in turns if t["text"]]
    if len(turns) < 2:
        return fail("dialogue needs at least 2 lines like  [kid]: نص عربي")
    clean = "\n".join("[%s]: %s" % (t["tag"], t["text"]) for t in turns)
    tid = str(uuid.uuid4())
    out = os.path.join(HERE, "logs", "dialogue", tid)
    _activity("Dialogue: voicing %d lines..." % len(turns), tid)
    d = dialogue_synth.build(clean, out)
    if not d.get("ok"):
        return fail("dialogue audio failed: %s" % d.get("error"))
    if source not in ("pixabay", "pexels"):
        source = "pixabay"
    terms = keywords if isinstance(keywords, list) else [k.strip() for k in str(keywords or "").split(",") if k.strip()]
    payload = {"video_subject": clean_arabic(subject) or d["text"][:60], "video_script": d["text"], "video_terms": terms,
               "video_aspect": aspect, "voice_name": ARABIC_VOICE, "video_source": source, "video_language": "ar",
               "video_count": 1, "subtitle_enabled": True, "subtitle_position": "bottom",
               "font_size": 60, "text_fore_color": "#FFFFFF", "stroke_color": "#000000", "stroke_width": 1.5}
    os.makedirs(MPT_JOBS, exist_ok=True)
    json.dump(dict(payload, dialogue_script=clean), open(os.path.join(MPT_JOBS, tid + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    job = os.path.join(out, "job.json")
    json.dump({"task_id": tid, "params": payload, "audio": d["audio"], "subtitles": d["subtitles"]},
              open(job, "w", encoding="utf-8"), ensure_ascii=False)
    py = MPT_VENV_PY if os.path.exists(MPT_VENV_PY) else sys.executable
    log = open(os.path.join(out, "render.log"), "w", encoding="utf-8")
    subprocess.Popen([py, os.path.join(HERE, "mpt_dialogue_runner.py"), job], cwd=MPT_DIR, stdout=log, stderr=subprocess.STDOUT,
                     creationflags=NO_WINDOW | 0x00000008)          # DETACHED_PROCESS: render outlives this call
    _activity("Dialogue audio ready (%.0fs, %d voices) - rendering" % (d["duration"], len({t["char"] for t in turns})), tid)
    return ok(task_id=tid, mode="dialogue", duration=d["duration"],
              voices=[{"tag": t["tag"], "voice": t["voice"], "start": t["start"], "end": t["end"]} for t in d["turns"]],
              audio=d["audio"], payload=payload)


def _activity(msg, task=None):
    """Show a step in Jarvis' Live Activity strip (server /api/activity, loopback only)."""
    try:
        body = {"m": msg}
        if task:
            body["task"] = task
        req = urllib.request.Request("http://127.0.0.1:8770/api/activity", data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "X-Jarvis": "1"})
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass


def _mpt_task(tid):
    local = os.path.join(MPT_DIR, "storage", "tasks", tid, "jarvis_state.json")      # dialogue renders (own process)
    if os.path.exists(local):
        try:
            return json.load(open(local, encoding="utf-8"))
        except ValueError:
            return {"state": 4, "progress": 0}                                     # being written right now
    with urllib.request.urlopen(MPT_API + "/tasks/" + tid, timeout=15) as r:
        return (json.loads(r.read().decode("utf-8")).get("data") or {})


MPT_VENV_PY = os.path.join(MPT_DIR, "venv", "Scripts", "python.exe")


def mpt_rendering(window=600):
    """True while a render runs: an MPT task folder without a final video that started or changed in the last `window` s,
    or stock clips still downloading into storage/cache_videos (that phase writes nothing into the task folder, and a
    health-check restart there used to kill the render)."""
    import glob, time
    root = os.path.join(MPT_DIR, "storage", "tasks")
    try:
        for d in sorted(glob.glob(os.path.join(root, "*")), key=os.path.getmtime, reverse=True)[:3]:
            if glob.glob(os.path.join(d, "final-*.mp4")):
                continue
            newest = max([os.path.getmtime(d)] + [os.path.getmtime(f) for f in glob.glob(os.path.join(d, "*"))])
            if time.time() - newest < window:
                return True
        cache = glob.glob(os.path.join(MPT_DIR, "storage", "cache_videos", "*"))
        if cache and time.time() - max(os.path.getmtime(f) for f in cache) < 120:
            return True
    except Exception:
        pass
    return False


def mpt_ensure_api(restart=False):
    """Fixer: the MPT API (port 8090) must answer AND run on MoneyPrinterTurbo's own venv.
    Wrong Python (e.g. the global Python313 - renders die at 40%) or no answer -> restart it in the venv."""
    import time
    actions = []
    try:
        import psutil
        procs = []
        for c in psutil.net_connections(kind="tcp"):
            if c.laddr and c.laddr.port == 8090 and c.status == psutil.CONN_LISTEN and c.pid:
                procs.append(psutil.Process(c.pid))
        # on Windows venv\Scripts\python.exe is a launcher that runs the base Python as a child, so judge by the
        # command line (child keeps the venv path) or the parent, not by exe()
        exe = ""
        right_py = False
        if procs:
            p0 = procs[0]
            cmd0 = (p0.cmdline() or [""])[0]
            parent = p0.parent()
            exe = cmd0 or p0.exe()
            right_py = os.path.normcase(cmd0) == os.path.normcase(MPT_VENV_PY) or \
                (parent is not None and os.path.normcase(parent.exe()) == os.path.normcase(MPT_VENV_PY))
        healthy = False
        try:
            urllib.request.urlopen(MPT_API.rsplit("/api", 1)[0] + "/docs", timeout=15)
            healthy = True
        except Exception:
            pass
        if procs and right_py and not restart and not healthy and mpt_rendering():
            return ok(status="busy rendering", exe=exe)     # slow answer while rendering: never kill a running render
        if procs and healthy and right_py and not restart:
            return ok(status="healthy", exe=exe)
        for p in procs:
            actions.append("stopped pid %d (%s)" % (p.pid, os.path.basename(p.exe())))
            p.kill()
        subprocess.Popen([MPT_VENV_PY, "main.py"], cwd=MPT_DIR, creationflags=0x08000000)
        actions.append("started main.py with venv python")
        for _ in range(30):
            time.sleep(2)
            try:
                urllib.request.urlopen(MPT_API.rsplit("/api", 1)[0] + "/docs", timeout=3)
                _activity("Fixer: MoneyPrinterTurbo API restarted in its venv")
                return ok(status="restarted", reason="wrong python: %s" % exe if procs and not right_py else "not answering",
                          actions=actions)
            except Exception:
                pass
        return fail("MPT API did not come up after restart", actions=actions)
    except Exception as e:
        return fail(e, actions=actions)


def mpt_cleanup(hours=48, dry_run=False):
    """Storage sweep: failed task folders (no final-*.mp4) and stock-clip cache older than `hours`
    go to the Recycle Bin (recoverable). Finished videos are never touched."""
    import time
    cutoff = time.time() - float(hours) * 3600
    victims = []
    for d in glob.glob(os.path.join(MPT_DIR, "storage", "tasks", "*")):
        if os.path.isdir(d) and os.path.getmtime(d) < cutoff and not glob.glob(os.path.join(d, "final-*.mp4")):
            victims.append(d)
    for f in glob.glob(os.path.join(MPT_DIR, "storage", "cache_videos", "*")):
        if os.path.isfile(f) and os.path.getmtime(f) < cutoff:
            victims.append(f)

    def size(p):
        if os.path.isfile(p):
            return os.path.getsize(p)
        return sum(os.path.getsize(os.path.join(r, n)) for r, _, fs in os.walk(p) for n in fs)
    mb = round(sum(size(v) for v in victims) / 1e6, 1)
    if dry_run or not victims:
        return ok(would_recycle=len(victims), mb=mb, items=[os.path.basename(v) for v in victims[:20]])
    lst = os.path.join(HERE, "logs", "sweep_list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        f.write("\n".join(victims))
    r = execute_command("Add-Type -AssemblyName Microsoft.VisualBasic; Get-Content -LiteralPath '%s' -Encoding UTF8 | ForEach-Object { "
                        "if (Test-Path -LiteralPath $_ -PathType Container) { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($_,'OnlyErrorDialogs','SendToRecycleBin') } "
                        "else { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($_,'OnlyErrorDialogs','SendToRecycleBin') } }" % lst,
                        timeout=600, confirm=True)
    left = sum(1 for v in victims if os.path.exists(v))
    return ok(recycled=len(victims) - left, mb=mb, failed=left, note=r.get("stderr", "")[:300])


def mpt_watch_and_forward(task_id, title="", attempt=1, timeout_min=40):
    """Watch a MoneyPrinterTurbo render; when done send the MP4 to Yamen's Telegram (his standing order).
    A failed or stuck render is re-submitted with the same payload, max 3 attempts, then a failure alert."""
    import time
    _activity("Render started (attempt %d/3)" % attempt, task_id)
    last_step, start, state = -1, time.time(), None
    while time.time() - start < timeout_min * 60:
        time.sleep(10)
        try:
            d = _mpt_task(task_id)
        except Exception as e:
            _activity("MPT API not answering: %s" % str(e)[:60])
            mpt_ensure_api()                         # fixer: restart it in the venv if it is down
            continue
        state, prog = d.get("state"), int(d.get("progress") or 0)
        if prog // 20 != last_step and state == 4:
            last_step = prog // 20
            _activity("FFmpeg rendering... %d%%" % prog, task_id)
        if state in (1, -1):
            break
    files = sorted(glob.glob(os.path.join(MPT_DIR, "storage", "tasks", task_id, "final-*.mp4")))
    if state == 1 and files:
        video = files[0]
        if os.path.getsize(video) > 49e6:
            _activity("Compressing for Telegram...")
            small = video[:-4] + "_tg.mp4"
            if ffmpeg_compress_for_tiktok(video, small).get("ok"):
                video = small
        _activity("Sending to Telegram...")
        payload = {}
        p = os.path.join(MPT_JOBS, task_id + ".json")
        if os.path.exists(p):
            payload = json.load(open(p, encoding="utf-8"))
        cap = "🎬 فيديو جاهز من جارفيس%s\n(للمراجعة فقط، ما انتشر)" % ((": " + title) if title else "")
        qid = yt_queue_add(files[0], title or payload.get("video_subject", ""), payload.get("video_script", ""),
                           payload.get("video_terms", []))
        sent = telegram_send_video(video, cap, confirm=True, publish_id=qid)
        save_video_record(title or payload.get("video_subject", task_id), payload.get("video_script", ""),
                          payload.get("video_terms", []), files[0], "sent" if sent.get("sent") else "rendered")
        _activity("Sent to Telegram ✓" if sent.get("sent") else "Telegram send failed: %s" % sent.get("error", sent.get("response", ""))[:80])
        return ok(video=files[0], telegram=sent)
    reason = "failed" if state == -1 else "timed out"
    fix = mpt_ensure_api()                           # fixer: wrong Python / dead API is the usual cause
    if fix.get("status") == "restarted":
        _activity("Fixer: %s" % fix.get("reason", "API restarted"))
    if attempt < 3:
        p = os.path.join(MPT_JOBS, task_id + ".json")
        if os.path.exists(p):
            _activity("Render %s - self-heal retry %d/3" % (reason, attempt + 1))
            payload = json.load(open(p, encoding="utf-8"))
            r = mpt_create_task(payload.get("dialogue_script") or payload.get("video_script", ""), payload.get("video_terms"), payload.get("voice_name"),
                                payload.get("video_subject"), payload.get("video_aspect", "9:16"), payload.get("video_source", "pixabay"))
            if r.get("ok") and r.get("task_id"):
                return mpt_watch_and_forward(r["task_id"], title, attempt + 1, timeout_min)
    _activity("Render %s after %d attempts" % (reason, attempt))
    telegram_send_alert("❌ رندر الفيديو%s %s بعد %d محاولات. شوف MoneyPrinterTurbo على localhost:8501." %
                        ((" (" + title + ")") if title else "", "فشل" if reason == "failed" else "علق", attempt), confirm=True)
    return fail("render %s after %d attempts" % (reason, attempt))


def mpt_scan_storage(only_new=False):
    """Tool 6. Rendered final-*.mp4 in storage/tasks (newest first); new_count = not seen by an earlier scan."""
    try:
        files = sorted(glob.glob(os.path.join(MPT_DIR, "storage", "tasks", "*", "final-*.mp4")), key=os.path.getmtime)
        seen = set()
        if os.path.exists(SCAN_STATE):
            seen = set(json.load(open(SCAN_STATE, encoding="utf-8")).get("seen", []))
        new = [f for f in files if f not in seen]
        os.makedirs(os.path.dirname(SCAN_STATE), exist_ok=True)
        json.dump({"seen": files, "at": datetime.datetime.now().isoformat()}, open(SCAN_STATE, "w", encoding="utf-8"))
        out = list(reversed(new if only_new else files))[:30]
        return ok(total=len(files), new_count=len(new), videos=[{"path": f, "mb": round(os.path.getsize(f) / 1e6, 1), "new": f in new,
                  "time": datetime.datetime.fromtimestamp(os.path.getmtime(f)).strftime("%Y-%m-%d %H:%M")} for f in out])
    except Exception as e:
        return fail(e)


def _slug(t):
    t = re.sub(r"[\\/:*?\"<>|]+", "", str(t or "video")).strip()
    return re.sub(r"\s+", "_", t)[:80] or "video"


def organize_video_output(video_path, dest_folder=None, title=None, move=False):
    """Tool 7. Copy (or move) a finished video into video/releases/YYYY-MM/<date>_<title>.mp4."""
    try:
        if not os.path.isfile(video_path):
            return fail("no such file: %s" % video_path)
        dest = dest_folder or os.path.join(RELEASES, datetime.date.today().strftime("%Y-%m"))
        os.makedirs(dest, exist_ok=True)
        target = os.path.join(dest, "%s_%s.mp4" % (datetime.date.today().isoformat(), _slug(title)))
        n = 2
        while os.path.exists(target):
            target = target[:-4].rstrip("0123456789").rstrip("_") + "_%d.mp4" % n
            n += 1
        (shutil.move if move else shutil.copy2)(video_path, target)
        return ok(path=target)
    except Exception as e:
        return fail(e)


# ---------------- 8-10 audio & media ----------------
def generate_voiceover_edge(text, output_path, voice="ar-SY-AmanyNeural", rate="+0%"):
    """Tool 8. Arabic (or any) voiceover with edge-tts -> mp3."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        r = subprocess.run(["edge-tts", "--voice", voice, "--rate", rate, "--text", text, "--write-media", output_path],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, creationflags=NO_WINDOW)
        if r.returncode != 0 or not os.path.exists(output_path):
            return fail("edge-tts failed: " + (r.stderr or r.stdout)[-500:])
        return ok(path=output_path, bytes=os.path.getsize(output_path))
    except Exception as e:
        return fail(e)


def _ffmpeg(args, timeout=1800):
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW)
    return r.returncode, r.stderr[-1500:]


def ffmpeg_compress_for_tiktok(input_path, output_path):
    """Tool 9. Re-encode to exactly 1080x1920 (9:16), padded, H.264/AAC, 30 fps, faststart."""
    try:
        vf = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps=30"
        code, err = _ffmpeg(["-i", input_path, "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", output_path])
        if code != 0:
            return fail("ffmpeg: " + err)
        return ok(path=output_path, mb=round(os.path.getsize(output_path) / 1e6, 1))
    except Exception as e:
        return fail(e)


def ffmpeg_extract_cover_image(video_path, output_path, timestamp="00:00:01"):
    """Tool 10. One frame as JPG cover."""
    try:
        code, err = _ffmpeg(["-ss", str(timestamp), "-i", video_path, "-frames:v", "1", "-q:v", "2", output_path], 120)
        if code != 0 or not os.path.exists(output_path):
            return fail("ffmpeg: " + err)
        return ok(path=output_path)
    except Exception as e:
        return fail(e)


# ---------------- 11-13 SQLite memory ----------------
def _db():
    return sqlite3.connect(DB_PATH)


def init_db():
    """Tool 11. Create tables videos, scripts, reminders (safe to call again)."""
    try:
        with _db() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS videos (id INTEGER PRIMARY KEY, title TEXT, script TEXT, keywords TEXT,
                file_path TEXT, status TEXT, created TEXT, UNIQUE(title, file_path));
            CREATE TABLE IF NOT EXISTS scripts (id INTEGER PRIMARY KEY, topic TEXT, text TEXT, used INTEGER DEFAULT 0, created TEXT);
            CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY, text TEXT, due TEXT, done INTEGER DEFAULT 0, created TEXT);
            CREATE INDEX IF NOT EXISTS idx_videos_title ON videos(title);""")
        return ok(path=DB_PATH)
    except Exception as e:
        return fail(e)


def save_video_record(title, script="", keywords="", file_path="", status="done"):
    """Tool 12. Log a video; reports duplicate=True if the same title was made before."""
    try:
        init_db()
        kw = ",".join(keywords) if isinstance(keywords, list) else str(keywords or "")
        with _db() as c:
            dup = c.execute("SELECT COUNT(*) FROM videos WHERE lower(title)=lower(?)", (title,)).fetchone()[0] > 0
            c.execute("INSERT OR IGNORE INTO videos(title,script,keywords,file_path,status,created) VALUES(?,?,?,?,?,?)",
                      (title, script, kw, file_path, status, datetime.datetime.now().isoformat(timespec="seconds")))
        return ok(duplicate=dup)
    except Exception as e:
        return fail(e)


def query_memory(search_term, limit=20):
    """Tool 13. Search videos, scripts, reminders and Jarvis memory.md."""
    try:
        init_db()
        like = "%" + search_term + "%"
        with _db() as c:
            vids = [dict(zip(("title", "keywords", "file_path", "status", "created"), r)) for r in c.execute(
                "SELECT title,keywords,file_path,status,created FROM videos WHERE title LIKE ? OR script LIKE ? OR keywords LIKE ? "
                "ORDER BY created DESC LIMIT ?", (like, like, like, limit))]
            scripts = [dict(zip(("topic", "created"), r)) for r in c.execute(
                "SELECT topic,created FROM scripts WHERE topic LIKE ? OR text LIKE ? LIMIT ?", (like, like, limit))]
        mem = []
        mp = os.path.join(HERE, "memory.md")
        if os.path.exists(mp):
            mem = [l.strip() for l in open(mp, encoding="utf-8", errors="replace") if search_term.lower() in l.lower()][:limit]
        return ok(videos=vids, scripts=scripts, memory=mem)
    except Exception as e:
        return fail(e)


# ---------------- 14-15 Telegram (to Yamen only) ----------------
def _tg():
    import gold_alert
    return gold_alert.TELEGRAM_TOKEN.strip(), str(gold_alert.TELEGRAM_CHAT_ID).strip()


def telegram_send_alert(message, confirm=False, dry_run=False):
    """Tool 14. Text to Yamen's Telegram. Needs confirm=True (CLAUDE.md: show the text first); dry_run previews."""
    if dry_run or not confirm:
        return ok(sent=False, preview=message, note="not sent: needs confirm=True" if not dry_run else "dry run")
    try:
        import gold_alert
        return ok(sent=bool(gold_alert.send_telegram(message)))
    except Exception as e:
        return fail(e)


def telegram_send_video(video_path, caption="", confirm=False, dry_run=False, publish_id=None, keyboard=None):
    """Tool 15. Send a video (max 50 MB) to Yamen's Telegram for preview. publish_id adds the buttons
    [🚀 انشر الآن على يوتيوب] [❌ تجاهل] (handled by jarvis_telegram.py; publishing happens only on his tap)."""
    try:
        if not os.path.isfile(video_path):
            return fail("no such file: %s" % video_path)
        mb = os.path.getsize(video_path) / 1e6
        if mb > 50:
            return fail("video is %.1f MB, Telegram bots allow 50 MB - compress it first (tool 9)" % mb)
        if dry_run or not confirm:
            return ok(sent=False, preview={"file": video_path, "mb": round(mb, 1), "caption": caption})
        token, chat = _tg()
        boundary = uuid.uuid4().hex
        parts = []
        fields = [("chat_id", chat), ("caption", caption[:1000]), ("supports_streaming", "true")]
        if keyboard:        # custom buttons (publish_manager: GTA / main / both / cancel)
            fields.append(("reply_markup", json.dumps(keyboard, ensure_ascii=False)))
        elif publish_id:    # handled by jarvis_telegram.on_callback -> publish_*.py (only on Yamen's tap)
            fields.append(("reply_markup", json.dumps({"inline_keyboard": [
                [{"text": "🚀 YouTube", "callback_data": "pub:yt:" + publish_id},
                 {"text": "📸 Instagram", "callback_data": "pub:ig:" + publish_id},
                 {"text": "🎵 TikTok", "callback_data": "pub:tt:" + publish_id}],
                [{"text": "🌐 الكل", "callback_data": "pub:all:" + publish_id},
                 {"text": "❌ تجاهل", "callback_data": "pub:skip:" + publish_id}]]}, ensure_ascii=False)))
        for k, v in fields:
            parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode("utf-8"))
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"video\"; filename=\"%s\"\r\nContent-Type: video/mp4\r\n\r\n"
                      % (boundary, os.path.basename(video_path))).encode("utf-8"))
        body = b"".join(parts) + open(video_path, "rb").read() + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
        import time, urllib.error
        for attempt in range(4):                 # Telegram 502 / timeouts come and go: retry 3, 10, 30 s
            req = urllib.request.Request("https://api.telegram.org/bot%s/sendVideo" % token, data=body, method="POST",
                                         headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    d = json.loads(r.read().decode("utf-8"))
                return ok(sent=bool(d.get("ok")), response=d.get("description", ""))
            except urllib.error.HTTPError as e:
                if (e.code < 500 and e.code != 429) or attempt == 3:
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == 3:
                    raise
            time.sleep((3, 10, 30)[attempt])
    except Exception as e:
        return fail(e)


# ---------------- YouTube Shorts (only after Yamen taps 🚀 in Telegram) ----------------
YT_QUEUE = os.path.join(HERE, "logs", "yt_queue.json")
YT_SECRET = os.path.join(HERE, "youtube_client_secret.json")     # OAuth "Desktop app" client from Google Cloud
YT_TOKEN = os.path.join(HERE, "youtube_token.json")


def yt_queue_add(video_path, title, script, keywords):
    q = json.load(open(YT_QUEUE, encoding="utf-8")) if os.path.exists(YT_QUEUE) else {}
    qid = uuid.uuid4().hex[:10]
    q[qid] = {"path": video_path, "title": title, "script": script, "keywords": keywords, "status": "waiting",
              "at": datetime.datetime.now().isoformat(timespec="seconds")}
    json.dump(q, open(YT_QUEUE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return qid


def _yt_meta(item):
    title = clean_arabic(item.get("title") or "") or (clean_arabic(item.get("script") or "").split("؟")[0][:60])
    tags = [t for t in (item.get("keywords") or []) if t][:10] + ["Shorts", "عربي", "هل_تعلم"]
    desc = "%s\n\n%s\n\n#Shorts %s" % (title, clean_arabic(item.get("script") or "")[:4000],
                                      " ".join("#" + re.sub(r"\s+", "_", t) for t in tags[:6]))
    return (title[:95] + " #Shorts")[:100], desc[:4900], tags


def youtube_publish(queue_id, privacy=None):
    """Kept for compatibility: publishing now lives in publish_youtube.py (called from the Telegram buttons)."""
    import publish_youtube
    return publish_youtube.publish(queue_id)


def yt_skip(queue_id):
    q = json.load(open(YT_QUEUE, encoding="utf-8")) if os.path.exists(YT_QUEUE) else {}
    if queue_id in q:
        q[queue_id]["status"] = "skipped"
        json.dump(q, open(YT_QUEUE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return ok()


# ---------------- daily briefing 08:30 (scheduled task Jarvis_Daily_Briefing) ----------------
def daily_briefing(send=True):
    """Morning Telegram: TTWO position + P/L + latest catalyst, system health, storage; then the 48 h storage sweep."""
    lines = ["☀️ صباح الخير يامن - تقرير جارفيس %s" % datetime.datetime.now().strftime("%d.%m.%Y")]
    try:
        t = json.load(open(os.path.join(HERE, "logs", "trading_status.json"), encoding="utf-8"))
        lines.append("\n📈 المحفظة (آخر تحديث %s):" % t.get("updated", "?"))
        for p in t.get("positions", []):
            lines.append("• %s: %.4f سهم، السعر %.2f، الربح/الخسارة %+.2f € (%+.1f%%)"
                         % (p["symbol"], p["quantity"], p["price"], p["pnl"], p["pnl_pct"]))
            r = (t.get("research") or {}).get(p["symbol"]) or {}
            if r.get("news"):
                lines.append("  آخر خبر: %s" % r["news"][0][:140])
        rules = t.get("rules") or {}
        if rules:
            lines.append("  قاعدتك: حد الخسارة %s €، هدف الربح %s €" % (rules.get("loss", ["?"])[-1], rules.get("profit", ["?"])[-1]))
    except Exception as e:
        lines.append("\n📈 المحفظة: ما قدرت اقرا البيانات (%s)" % str(e)[:60])
    s = get_system_stats()
    if s.get("ok"):
        lines.append("\n🖥 الجهاز: CPU %s%%، رام %s%%، فاضي على الديسك %s GB" % (s["cpu_percent"], s["ram_percent"], s["disk_free_gb"]))
    api = mpt_ensure_api()
    lines.append("🎬 MoneyPrinterTurbo: %s" % ("شغّال ✓" if api.get("status") == "healthy" else
                                              "انصلح وانشغّل من جديد ✓" if api.get("ok") else "مش شغّال ✗"))
    sweep = mpt_cleanup(48)
    if sweep.get("ok"):
        lines.append("🧹 تنظيف: %s ملف/مجلد قديم (%s MB) راحوا على سلة المحذوفات" % (sweep.get("recycled", 0), sweep.get("mb", 0)))
    vids = mpt_scan_storage().get("total", 0)
    lines.append("📼 فيديوهات جاهزة بـ MoneyPrinterTurbo: %s" % vids)
    text = "\n".join(lines)
    if not send:
        return ok(sent=False, preview=text)
    return ok(sent=telegram_send_alert(text, confirm=True).get("sent"), preview=text)


TOOLS = {f.__name__: f for f in (execute_command, get_system_stats, manage_files, git_auto_commit, mpt_create_task,
                                  mpt_scan_storage, mpt_watch_and_forward, organize_video_output, generate_voiceover_edge, ffmpeg_compress_for_tiktok,
                                  ffmpeg_extract_cover_image, init_db, save_video_record, query_memory,
                                  telegram_send_alert, telegram_send_video, mpt_ensure_api, mpt_cleanup, daily_briefing)}


def selftest():
    """Safe checks only: nothing is sent, published, deleted or committed."""
    tmp = os.path.join(HERE, "logs", "toolkit_selftest")
    os.makedirs(tmp, exist_ok=True)
    res = {}
    res["1 execute_command"] = execute_command("$PSVersionTable.PSVersion.ToString()", 30)
    res["1b blocks rm"] = execute_command("Remove-Item C:\\x -Recurse")
    res["2 get_system_stats"] = get_system_stats()
    res["3 manage_files"] = manage_files("write", os.path.join(tmp, "t.txt"), "hello")
    res["3b outside blocked"] = manage_files("read", r"C:\Windows\win.ini")
    res["4 git_auto_commit"] = git_auto_commit(HERE)                       # expected: not a repo (no init)
    res["5 mpt_create_task"] = {"ok": True, "skipped": "would start a paid render; API check only"}
    try:
        urllib.request.urlopen(MPT_API.rsplit("/api", 1)[0] + "/docs", timeout=5)
        res["5 mpt_create_task"]["api"] = "up"
    except Exception:
        res["5 mpt_create_task"]["api"] = "down (start main.py to use tool 5)"
    res["6 mpt_scan_storage"] = mpt_scan_storage(only_new=False)
    vids = res["6 mpt_scan_storage"].get("videos") or []
    sample = vids[-1]["path"] if vids else None
    res["7 organize_video_output"] = organize_video_output(sample, tmp, "selftest") if sample else fail("no video")
    res["8 generate_voiceover_edge"] = generate_voiceover_edge("مرحبا يامن، هذا اختبار جارفيس.", os.path.join(tmp, "v.mp3"))
    res["9 ffmpeg_compress_for_tiktok"] = {"ok": True, "skipped": "long encode; covered by ffmpeg check in tool 10"}
    res["10 ffmpeg_extract_cover_image"] = ffmpeg_extract_cover_image(sample, os.path.join(tmp, "cover.jpg")) if sample else fail("no video")
    res["11 init_db"] = init_db()
    res["12 save_video_record"] = save_video_record("selftest video", "script", ["test"], sample or "", "test")
    res["13 query_memory"] = query_memory("selftest")
    res["14 telegram_send_alert"] = telegram_send_alert("Jarvis toolkit selftest", dry_run=True)
    res["15 telegram_send_video"] = telegram_send_video(sample, "preview", dry_run=True) if sample else fail("no video")
    for k, v in res.items():
        short = {x: v[x] for x in v if x in ("ok", "error", "code", "stdout", "cpu_percent", "ram_percent", "disk_free_gb",
                                              "total", "path", "bytes", "duplicate", "videos", "skipped", "api", "sent", "needs_confirm")}
        if "videos" in short:
            short["videos"] = len(short["videos"])
        if "stdout" in short:
            short["stdout"] = short["stdout"].strip()[:40]
        print("%-32s %s" % (k, json.dumps(short, ensure_ascii=False)))


def cli_call(name, args_file, out_file):
    """Used by server.ps1: args come from a UTF-8 JSON file, the result goes to a UTF-8 JSON file."""
    try:
        args = json.load(open(args_file, encoding="utf-8-sig")) if args_file and os.path.exists(args_file) else {}
        res = TOOLS[name](**args) if name in TOOLS else fail("unknown tool %s" % name)
    except TypeError as e:
        res = fail("bad arguments for %s: %s" % (name, e))
    except Exception as e:
        res = fail(e)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, default=str)


if __name__ == "__main__":
    if sys.argv[1:2] == ["selftest"]:
        selftest()
    elif sys.argv[1:2] == ["briefing"]:              # scheduled task Jarvis_Daily_Briefing (08:30)
        if sys.stdout is None:
            sys.stdout = sys.stderr = open(os.path.join(HERE, "logs", "briefing.log"), "a", encoding="utf-8", buffering=1)
        print(datetime.datetime.now().isoformat(timespec="seconds"), json.dumps(daily_briefing(), ensure_ascii=False)[:500])
    elif sys.argv[1:2] == ["call"] and len(sys.argv) >= 5:
        cli_call(sys.argv[2], sys.argv[3], sys.argv[4])      # call <tool> <args.json> <out.json>
    else:
        print("\n".join("%-28s %s" % (n, (f.__doc__ or "").strip().splitlines()[0]) for n, f in TOOLS.items()))

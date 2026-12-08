"""
motion_studio.py - MOTION & SCRIPT STUDIO (HQ office with two bots). 100% local, no external video APIs.

  Script Architect (agent "architect"):
      local Ollama/Qwen (OLLAMA_URL, MOTION_LLM, default qwen2.5:7b) writes the BLUEPRINT:
      a 0-3 s hook, 3 scene beats, twist, cliffhanger, stock-footage terms.
      MoneyPrinterTurbo's script module (/scripts) then writes the final narration on that blueprint
      (account 2 / niche = @cybe.rch: 100% English; GTA: Arabic).
      If Ollama is down or answers junk -> MPT writes the script alone (same as before), the hook = first sentence.
  Motion Director (agent "motion"):
      turns the script into a MOTION PLAN: pacing (MPT clip length + transition), subtitle style,
      kinetic hook title (pop-in, first ~3 s), punch words synced to MPT's own subtitles, retention progress bar.
      apply_overlay() burns the plan on the rendered reel with ffmpeg/libass (falls back to the plain reel).

Pipeline: Script Architect -> Motion Director -> Video Editor (MoneyPrinterTurbo / Clipper)
          -> Publishing Office (Telegram buttons, posting ONLY on Yamen's tap - unchanged).

  python motion_studio.py blueprint "ماذا لو ..."     Architect only (prints JSON)
  python motion_studio.py prepare "ماذا لو ..."       Architect + MPT script + Motion plan (no render)
  python motion_studio.py overlay video.mp4 plan.json [subtitle.srt]   burn a plan on a video (writes *_motion.mp4)
  python motion_studio.py hook "GTA 6 trailer 3 breakdown"             GTA caption hook line
  python motion_studio.py state
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

STATE = os.path.join(HERE, "logs", "motion_studio.json")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.environ.get("MOTION_LLM", "qwen2.5:7b")
ARABIC = re.compile(r"[؀-ۿ]")
_lock = threading.Lock()


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


# ---------- shared state for the HQ drawer (logs/motion_studio.json) ----------

def _load():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {"jobs": [], "architect": {}, "motion": {}}


def _save(d):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


def _job(jid, **fields):
    """Create / update one pipeline job row (newest first, keep 25)."""
    with _lock:
        d = _load()
        jobs = d.setdefault("jobs", [])
        row = next((j for j in jobs if j.get("id") == jid), None)
        if not row:
            row = {"id": jid, "started": _now()}
            jobs.insert(0, row)
        row.update(fields, updated=_now())
        d["jobs"] = jobs[:25]
        _save(d)
        return row


def _bot(agent, state, status):
    hq.report(agent, state, status)
    with _lock:
        d = _load()
        d[agent] = {"state": state, "status": status[:160], "at": _now()}
        _save(d)


def state():
    d = _load()
    today = datetime.date.today().isoformat()
    jobs = d.get("jobs", [])
    try:
        import media_engine
        vault = media_engine.state()
    except Exception:
        vault = {}
    return {"architect": d.get("architect", {}), "motion": d.get("motion", {}), "model": MODEL, "vault": vault,
            "llm_up": llm_up(), "jobs": jobs[:6],
            "today": sum(1 for j in jobs if str(j.get("started", "")).startswith(today)),
            "active": [j for j in jobs if j.get("stage") not in ("done", "error", "plain")][:3]}


# ---------- local LLM (Ollama) ----------

def llm_up():
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=3) as r:
            names = [m.get("name") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
        return MODEL in names
    except Exception:
        return False


def llm_json(system, user, timeout=300):
    """One local chat call, JSON mode. Cloud-routed Ollama models are refused (local only)."""
    if "cloud" in MODEL.lower():
        raise RuntimeError("MOTION_LLM must be a local model (got %s)" % MODEL)
    body = {"model": MODEL, "stream": False, "format": "json", "options": {"temperature": 0.8}, "keep_alive": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if MODEL.startswith("qwen3"):
        body["think"] = False
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        txt = json.loads(r.read().decode("utf-8"))["message"]["content"]
    return json.loads(txt)


def _aslist(v):
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in re.split(r"[,،\n]", str(v or "")) if x.strip()]


def _arabic_ratio(t):
    letters = [c for c in t if c.isalpha()]
    return sum(1 for c in letters if ARABIC.match(c)) / len(letters) if letters else 0


# ---------- 1) Script Architect ----------

NICHE_BRIEF = {
    "niche": ("@cybe.rch, an English Instagram/TikTok channel: Cyberpunk Dark Corporate Dystopia in 2050 - "
              "Western sci-fi noir, Mega-Corp mind control, neural implants, rogue AIs, extraction squads, acid rain, "
              "holographic billboards, underground resistance (no historical or Middle Eastern settings)"),
    "gta": "GTA 6 / GTA V gaming news and secrets for an Arabic gaming channel",
    "power": ("قناة عربية اسمها \"قواعد السلطة - آدم\": قوانين القوة والنفوذ والحكمة العملية وعلم النفس، "
              "بأسلوب راوٍ واثق ومشوّق، أمثلة من التاريخ والواقع، بلا إساءة لأحد ولا تحريض"),
}

# seconds target (TikTok Creator Rewards needs 60+ s) + narration word count, per channel:
DUR = {"niche": ("30-45", "80-110"), "gta": ("45-60", "110-150"),
       "arabic": ("45-60", "110-150"), "power": ("61-65", "150-165")}
LANG = {"niche": "en", "gta": "ar"}           # account 2 is English-only; GTA stays Arabic
ARCH_SYSTEM_EN = (
    "You are the Script Architect of a viral short-video studio. You design high-retention %s second reels "
    "(narration length about %s words) for %s. "
    "Write everything in English only, no Arabic letters. "
    "Reply ONLY with JSON: {\"hook\": a mind-blowing English claim or question, max 9 words, said in the first 2 seconds, "
    "\"beats\": [3 short English scene descriptions, each with a place, a year and a sound or light], "
    "\"twist\": one English sentence, \"cliffhanger\": one English line ending with a call to follow @cybe.rch "
    "or a question that makes people comment, "
    "\"terms\": [5 English stock-footage search terms, 2-3 words each, e.g. neon city night, rain alley, hologram]}"
)
ARCH_SYSTEM = (
    "You are the Script Architect of a viral short-video studio. You design high-retention %s second reels "
    "(narration length about %s words) for %s. "
    "Reply ONLY with JSON: {\"hook\": a shocking Arabic question or claim, max 9 words, said in the first 3 seconds, "
    "\"beats\": [3 short Arabic scene descriptions with a place, a year and a sound or light], "
    "\"twist\": one Arabic sentence, \"cliffhanger\": an Arabic question that makes people comment, "
    "\"terms\": [5 English stock-footage search terms, 2-3 words each]}"
)


def blueprint(idea, niche="niche"):
    """Local Qwen -> {"hook", "beats", "twist", "cliffhanger", "terms", "source": "ollama"} or None (LLM down / junk)."""
    _bot("architect", "active", "📐 Blueprint (Qwen): %s" % idea[:50])
    try:
        en = LANG.get(niche) == "en"
        secs, nwords = DUR.get(niche, ("45-60", "110-150"))
        d = llm_json((ARCH_SYSTEM_EN if en else ARCH_SYSTEM) % (secs, nwords, NICHE_BRIEF.get(niche, NICHE_BRIEF["niche"])), idea)
        hook = re.sub(r"\s+", " ", str(d.get("hook") or "")).strip()
        beats = _aslist(d.get("beats"))[:3]
        terms = [t for t in _aslist(d.get("terms")) if re.match(r"^[A-Za-z0-9 \-]{3,40}$", t)][:5]
        lang_ok = (_arabic_ratio(hook + " ".join(beats)) == 0) if en else _arabic_ratio(hook) >= 0.7
        if not hook or not lang_ok or len(hook.split()) > 14 or len(beats) < 2:
            raise ValueError("weak blueprint")
        bp = {"hook": hook, "beats": beats, "twist": str(d.get("twist") or "").strip(),
              "cliffhanger": str(d.get("cliffhanger") or "").strip(), "terms": terms, "source": "ollama:" + MODEL}
        _bot("architect", "done", "📐 Hook: %s" % hook[:60])
        return bp
    except Exception as e:
        _bot("architect", "idle", "Qwen unavailable (%s) - MPT writes alone" % str(e)[:60])
        return None


def write_script(idea, niche="niche", style=None, bp=None):
    """Blueprint (Qwen) -> final narration (MPT script module). -> (script, hook, terms, bp)."""
    import local_video_generator as lvg
    bp = bp if bp is not None else blueprint(idea, niche)
    sysp = style or ""
    if bp:
        sysp += ("\n\nFollow this blueprint exactly. Start with the hook sentence word for word: \"%s\". "
                 "Scenes in order: %s. Twist: %s. End with: %s" % (bp["hook"], " | ".join(bp["beats"]), bp["twist"], bp["cliffhanger"]))
    _bot("architect", "active", "✍️ Narration (MPT script module): %s" % idea[:40])
    script, terms = lvg.write_script(idea, sysp.strip() or None, lang=LANG.get(niche, "ar"))
    hook = bp["hook"] if bp else re.split(r"(?<=[.!؟?])\s+", script.strip())[0]
    if bp and bp["hook"].rstrip("؟?!. ") not in script:                       # the 0-3 s hook must open the reel
        script = bp["hook"] + " " + script
    terms = ((bp or {}).get("terms") or []) + [t for t in terms if t not in ((bp or {}).get("terms") or [])]
    _bot("architect", "done", "✅ Script ready (%d words)" % len(script.split()))
    return script, hook[:120], terms[:8], bp


# ---------- 2) Motion Director ----------

STOP = set("هذا هذه ذلك التي الذي الذين على إلى الى في من عن مع كان كانت لكن ماذا لماذا كيف عندما حتى بعد قبل كل بين هناك هنا "
           "ولكن وفي ومن أن إن لم لن قد ثم أو أم يوم سنة عام".split())


STOP_EN = set("about after again against because before being between could their there these those through under "
              "until where which while would should people really thousand hundred something everything nothing".split())


def punch_words(script, hook, n=4, lang="ar"):
    """Strong words for kinetic pop-ups: the longest distinct content words (not in the hook), in story order."""
    if lang == "en":
        words = [w.upper() for w in re.findall(r"[A-Za-z]{6,}", script) if w.lower() not in STOP_EN]
        seen, out = {w.strip("?!.,").upper() for w in hook.split()}, []
    else:
        words = re.findall(r"[ء-ي]{5,}", script)          # letters only (no comma, question mark, digits)
        seen, out = set(hook.split()), []
    for w in sorted(set(words), key=lambda x: (-len(x), words.index(x))):
        if w not in STOP and w not in seen:
            out.append(w)
            seen.add(w)
        if len(out) >= n:
            break
    return sorted(out, key=words.index)


BGM_DIRS = {"niche": os.path.join(HERE, "assets", "bgm_cyber")}   # account 2 (@cybe.rch) background music
BGM_VOLUME = 0.15                                                   # ~15 % under the English voice-over
BGM_EXT = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac")


def pick_bgm(niche="niche", hint=None):
    """Track from the account's BGM folder: a file starting with `hint` (e.g. part03) wins, else random. '' if empty."""
    import random
    d = BGM_DIRS.get(niche)
    if not d or not os.path.isdir(d):
        return ""
    files = sorted(os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(BGM_EXT))
    own = [f for f in files if hint and os.path.basename(f).lower().startswith(hint.lower())]
    general = [f for f in files if not re.match(r"(?i)part\d\d", os.path.basename(f))]
    pool = own or general or files
    return random.choice(pool) if pool else ""


def motion_plan(script, hook, niche="niche", bgm_hint=None):
    """Pacing + typography for this script. -> {"mpt": {...MPT style}, "overlay": {...}} (all local, deterministic).
    If the account has its own BGM folder with tracks, MPT's random music is switched off and the track is mixed
    under the voice-over at BGM_VOLUME in apply_overlay (loudness-normalised, fade in/out, voice stays on top)."""
    _bot("motion", "active", "🎞️ Motion plan: pacing + kinetic text")
    n = len(script.split())
    pace = 2 if n < 70 else 3                              # shorter scripts -> faster cuts
    lang = LANG.get(niche, "ar")
    plan = {
        "mpt": {"video_clip_duration": pace, "video_transition_mode": "FadeIn" if niche == "niche" else "Shuffle",
                "font_size": 64, "subtitle_position": "bottom", "text_fore_color": "#FFFFFF", "stroke_width": 2.0},
        "overlay": {"hook": hook, "hook_seconds": min(3.5, max(2.0, 0.28 * len(hook.split()))) if lang == "en" else 3.0,
                    "hook_color": "&H004A3BFF" if niche == "niche" else "&H0000E5FF",   # niche: neon red (tech noir)
                    "punch": punch_words(script, hook, lang=lang), "punch_color": "&H00FFE36F", "progress_bar": True},
        "niche": niche, "lang": lang, "words": n, "cut_every_s": pace,
    }
    if CINEMA.get(niche) and lang == "en":                 # high-end cinema export + own kinetic subtitles
        plan["cinema"] = True
        plan["script"] = script
        plan["mpt"]["subtitle_enabled"] = False            # MPT's static subtitles off; ours are word-timed
        plan["mpt"].pop("video_transition_mode", None)       # hard cuts: FadeIn faded every shot in from black
        plan["mpt"]["video_clip_duration"] = 3
        plan["mpt"]["voice_rate"] = 0.95
    bgm = pick_bgm(niche, bgm_hint)
    if bgm:
        plan["mpt"]["bgm_type"] = ""                       # no MPT stock music; our track is mixed after the render
        plan["bgm"] = {"file": bgm, "volume": BGM_VOLUME}
    _bot("motion", "done", "🎞️ Cuts every %ss · hook 0-%.1fs · %d punch words" % (pace, plan["overlay"]["hook_seconds"], len(plan["overlay"]["punch"])))
    return plan


def _ffmpeg():
    try:
        import video_clipper
        return video_clipper.ffmpeg()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


def _probe(path):
    ff = _ffmpeg()
    probe = os.path.join(os.path.dirname(ff), "ffprobe.exe") if os.path.dirname(ff) else "ffprobe"
    if not os.path.exists(probe):
        probe = shutil.which("ffprobe") or "ffprobe"
    out = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                          "-of", "json", path], capture_output=True, text=True, timeout=60)
    d = json.loads(out.stdout or "{}")
    s = (d.get("streams") or [{}])[0]
    return int(s.get("width") or 1080), int(s.get("height") or 1920), float((d.get("format") or {}).get("duration") or 0)


def _srt(path):
    """MPT subtitle.srt -> [(start, end, text)]."""
    out = []
    try:
        blocks = re.split(r"\n\s*\n", open(path, encoding="utf-8-sig").read().strip())
    except Exception:
        return out
    ts = lambda t: sum(float(x) * m for x, m in zip(t.replace(",", ".").split(":"), (3600, 60, 1)))
    for b in blocks:
        m = re.search(r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)\s*\n(.+)", b, re.S)
        if m:
            out.append((ts(m.group(1)), ts(m.group(2)), m.group(3).strip()))
    return out


def _t(s):
    s = max(0.0, s)
    return "%d:%02d:%02d.%02d" % (int(s // 3600), int(s // 60 % 60), int(s % 60), int(s * 100 % 100))


def write_ass(plan, w, h, dur, srt=None):
    ov = plan["overlay"]
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Hook,Arial,%d,%s,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,8,4,8,70,70,%d,1\n"
            "Style: Punch,Arial,%d,%s,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,7,3,5,60,60,0,1\n"
            "Style: Bar,Arial,10,&H0000D7FF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            % (w, h, int(h * 0.05), ov["hook_color"], int(h * 0.17), int(h * 0.06), ov["punch_color"]))
    esc = lambda t: t.replace("\\", "").replace("{", "(").replace("}", ")")
    ev = []
    hs = min(ov.get("hook_seconds", 3.0), max(1.5, dur - 0.5)) if dur else ov.get("hook_seconds", 3.0)
    ev.append("Dialogue: 2,%s,%s,Hook,,0,0,0,,{\\fad(80,250)\\fscx35\\fscy35\\t(0,220,\\fscx112\\fscy112)\\t(220,360,\\fscx100\\fscy100)}%s"
              % (_t(0), _t(hs), esc(ov["hook"])))
    subs = _srt(srt) if srt else []
    used = set()
    for word in ov.get("punch", []):                          # pop each punch word when the narrator says it
        hit = next(((a, b) for a, b, t in subs if word.lower() in t.lower() and a >= hs), None)
        if not hit:
            continue
        a, b = hit
        if any(abs(a - u) < 1.0 for u in used):
            continue
        used.add(a)
        end = min(b, a + 1.1)
        ev.append("Dialogue: 1,%s,%s,Punch,,0,0,0,,{\\fad(40,160)\\fscx50\\fscy50\\t(0,140,\\fscx125\\fscy125)\\t(140,260,\\fscx100\\fscy100)\\frz-4}%s"
                  % (_t(a), _t(end), esc(word)))
    if ov.get("progress_bar") and dur > 2:                    # retention bar filling across the top
        bh = max(8, int(h * 0.006))
        ev.append("Dialogue: 3,%s,%s,Bar,,0,0,0,,{\\pos(0,0)\\clip(0,0,0,%d)\\t(0,%d,\\clip(0,0,%d,%d))\\p1}m 0 0 l %d 0 %d %d 0 %d{\\p0}"
                  % (_t(0), _t(dur), bh, int(dur * 1000), w, bh, w, w, bh, bh))
    return head + "\n".join(ev) + "\n"


# ---------- HIGH-END CINEMA PIPELINE (account 2 / @cybe.rch) ----------
CINEMA = {"niche": True}                     # niches that get the cinema export
CINEMA_W, CINEMA_H, CINEMA_FPS = 1080, 1920, 60
CINEMA_VENC = ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-level", "4.2", "-b:v", "14M",
               "-maxrate", "16M", "-bufsize", "28M", "-pix_fmt", "yuv420p", "-r", str(CINEMA_FPS), "-movflags", "+faststart"]
CINEMA_AENC = ["-c:a", "aac", "-b:a", "320k", "-ar", "48000"]
CINEMA_BGM_BED = 0.30                        # BGM level in the gaps; ducked ~-12 dB under the voice by sidechain
CINEMA_PUSH = 0.06                           # slow 6 % push-in over the reel: no frame is ever static
NEON = "&H00FFF000"                          # keyword fill (ASS BGR): electric cyan
NEON_GLOW = "&H00FF4FB0"                     # keyword glow: neon violet
HIGGS_STYLE = ("Unreal Engine 5 render, volumetric lighting, anamorphic lens, cinematic color grading, 8k, "
               "photorealistic, 9:16 vertical")
HIGGS_CAMERA = ("camera always moving: tracking shot, orbit, dive, push-in or crane; never a static or locked-off shot")
HIGGS_NEGATIVE = ("static shot, locked-off camera, still image, slideshow, text artifacts, watermark, logo distortion, "
                  "extra fingers, deformed hands, blurry face, cartoon, anime, low resolution, overexposed, flat lighting, "
                  "horizontal 16:9 framing, Arabic script")


def higgs_prompt(scene, camera="slow tracking shot"):
    """One Higgsfield prompt with the cinema standards appended (Visual Engine Standards)."""
    cam = camera if re.search(r"(?i)track|orbit|dive|push|crane|dolly|whip|pan|fpv|drone", camera) else "tracking shot, " + camera
    return "%s. Camera: %s. %s. %s." % (scene.rstrip(". "), cam, HIGGS_STYLE, HIGGS_CAMERA)


def speech_words(audio):
    """Word timestamps of the narration (local faster-whisper, base, CPU). -> [(start, end, word)] or []."""
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segs, _ = model.transcribe(audio, language="en", word_timestamps=True, vad_filter=False)
        return [(w.start, w.end, w.word.strip()) for s in segs for w in (s.words or []) if w.word.strip()]
    except Exception as e:
        print("motion: whisper words failed:", e, flush=True)
        return []


def align_words(script, heard):
    """Show the SCRIPT's words (never whisper's mishearings) on whisper's timing: difflib alignment of tokens,
    unmatched script words share the time of the gap they fall in."""
    import difflib
    sw = script.split()
    if not heard or not sw:
        return heard
    norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
    a, b = [norm(w) for _, _, w in heard], [norm(w) for w in sw]
    out = [None] * len(sw)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(j2 - j1):
                out[j1 + k] = (heard[i1 + k][0], heard[i1 + k][1], sw[j1 + k])
        elif j2 > j1:
            t0 = heard[i1][0] if i1 < len(heard) else heard[-1][1]
            t1 = heard[i2 - 1][1] if i2 > i1 else (heard[i1][0] if i1 < len(heard) else t0 + 0.3 * (j2 - j1))
            if t1 <= t0:
                t1 = t0 + 0.25 * (j2 - j1)
            step = (t1 - t0) / (j2 - j1)
            for k in range(j2 - j1):
                out[j1 + k] = (t0 + k * step, t0 + (k + 1) * step, sw[j1 + k])
    return [x for x in out if x]


def _even_words(script, dur):
    """Fallback timing: script words spread over the voice by length."""
    ws = script.split()
    tot = sum(len(w) + 2 for w in ws) or 1
    t, out = 0.2, []
    for w in ws:
        d = (dur - 0.6) * (len(w) + 2) / tot
        out.append((t, t + d, w))
        t += d
    return out


def _chunks(words, maxw=3):
    """Kinetic subtitle chunks: up to 3 words, break after punctuation or a pause."""
    out, cur = [], []
    for i, (a, b, w) in enumerate(words):
        cur.append((a, b, w))
        nxt = words[i + 1][0] if i + 1 < len(words) else None
        if len(cur) >= maxw or re.search(r"[.!?,;:]$", w) or (nxt is not None and nxt - b > 0.35):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def cinema_ass(plan, words, dur):
    """Hook (top) + big white kinetic subtitles (lower third, drop shadow) with neon keywords + progress bar."""
    ov, w, h = plan["overlay"], CINEMA_W, CINEMA_H
    keys = {k.lower() for k in ov.get("punch", [])} | {k.lower() for k in ov.get("keywords", [])}
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Hook,Arial Black,%d,%s,&H00FFFFFF,&H00000000,&HA0000000,-1,0,0,0,100,100,1,0,1,7,5,8,70,70,%d,1\n"
            "Style: Sub,Arial Black,%d,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,1,0,1,6,5,2,60,60,%d,1\n"
            "Style: Bar,Arial,10,&H004A3BFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            % (w, h, int(h * 0.048), ov["hook_color"], int(h * 0.15), int(h * 0.058), int(h * 0.22)))
    esc = lambda t: t.replace("\\", "").replace("{", "(").replace("}", ")")
    ev = []
    hs = min(ov.get("hook_seconds", 2.0), max(1.5, dur - 0.5))
    nh = int(ov.get("hook_words") or 0)
    if nh and len(words) >= nh:                    # hook stays exactly while its line is spoken
        hs = words[nh - 1][1] + 0.15
        words = words[nh:]
    else:
        words = [x for x in words if x[0] >= hs - 0.05]
    ev.append("Dialogue: 3,%s,%s,Hook,,0,0,0,,{\\fad(60,220)\\fscx40\\fscy40\\t(0,200,\\fscx110\\fscy110)\\t(200,330,\\fscx100\\fscy100)}%s"
              % (_t(0), _t(hs), esc(ov["hook"])))
    chunks = _chunks(words)
    for i, c in enumerate(chunks):
        start = c[0][0]
        end = max(c[-1][1], start + 0.35)
        if i + 1 < len(chunks):
            end = min(end + 0.15, chunks[i + 1][0][0])
        parts = []
        for _, _, word in c:
            core = re.sub(r"[^A-Za-z']", "", word).lower()
            txt = esc(word.upper())
            parts.append("{\\c%s\\3c%s\\blur4\\bord8}%s{\\r}" % (NEON, NEON_GLOW, txt) if core and core in keys else txt)
        ev.append("Dialogue: 2,%s,%s,Sub,,0,0,0,,{\\fad(40,60)\\fscx82\\fscy82\\t(0,110,\\fscx104\\fscy104)\\t(110,190,\\fscx100\\fscy100)}%s"
                  % (_t(start), _t(end), " ".join(parts)))
    if ov.get("part_tag"):                       # series position, e.g. PART 3/5 (top-left, whole reel)
        ev.append("Dialogue: 4,%s,%s,Sub,,0,0,0,,{\\an7\\pos(%d,%d)\\fs%d\\c&H00FFF000&\\bord4}%s"
                  % (_t(0), _t(dur), int(w * 0.05), int(h * 0.035), int(h * 0.026), esc(ov["part_tag"])))
    if ov.get("progress_bar") and dur > 2:
        bh = max(8, int(h * 0.006))
        ev.append("Dialogue: 4,%s,%s,Bar,,0,0,0,,{\\pos(0,0)\\clip(0,0,0,%d)\\t(0,%d,\\clip(0,0,%d,%d))\\p1}m 0 0 l %d 0 %d %d 0 %d{\\p0}"
                  % (_t(0), _t(dur), bh, int(dur * 1000), w, bh, w, w, bh, bh))
    return head + "\n".join(ev) + "\n"


def _cinema_cmd(video, out, dur, bgm):
    """1080x1920 @60fps, 14 Mbps, slow push-in (never static), ASS on top, BGM bed with sidechain ducking."""
    vf = ("[0:v]scale=w='trunc(%d*(1+%.3f*t/%.2f)/2)*2':h=-2:eval=frame,crop=%d:%d,setsar=1,"
          "eq=contrast=1.10:saturation=1.22:gamma=0.96,"
          "colorbalance=rs=-0.04:gs=-0.01:bs=0.07:rh=0.05:bh=0.04,"          # tech-noir: teal shadows, magenta highlights
          "vignette=PI/5,noise=alls=5:allf=t,fps=%d,ass=motion.ass[v]"
          % (CINEMA_W, CINEMA_PUSH, max(dur, 1), CINEMA_W, CINEMA_H, CINEMA_FPS))
    voice = ("highpass=f=75,equalizer=f=140:t=q:w=1.0:g=2.5,equalizer=f=3200:t=q:w=1.2:g=2,"
             "acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=2")
    cmd = [_ffmpeg(), "-y", "-v", "error", "-i", os.path.abspath(video)]
    if bgm:
        fo = max(0.0, dur - 2.5)
        bed = ("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,volume=%.2f,afade=t=in:d=1.5,afade=t=out:st=%.2f:d=2.5[bed];"
               % (CINEMA_BGM_BED, fo))
        fc = (vf + ";" + bed + "[0:a]aresample=48000," + voice + ",asplit=2[vo][sc];[bed]aresample=48000[bed2];"
              "[bed2][sc]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350:makeup=1[duck];"
              "[vo][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,alimiter=limit=0.95[a]")
        cmd += ["-stream_loop", "-1", "-i", os.path.abspath(bgm)]
    else:
        fc = vf + ";[0:a]aresample=48000," + voice + ",loudnorm=I=-14:TP=-1.5:LRA=9[a]"
    return cmd + ["-filter_complex", fc, "-map", "[v]", "-map", "[a]"] + CINEMA_VENC + CINEMA_AENC + \
        ["-t", "%.2f" % dur, os.path.abspath(out)]


def apply_overlay(video, plan, srt=None, out=None, audio=None):
    """Burn the motion plan on a finished reel. -> new path, or None (then the plain reel is used).
    Cinema niches: own kinetic subtitles from the voice's word timestamps, 1080x1920@60fps 14 Mbps, push-in, ducked BGM."""
    _bot("motion", "active", "🎞️ Burning kinetic text on the reel...")
    work = tempfile.mkdtemp(prefix="motion_")
    try:
        w, h, dur = _probe(video)
        out = out or video[:-4] + "_motion.mp4"
        bgm = (plan.get("bgm") or {})
        bgm_file = bgm.get("file") if bgm.get("file") and os.path.exists(bgm["file"]) else None
        cmds = []
        if plan.get("cinema"):
            _bot("motion", "active", "🎬 Cinema: word timing + 1080x1920@60 render...")
            words = speech_words(audio) if audio else []
            if words and plan.get("script"):
                words = align_words(plan["script"], words)      # script text on whisper timing
            if not words:
                words = _even_words(plan.get("script", ""), dur) if plan.get("script") else []
            open(os.path.join(work, "motion.ass"), "w", encoding="utf-8-sig").write(cinema_ass(plan, words, dur))
            cmds.append(("cinema" + (" + ducked BGM %s" % os.path.basename(bgm_file) if bgm_file else ""),
                         _cinema_cmd(video, out, dur, bgm_file)))
            if bgm_file:
                cmds.append(("cinema", _cinema_cmd(video, out, dur, None)))
        else:
            open(os.path.join(work, "motion.ass"), "w", encoding="utf-8-sig").write(write_ass(plan, w, h, dur, srt))
            venc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
            if bgm_file:                        # BGM bed under the voice: normalise, 15 %, fade in/out
                fo = max(0.0, dur - 2.5)
                fc = ("[0:v]ass=motion.ass[v];[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,volume=%.2f,afade=t=in:d=1.5,"
                      "afade=t=out:st=%.2f:d=2.5[b];[0:a][b]amix=inputs=2:duration=first:normalize=0[a]" % (bgm.get("volume", BGM_VOLUME), fo))
                cmds.append(("BGM %s @%d%%" % (os.path.basename(bgm_file), bgm.get("volume", BGM_VOLUME) * 100),
                             [_ffmpeg(), "-y", "-v", "error", "-i", os.path.abspath(video), "-stream_loop", "-1",
                              "-i", os.path.abspath(bgm_file), "-filter_complex", fc, "-map", "[v]", "-map", "[a]"] + venc +
                             ["-c:a", "aac", "-b:a", "192k", "-t", "%.2f" % dur, os.path.abspath(out)]))
            cmds.append(("", [_ffmpeg(), "-y", "-v", "error", "-i", os.path.abspath(video), "-vf", "ass=motion.ass"] + venc +
                         ["-c:a", "copy", os.path.abspath(out)]))
        err = ""
        import gpu_worker                       # FORGE: heavy lane, PC RTX 4070 first
        for label, cmd in cmds:                 # relative ass path: no Windows escaping
            held = {}

            def _local(cmd=cmd):
                held["r"] = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=3600,
                                           creationflags=0x00004000 | 0x08000000)   # BELOW_NORMAL priority + no window
            if os.path.exists(out):
                os.remove(out)
            how = gpu_worker.run(cmd, _local, cwd=work, filter_files=("motion.ass",))   # PC RTX 4070 when it is up
            r = held.get("r")
            if (how == "remote" or not r.returncode) and os.path.exists(out) and os.path.getsize(out) >= 50000:
                _bot("motion", "done", "✅ Kinetic text burned%s (%s): %s" % (" + " + label if label else "",
                                                                             "PC RTX 4070" if how == "remote" else "laptop",
                                                                             os.path.basename(out)))
                return out
            err = ((r.stderr if r else "") or "ffmpeg failed").strip()[-200:]
            print("motion: %s failed: %s" % (label or "overlay", err), flush=True)
        raise RuntimeError(err)
    except Exception as e:
        _bot("motion", "error", "Overlay skipped (plain reel kept): %s" % str(e)[:90])
        return None
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------- the full hand-off (used by niche_ai_history) ----------

def prepare(idea, niche="niche", style=None, job_id=None):
    """Script Architect -> Motion Director. -> {"script", "hook", "terms", "plan", "job"} (never raises: falls back)."""
    jid = job_id or "ms_%d" % int(time.time() * 1000)
    _job(jid, idea=idea[:120], niche=niche, stage="architect")
    try:
        script, hook, terms, bp = write_script(idea, niche, style)
    except Exception as e:
        _job(jid, stage="error", error=str(e)[:200])
        _bot("architect", "error", "Script failed: %s" % str(e)[:90])
        raise
    _job(jid, stage="motion", hook=hook, blueprint=bool(bp), words=len(script.split()))
    plan = motion_plan(script, hook, niche)
    _job(jid, stage="editor", pace=plan["cut_every_s"], punch=plan["overlay"]["punch"])
    return {"script": script, "hook": hook, "terms": terms, "plan": plan, "job": jid}


def finish(jid, stage, **fields):
    _job(jid, stage=stage, **fields)


# ---------- GTA: hook line for the caption (raw clips stay raw, no burned text) ----------

def gta_hook(title):
    """Clip title -> one Arabic hook line for the caption's first line (local Qwen). '' on failure."""
    _bot("architect", "active", "🎮 GTA hook: %s" % title[:50])
    try:
        hook, err = "", "weak hook"
        for _attempt in range(3):                      # the local model sometimes answers weak/empty: retry
            try:
                d = llm_json("You write the FIRST LINE of an Arabic Instagram Reels caption for a GTA 6 gaming channel. "
                             "Reply ONLY with JSON {\"hook\": max 10 Arabic words, curiosity or shock, may end with one emoji}",
                             title, timeout=180)
                hook = re.sub(r"\s+", " ", str(d.get("hook") or "")).strip()
            except Exception as e:
                hook, err = "", str(e)
            if hook and _arabic_ratio(hook) >= 0.6 and len(hook.split()) <= 14:
                break
            hook = ""
        if not hook:
            raise ValueError(err)
        _bot("architect", "done", "🎮 Hook: %s" % hook[:60])
        return hook
    except Exception as e:
        _bot("architect", "idle", "GTA hook skipped (%s)" % str(e)[:60])
        return ""


def gta_hook_async(qid):
    """Run in the background after a GTA clip is routed; stores item["hook"] for the caption."""
    def run():
        try:
            import publish_common as pc
            item = pc.queue_get(qid) or {}
            if item.get("hook") or item.get("status") != "waiting":
                return
            jid = "gta_" + qid
            _job(jid, idea=str(item.get("title") or "")[:120], niche="gta", stage="architect")
            h = gta_hook(str(item.get("title") or ""))
            if h:
                pc.queue_set(qid, hook=h)
            _job(jid, stage="done" if h else "plain", hook=h)
        except Exception as e:
            print("motion_studio gta hook:", e, flush=True)
    threading.Thread(target=run, daemon=True, name="gta-hook").start()


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    cmd, rest = (a[0] if a else ""), " ".join(a[1:])
    if cmd == "blueprint":
        print(json.dumps(blueprint(rest), ensure_ascii=False, indent=1))
    elif cmd == "prepare":
        import niche_ai_history as nh
        print(json.dumps(prepare(rest, "niche", nh.STYLE), ensure_ascii=False, indent=1))
    elif cmd == "overlay":
        print(apply_overlay(a[1], json.load(open(a[2], encoding="utf-8")), a[3] if len(a) > 3 else None))
    elif cmd == "hook":
        print(gta_hook(rest))
    elif cmd == "state":
        print(json.dumps(state(), ensure_ascii=False, indent=1))
    else:
        print(__doc__)

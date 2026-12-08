"""
video_clipper.py - long video (YouTube, Twitch, X, or a local file) -> viral 9:16 Short/Reel, 100% local and free.

  1. download     yt-dlp (best <=1080p, mp4)
  2. highlight    audio energy over the whole video (fast) -> top candidate regions -> faster-whisper with word
                  timestamps on those regions only -> score 30-60 s windows (energy, hype words, laughter,
                  speech density, cliffhanger "?") -> best window snapped to sentence boundaries.
                  --start/--end skip the search.
  3. 9:16         blur (video centred on a blurred copy of itself, default) or center (crop the middle)
  4. subtitles    bold word-by-word captions (current word highlighted) burned in with ffmpeg/libass
  5. queue        logs/yt_queue.json + publish_manager.route(): Telegram buttons, or auto-publish if AUTO_PUBLISH_MODE=true
  Precision (gaming):
  --smart         PySceneDetect: fast-cut action scores higher, start/end snap to real scene cuts (no cut mid-scene)
  --tight         removes dead air (pauses > 0.6 s under -35 dB) with ffmpeg silencedetect; subtitles follow the new timing
  --style raw     original audio + picture, no burned subtitles (default for the GTA channel); --style subs forces captions

  python video_clipper.py <url|file> [--start 1:20] [--end 2:05] [--mode blur|center] [--channel gta|main|auto]
                          [--title "..."] [--len 30-60] [--style auto|raw|subs] [--smart] [--tight] [--route] [--keep-source]
  python video_clipper.py --check
Without --route the clip is only made and queued (nothing is sent or published).
"""
import argparse, datetime, glob, json, os, re, shutil, subprocess, sys, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
CLIPS = os.path.join(HERE, "logs", "clips")
NO_WINDOW = 0x08000000
W, H = 1080, 1920
HYPE = re.compile(r"(?i)\b(wow|omg|oh my god|no way|what the|holy|insane|crazy|let'?s go|bro|dude|wtf|unbelievable|haha+|lol|"
                  r"gta|rockstar|trailer|leak|secret|finally)\b|"
                  r"(واو|يا الله|ياللي|شو هاد|مستحيل|معقول|يا رجل|يلا|هههه+|خطير|جنون|سر|أخيرا|أخيراً|تسريب|لا تصدق|انتبه|شوفوا)")
LAUGH = re.compile(r"(?i)\[(laughter|laughs|laughing)\]|\((laughs|laughter)\)|ha(ha)+|هه(ه)+")
ARABIC = re.compile(r"[؀-ۿ]")


class ClipError(RuntimeError):
    pass


def log(msg):
    print("[clip] " + msg, flush=True)


# ---------- dependencies (self-healing) ----------

def need(module, pip_name=None):
    import importlib
    try:
        return importlib.import_module(module)
    except ImportError:
        log("installing %s ..." % (pip_name or module))
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", pip_name or module], capture_output=True,
                       timeout=900, creationflags=NO_WINDOW)
        importlib.invalidate_caches()
        return importlib.import_module(module)


def ffmpeg():
    exe = shutil.which("ffmpeg") or next(iter(sorted(glob.glob(os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe")), reverse=True)), None)
    if not exe:
        exe = need("imageio_ffmpeg", "imageio-ffmpeg").get_ffmpeg_exe()
    return exe


def _run(cmd, what, cwd=None, timeout=3600):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd, timeout=timeout,
                       creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise ClipError("%s failed: %s" % (what, (r.stderr or r.stdout).strip()[-400:]))
    return r


# ---------- local GPU: this PC's RTX 4070 encodes with NVENC (falls back to libx264 if NVENC fails) ----------
_NVENC = None


def nvenc_ok():
    global _NVENC
    if _NVENC is None:
        try:
            r = subprocess.run([ffmpeg(), "-hide_banner", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=256x256:rate=30",
                                "-t", "0.2", "-c:v", "h264_nvenc", "-f", "null", "-"],
                               capture_output=True, timeout=30, creationflags=NO_WINDOW)
            _NVENC = r.returncode == 0
        except Exception:
            _NVENC = False
        log("local encoder: %s" % ("h264_nvenc (GPU)" if _NVENC else "libx264 (CPU)"))
    return _NVENC


def to_nvenc(cmd):
    """libx264 ffmpeg command -> same command on h264_nvenc (crf -> cq, preset -> p5, level dropped)."""
    if "libx264" not in cmd or not nvenc_ok():
        return cmd
    out, i = [], 0
    while i < len(cmd):
        a = cmd[i]
        if a == "libx264":
            out.append("h264_nvenc")
        elif a == "-preset":
            out += ["-preset", "p5"]; i += 1
        elif a == "-crf":
            out += ["-rc", "vbr", "-cq", cmd[i + 1], "-b:v", "0"]; i += 1
        elif a == "-level":
            i += 1
        else:
            out.append(a)
        i += 1
    return out


def run_local(cmd, what, cwd=None, timeout=3600):
    """Encode on this PC: NVENC first, libx264 if the GPU encode fails."""
    g = to_nvenc(cmd)
    if g is not cmd:
        try:
            return _run(g, what + " (nvenc)", cwd=cwd, timeout=timeout)
        except ClipError as e:
            log("nvenc failed, using CPU: %s" % str(e)[-160:])
    return _run(cmd, what, cwd=cwd, timeout=timeout)


# ---------- live streams: never download forever; take the last LIVE_SECONDS of the stream ----------
LIVE_SECONDS = int(os.environ.get("CLIP_LIVE_SECONDS", "600"))   # 10 min back from the live edge


def record_live(info, work):
    """Live stream -> source.mp4 with the last LIVE_SECONDS (HLS DVR window), hard time limit."""
    allf = [f for f in (info.get("formats") or []) if f.get("url")]
    key = lambda f: ((f.get("height") or 0), (f.get("tbr") or 0))
    muxed = sorted([f for f in allf if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")
                    and (f.get("height") or 0) <= 1080], key=key)
    video = sorted([f for f in allf if f.get("vcodec") not in (None, "none") and (f.get("height") or 0) <= 1080], key=key)
    audio = sorted([f for f in allf if f.get("vcodec") == "none"], key=lambda f: (f.get("abr") or f.get("tbr") or 0))
    if muxed:
        inputs = [muxed[-1]]                                    # one stream with picture + sound
    elif video and audio:
        inputs = [video[-1], audio[-1]]                         # YouTube live: picture and sound come separately
    elif info.get("url"):
        inputs = [info]
    else:
        raise ClipError("live stream: no playable stream URL found")
    out = os.path.join(work, "source.mp4")
    seg = 5                                                     # YouTube live HLS segments are ~5 s
    cmd = [ffmpeg(), "-y", "-v", "error"]
    for f in inputs:
        hdr = "".join("%s: %s\r\n" % kv for kv in (f.get("http_headers") or info.get("http_headers") or {}).items())
        cmd += (["-headers", hdr] if hdr else []) + ["-live_start_index", str(-max(6, LIVE_SECONDS // seg)), "-i", f["url"]]
    if len(inputs) == 2:
        cmd += ["-map", "0:v:0", "-map", "1:a:0"]
    cmd += ["-t", str(LIVE_SECONDS), "-c", "copy", "-movflags", "+faststart", out]
    log("live stream: recording the last %d min (%sp)" % (LIVE_SECONDS // 60, inputs[0].get("height") or "?"))
    try:
        _run(cmd, "live record", timeout=LIVE_SECONDS + 600)
    except subprocess.TimeoutExpired:
        pass                                                    # keep whatever was recorded
    if not os.path.exists(out) or os.path.getsize(out) < 200000:
        raise ClipError("live stream: recording produced no usable file")
    return out


def check():
    out = {}
    for mod, pipn in (("yt_dlp", "yt-dlp"), ("faster_whisper", "faster-whisper"), ("numpy", "numpy")):
        try:
            need(mod, pipn)
            out[mod] = "ok"
        except Exception as e:
            out[mod] = "ERROR: %s" % e
    try:
        f = ffmpeg()
        filt = _run([f, "-hide_banner", "-filters"], "ffmpeg").stdout
        out["ffmpeg"] = f if " ass " in filt else "ERROR: this ffmpeg has no libass (subtitles)"
    except Exception as e:
        out["ffmpeg"] = "ERROR: %s" % e
    out["ok"] = not any(str(v).startswith("ERROR") for v in out.values())
    return out


# ---------- 1. download ----------

COOKIE_FILE = os.path.join(HERE, "cookies.txt")          # optional Netscape cookies.txt export (gitignored, secret)
NEEDS_LOGIN = re.compile(r"(?i)sign in to confirm|confirm your age|age[- ]restrict|inappropriate for some users|members[- ]only|"
                         r"join this channel|login required|requires? (a )?log ?in|private video|not a bot|cookies")
BROWSER_DIRS = [  # yt-dlp name, profile folder that proves it is installed (Firefox first: its cookies are not app-bound encrypted)
    ("firefox", r"%APPDATA%\Mozilla\Firefox\Profiles"),
    ("operagx", r"%APPDATA%\Opera Software\Opera GX Stable"),     # yt-dlp: opera + this profile folder
    ("edge", r"%LOCALAPPDATA%\Microsoft\Edge\User Data"),
    ("brave", r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data"),
    ("chrome", r"%LOCALAPPDATA%\Google\Chrome\User Data"),
    ("opera", r"%APPDATA%\Opera Software\Opera Stable"),
]


def cookie_sources():
    """Try order: no cookies -> CLIP_COOKIES_BROWSER (.env/env) -> cookies.txt -> every installed browser."""
    out = [("none", {})]
    want = (os.environ.get("CLIP_COOKIES_BROWSER") or "").strip().lower()
    if not want:
        try:
            import publish_common
            want = publish_common.env("CLIP_COOKIES_BROWSER", "").strip().lower()
        except Exception:
            pass
    if os.path.isfile(COOKIE_FILE):
        out.append(("cookies.txt", {"cookiefile": COOKIE_FILE}))
    names = [b for b, d in BROWSER_DIRS if os.path.isdir(os.path.expandvars(d))]
    if want:
        names = [want] + [n for n in names if n != want]
    gx = os.path.expandvars(dict(BROWSER_DIRS)["operagx"])
    out += [(n, {"cookiesfrombrowser": ("opera", gx) if n == "operagx" else (n,)}) for n in names]
    return out


def cookie_hint(msg):
    m = msg.lower()
    if "could not copy" in m or "database is locked" in m or "permission denied" in m:
        return "browser is open and locks its cookie file - close it fully (also in the tray) and retry"
    if "decrypt" in m or "app-bound" in m or "dpapi" in m:
        return "browser encrypts cookies (Chrome/Edge app-bound encryption) - use Firefox or cookies.txt"
    if NEEDS_LOGIN.search(msg):
        return "still asks for sign-in - this browser is not logged in to YouTube"
    return ""


def download(src, work):
    if os.path.isfile(src):
        return os.path.abspath(src), {"title": os.path.splitext(os.path.basename(src))[0], "source": src}
    if not re.match(r"^https?://", src):
        raise ClipError("not a link or a file: %s" % src)
    yt_dlp = need("yt_dlp", "yt-dlp")
    base = {"format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge_output_format": "mp4", "outtmpl": os.path.join(work, "source.%(ext)s"), "noplaylist": True,
            "quiet": True, "no_warnings": True, "ffmpeg_location": os.path.dirname(ffmpeg()), "retries": 5}
    log("downloading %s" % src)
    info, errors = None, []
    for label, extra in cookie_sources():
        for f in glob.glob(os.path.join(work, "source.*")):          # leftovers of a failed try
            try:
                os.remove(f)
            except OSError:
                pass
        try:
            with yt_dlp.YoutubeDL(dict(base, **extra)) as y:
                info = y.extract_info(src, download=False)
                if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
                    if info.get("live_status") == "is_upcoming":
                        raise ClipError("the live stream has not started yet - send the link again once it is live")
                    path = record_live(info, work)
                    return path, {"title": info.get("title") or "", "uploader": info.get("uploader") or "", "source": src,
                                  "duration": None, "live": True, "description": (info.get("description") or "")[:500]}
                info = y.process_ie_result(info, download=True)
            if label != "none":
                log("downloaded with cookies from %s" % label)
            break
        except Exception as e:
            msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e))
            errors.append("%s: %s" % (label, msg[:160]))
            if label == "none" and not NEEDS_LOGIN.search(msg):
                raise ClipError("download failed (private/removed/region-locked link?): %s" % msg[:300])
            log("%s failed: %s" % (label, cookie_hint(msg) or msg[:120]))
    if info is None:
        raise ClipError("the video needs a signed-in account (age / members / sign-in check) and no browser cookies worked. "
                        "Fix: close Chrome/Edge completely and try again, or log in to YouTube in Firefox, or save a cookies.txt "
                        "(browser extension 'Get cookies.txt LOCALLY') as %s. Tried: %s" % (COOKIE_FILE, " | ".join(errors))[:900])
    files = [f for f in glob.glob(os.path.join(work, "source.*")) if not f.endswith((".part", ".ytdl"))]
    if not files:
        raise ClipError("download produced no file")
    return files[0], {"title": info.get("title") or "", "uploader": info.get("uploader") or "", "source": src,
                      "duration": info.get("duration"), "description": (info.get("description") or "")[:500]}


def probe_duration(path):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", path], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=NO_WINDOW)
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
    if not m:
        raise ClipError("cannot read the video (no duration) - broken or not a video file")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


# ---------- 2. highlight ----------

def energy_per_second(path):
    """Loudness (dB) for every second of the whole video, streamed at 8 kHz so 2-hour streams stay light on RAM."""
    np = need("numpy")
    p = subprocess.Popen([ffmpeg(), "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         stdout=subprocess.PIPE, creationflags=NO_WINDOW)
    out, sec = [], 8000 * 2
    while True:
        buf = p.stdout.read(sec * 60)
        if not buf:
            break
        a = np.frombuffer(buf[: len(buf) // 2 * 2], dtype=np.int16).astype(np.float32)
        for i in range(0, len(a), 8000):
            c = a[i:i + 8000]
            if len(c) > 800:
                out.append(20 * np.log10(np.sqrt(np.mean(c * c)) + 1e-6))
    p.wait()
    if not out:
        raise ClipError("the video has no audio track")
    e = np.array(out)
    return (e - e.mean()) / (e.std() + 1e-6)          # z-score: >0 louder than usual


def candidate_regions(z, total, length, k=4):
    """Top-k non-overlapping loud/dynamic regions (each length+30 s) to transcribe."""
    np = need("numpy")
    win = max(5, int(length))
    if total <= length * 3 or len(z) <= win:
        return [(0.0, total)]
    kern = np.ones(win) / win
    loud = np.convolve(z, kern, mode="valid")
    dyn = np.convolve(np.abs(np.diff(z, prepend=z[0])), kern, mode="valid")
    score = loud + 0.5 * dyn
    picked = []
    for i in np.argsort(score)[::-1]:
        s = float(max(0, i - 15))
        if all(abs(s - p) > win + 30 for p in picked):
            picked.append(s)
        if len(picked) >= k:
            break
    return [(s, min(total, s + win + 30)) for s in sorted(picked)]


_model = None


def transcribe(path, start, end, work):
    """faster-whisper (local) with word timestamps for [start, end] of the video; times are absolute."""
    global _model
    wav = os.path.join(work, "part_%d.wav" % int(start))
    _run([ffmpeg(), "-y", "-v", "error", "-ss", "%.2f" % start, "-t", "%.2f" % (end - start), "-i", path, "-vn", "-ac", "1",
          "-ar", "16000", wav], "audio extract")
    if _model is None:
        fw = need("faster_whisper", "faster-whisper")
        name = os.environ.get("CLIP_WHISPER_MODEL") or "base"
        log("loading whisper '%s' (local)" % name)
        _model = fw.WhisperModel(name, device="cpu", compute_type="int8")
    segs, info = _model.transcribe(wav, beam_size=1, vad_filter=True, word_timestamps=True)
    out = []
    for s in segs:
        words = [{"w": w.word.strip(), "s": start + w.start, "e": start + w.end} for w in (s.words or []) if w.word.strip()]
        if words:
            out.append({"s": start + s.start, "e": start + s.end, "text": s.text.strip(), "words": words})
    try:
        os.remove(wav)
    except OSError:
        pass
    return out, info.language


def scene_cuts(path, a, b):
    """Times (s) of visual cuts between a and b (PySceneDetect ContentDetector). [] if unavailable."""
    try:
        need("cv2", "opencv-python")
        sd = need("scenedetect", "scenedetect")
        scenes = sd.detect(path, sd.ContentDetector(threshold=27.0), start_time=float(a), end_time=float(b))
        return [s[0].get_seconds() for s in scenes[1:]]
    except Exception as e:
        log("scene detection skipped: %s" % str(e)[:120])
        return []


def snap_to_scenes(s, e, cuts, lo, hi):
    """Move start/end onto the nearest scene cut (start: -3..+2 s, end: -3..+2 s) while staying lo-5..hi+5 long."""
    if not cuts:
        return s, e, False
    ns = min((c for c in cuts if s - 3 <= c <= s + 2), key=lambda c: abs(c - s), default=s)
    ne = min((c for c in cuts if e - 3 <= c <= e + 2 and c > ns), key=lambda c: abs(c - e), default=e)
    if ne != e:
        ne -= 0.04                                      # stop just before the new shot starts
    if lo - 5 <= ne - ns <= hi + 5:
        return ns, ne, (ns, ne) != (s, e)
    return s, e, False


def silence_keep(path, s, e, noise_db=-35, min_sil=0.6, pad=0.15):
    """Intervals of [s, e] (relative to s) to KEEP after removing pauses longer than min_sil. None = nothing to cut."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-ss", "%.3f" % s, "-t", "%.3f" % (e - s), "-i", path, "-vn",
                        "-af", "silencedetect=noise=%ddB:d=%.2f" % (noise_db, min_sil), "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", r.stderr)]
    dur, keep, t = e - s, [], 0.0
    for i, a in enumerate(starts):
        b = ends[i] if i < len(ends) else dur
        a2, b2 = max(0.0, a + pad), min(dur, b - pad)
        if b2 - a2 < 0.3:
            continue
        if a2 > t:
            keep.append((t, a2))
        t = b2
    if t < dur:
        keep.append((t, dur))
    removed = dur - sum(b - a for a, b in keep)
    return keep if removed >= 0.8 and len(keep) <= 60 else None


def _remap(t, keep):
    """Clip-relative time -> time after the cut-out pauses (None if t falls in a removed pause)."""
    shift = 0.0
    prev_end = 0.0
    for a, b in keep:
        shift += a - prev_end
        if a <= t <= b:
            return t - shift
        prev_end = b
    return None


def best_window(segs, z, lo, hi, cuts=None):
    """Score every sentence-aligned window lo..hi s long; returns (start, end, score, reasons)."""
    best = None
    for i in range(len(segs)):
        for j in range(i, len(segs)):
            s, e = segs[i]["s"], segs[j]["e"]
            d = e - s
            if d > hi:
                break
            if d < lo:
                continue
            text = " ".join(x["text"] for x in segs[i:j + 1])
            nwords = sum(len(x["words"]) for x in segs[i:j + 1])
            seg_z = z[int(s):max(int(s) + 1, int(e))]
            loud = float(seg_z.mean()) if len(seg_z) else 0.0
            peak = float(seg_z.max()) if len(seg_z) else 0.0
            hype = len(HYPE.findall(text)) + text.count("!") * 0.5
            laugh = len(LAUGH.findall(text))
            density = nwords / d
            cliff = 1.0 if segs[j]["text"].rstrip().endswith(("?", "؟", "...")) else 0.0
            hook = 0.8 if (HYPE.search(segs[i]["text"]) or segs[i]["text"].rstrip().endswith(("?", "؟", "!"))) else 0.0
            action = (sum(1 for c in cuts if s <= c <= e) / d * 10) if cuts else 0.0      # visual cuts per 10 s
            score = (loud + 0.3 * peak + 0.6 * min(hype, 6) + 0.8 * min(laugh, 4) + 0.25 * min(density, 4) + cliff + hook
                     + 0.35 * min(action, 5))
            if best is None or score > best[2]:
                best = (s, e, score, {"loud": round(loud, 2), "hype": hype, "laugh": laugh, "words_per_s": round(density, 1),
                                      "cliffhanger": bool(cliff), "hook": bool(hook), "cuts_per_10s": round(action, 1)})
    return best


def find_highlight(path, total, lo, hi, work, smart=False):
    log("measuring audio energy (%.0f min video)" % (total / 60))
    z = energy_per_second(path)
    regions = candidate_regions(z, total, hi)
    log("transcribing %d candidate region(s)%s" % (len(regions), " + scene detection" if smart else ""))
    best, lang, all_cuts = None, None, []
    for a, b in regions:
        segs, lang = transcribe(path, a, b, work)
        cuts = scene_cuts(path, a, b) if smart else []
        all_cuts += cuts
        w = best_window(segs, z, lo, hi, cuts) or best_window(segs, z, min(15, lo), hi, cuts)
        if w and (best is None or w[2] > best[0][2]):
            best = (w, segs)
    if not best:                                       # no speech: loudest stretch, no subtitles
        np = need("numpy")
        i = int(np.argmax(np.convolve(z, np.ones(int(hi)) / int(hi), mode="valid"))) if len(z) > hi else 0
        return i, min(total, i + hi), [], {"note": "no speech found - loudest part"}, lang
    (s, e, score, why), segs = best
    if smart:
        s, e, moved = snap_to_scenes(s, e, all_cuts, lo, hi)
        why["snapped_to_scene_cut"] = moved
    words = [w for x in segs for w in x["words"] if s - 0.05 <= w["s"] < e]
    why["score"] = round(score, 2)
    return s, e, words, why, lang


# ---------- 3+4. vertical render with burned word-by-word subtitles ----------

def _ass_time(t):
    t = max(0.0, t)
    return "%d:%02d:%02d.%02d" % (int(t // 3600), int(t // 60 % 60), int(t % 60), int(t * 100 % 100))


def _esc(t):
    return t.replace("\\", "").replace("{", "(").replace("}", ")")


def write_ass(words, clip_start, path, mode):
    arabic = any(ARABIC.search(w["w"]) for w in words)
    font = "Arial" if arabic else "Arial Black"
    margin_v = 470 if mode == "blur" else 360
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Pop,%s,%d,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,2,60,60,%d,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            % (W, H, font, 92 if arabic else 84, margin_v))
    lines = []
    per = 3
    groups = [words[i:i + per] for i in range(0, len(words), per)]
    for gi, g in enumerate(groups):
        g_end = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else g[-1]["e"] + 0.3
        for wi, w in enumerate(g):
            a = w["s"] - clip_start
            b = (g[wi + 1]["s"] if wi + 1 < len(g) else g_end) - clip_start
            if b - a < 0.05:
                continue
            parts = []
            for k, x in enumerate(g):
                t = _esc(x["w"] if arabic else x["w"].upper())
                parts.append("{\\c&H00E5FF&\\fscx112\\fscy112}%s{\\c&HFFFFFF&\\fscx100\\fscy100}" % t if k == wi else t)
            lines.append("Dialogue: 0,%s,%s,Pop,,0,0,0,,%s" % (_ass_time(a), _ass_time(b), " ".join(parts)))
    open(path, "w", encoding="utf-8-sig").write(head + "\n".join(lines) + "\n")
    return len(lines)


def render(src, start, end, words, mode, out, work, subs=True, keep=None):
    """keep = clip-relative intervals to keep (from silence_keep); everything else is cut out (video + audio)."""
    pre, audio = "", "[0:a]anull[a]"
    if keep:
        expr = "+".join("between(t\\,%.3f\\,%.3f)" % (a, b) for a, b in keep)
        pre = "fps=30,select=%s,setpts=N/30/TB," % expr
        audio = "[0:a]aselect=%s,asetpts=N/SR/TB[a]" % expr
        words = [dict(w, s=start + ns, e=start + (_remap(w["e"] - start, keep) or ns + 0.3))
                 for w in words for ns in [_remap(w["s"] - start, keep)] if ns is not None]
    if mode == "center":
        vf = "[0:v]%scrop=ih*9/16:ih,scale=%d:%d,setsar=1[v]" % (pre, W, H)
    else:
        vf = ("[0:v]%ssplit[a][b];[a]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,boxblur=28:2,eq=brightness=-0.08[bg];"
              "[b]scale=%d:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v]" % (pre, W, H, W, H, W))
    if subs and words:
        n = write_ass(words, start, os.path.join(work, "subs.ass"), mode)
        log("%d subtitle events" % n)
        vf = vf[:-3] + "[v0];[v0]ass=subs.ass[v]"          # relative name: run in work dir, no Windows path escaping
    vf += ";" + audio
    cmd = [ffmpeg(), "-y", "-v", "error", "-ss", "%.3f" % start, "-t", "%.3f" % (end - start), "-i", src,
           "-filter_complex", vf, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", out]
    log("rendering 9:16 (%s%s) %.0f s" % (mode, ", tight" if keep else "", sum(b - a for a, b in keep) if keep else end - start))
    import gpu_worker                                # PC RTX 4070 (NVENC) when it is up, else this laptop
    gpu_worker.run(cmd, lambda: run_local(cmd, "ffmpeg render", cwd=work), cwd=work, filter_files=("subs.ass",) if "subs.ass" in vf else ())
    if os.path.getsize(out) > 49e6:                  # Telegram bots: 50 MB
        small = out[:-4] + "_small.mp4"
        run_local([ffmpeg(), "-y", "-v", "error", "-i", out, "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-c:a", "copy",
                   "-movflags", "+faststart", small], "ffmpeg compress")
        os.replace(small, out)
    return out


# ---------- GTA action montage: the most exciting moments stitched into one 45-60 s reel ----------
MONTAGE_LEN = (45.0, 60.0)
HQ_VENC = ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-level", "4.2", "-b:v", "14M", "-maxrate", "16M",
           "-bufsize", "28M", "-pix_fmt", "yuv420p", "-r", "60"]


def motion_per_second(path, total):
    """Picture change per second (ffmpeg signalstats YDIF on a tiny 2 fps copy) -> z-scores. Long videos: None."""
    np = need("numpy")
    if total > 1200:                                   # > 20 min: audio + scene cuts only (keeps the laptop free)
        return None
    r = subprocess.run([ffmpeg(), "-v", "error", "-i", path, "-an", "-vf",
                        "fps=2,scale=160:-2,signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=-", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=3600, creationflags=NO_WINDOW)
    vals = [float(x) for x in re.findall(r"YDIF=([0-9.]+)", r.stdout or "")]
    if len(vals) < 10:
        return None
    per = np.array([max(vals[i:i + 2]) for i in range(0, len(vals) - 1, 2)])
    return (per - per.mean()) / (per.std() + 1e-6)


def action_segments(path, total, lo=MONTAGE_LEN[0], hi=MONTAGE_LEN[1], smart=True):
    """Score every second (loudness + motion + scene-cut density), take the hottest 5-8 s moments (no overlaps),
    until lo..hi seconds are collected, in story order. -> ([(start, end)], why)"""
    np = need("numpy")
    z = energy_per_second(path)
    n = len(z)
    if total <= hi + 5:
        return [(0.0, total)], {"montage": "whole video (short source)"}
    m = motion_per_second(path, total)
    score = z.copy()
    if m is not None:
        k = min(len(m), n)
        score[:k] += 1.2 * m[:k]                      # explosions / chases / crashes move the picture hard
    if smart:
        try:
            for c in scene_cuts(path, 0, total):
                i = int(c)
                if 0 <= i < n:
                    score[max(0, i - 1):i + 2] += 0.6     # fast cutting = action
        except Exception:
            pass
    sm = np.convolve(score, np.ones(3) / 3, mode="same")
    sm[:3] -= 3; sm[-6:] -= 3                         # skip intro / outro cards
    segs, got = [], 0.0
    for i in np.argsort(sm)[::-1]:
        a, b = max(0.0, i - 3.0), min(total, i + 4.0)
        if any(a < y + 1.5 and b > x - 1.5 for x, y in segs):
            continue
        segs.append((float(a), float(b)))
        got += b - a
        if got >= (lo + hi) / 2:
            break
    segs.sort()
    merged = []
    for a, b in segs:                                  # touching moments become one shot
        if merged and a - merged[-1][1] < 1.0:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    while sum(b - a for a, b in merged) > hi and len(merged) > 1:
        merged.pop(int(np.argmin([sm[int(a):int(b)].mean() for a, b in merged])))
    return merged, {"montage": "%d action moments" % len(merged), "motion": m is not None,
                    "seconds": round(sum(b - a for a, b in merged), 1)}


def render_montage(src, segs, mode, out, work):
    """Stitch the moments (fast seek per moment) -> 1080x1920 @60 fps, 14 Mbps H.264 High, AAC 320k (raw GTA style)."""
    cmd = [ffmpeg(), "-y", "-v", "error"]
    for a, b in segs:
        cmd += ["-ss", "%.3f" % a, "-t", "%.3f" % (b - a), "-i", src]
    parts = "".join("[%d:v]setpts=PTS-STARTPTS,fps=60[v%d];[%d:a]asetpts=PTS-STARTPTS,aresample=48000[a%d];" % (i, i, i, i)
                    for i in range(len(segs)))
    cat = "".join("[v%d][a%d]" % (i, i) for i in range(len(segs))) + "concat=n=%d:v=1:a=1[cv][ca];" % len(segs)
    if mode == "center":
        lay = "[cv]crop=ih*9/16:ih,scale=%d:%d:flags=lanczos,setsar=1[v]" % (W, H)
    else:
        lay = ("[cv]split[x][y];[x]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,boxblur=28:2,eq=brightness=-0.08[bg];"
               "[y]scale=%d:-2:flags=lanczos[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v]" % (W, H, W, H, W))
    cmd += ["-filter_complex", parts + cat + lay + ";[ca]loudnorm=I=-14:TP=-1.5:LRA=11[a]", "-map", "[v]", "-map", "[a]"] + \
        HQ_VENC + ["-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart", out]
    log("rendering action montage: %d moments, %.0f s, 1080x1920@60, 14 Mbps" % (len(segs), sum(b - a for a, b in segs)))
    import gpu_worker                                # PC RTX 4070 (NVENC) when it is up, else this laptop
    gpu_worker.run(cmd, lambda: run_local(cmd, "ffmpeg montage", cwd=work, timeout=5400), cwd=work)
    return out


# ---------- pipeline ----------

def _secs(t):
    if t in (None, ""):
        return None
    p = [float(x) for x in str(t).split(":")]
    return sum(v * 60 ** i for i, v in enumerate(reversed(p)))


def _recycle(path):
    """Protocol: deletions go to the Recycle Bin."""
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile('%s','OnlyErrorDialogs','SendToRecycleBin')"
                    % path.replace("'", "''")], capture_output=True, creationflags=NO_WINDOW)


def _hq(state, status, artifact=None):
    """Pixel HQ telemetry (web_hq/): never breaks the clip."""
    try:
        import hq_telemetry
        hq_telemetry.report("clipper", state, status, artifact=artifact)
    except Exception:
        pass


def friendly_error(msg):
    m = msg.lower()
    for pat, ar in (
        (r"private video|this video is private", "الفيديو خاص (Private)، ما بقدر نزّله."),
        (r"video unavailable|this video is unavailable|has been removed|no longer available|does not exist|404",
         "الفيديو مش موجود أو انحذف. تأكد من الرابط."),
        (r"not available in your country|geo|region", "الفيديو مقفول على بلدك (Region lock)."),
        (r"unsupported url|not a link", "هالرابط مش رابط فيديو بعرفه."),
        (r"premiere|live event|is live|will begin", "هاد بث مباشر أو Premiere لسا ما خلص."),
        (r"copyright", "الفيديو منشال بسبب حقوق النشر."),
        (r"ffmpeg|libass|encoder|conversion failed", "ffmpeg فشل وقت القص/الرندر."),
        (r"unable to download|http error|timed out|connection", "مشكلة نت وقت التحميل، جرّب كمان مرة."),
    ):
        if re.search(pat, m):
            return ar
    return msg[:250]


def clip(src, start=None, end=None, mode="blur", channel="auto", title=None, length="30-60", subs=True,
         route=False, keep_source=False, style="auto", smart=False, tight=False):
    """Returns {"ok", "video", "queue_id", "channel", "start", "end", "why", ...}. Never raises.
    style: auto (raw for the GTA channel, subtitles otherwise) | raw (no burned subtitles) | subs."""
    cid = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
    work = os.path.join(CLIPS, cid)
    os.makedirs(work, exist_ok=True)
    try:
        lo, hi = [float(x) for x in str(length).split("-")] if "-" in str(length) else (30.0, 60.0)
        _hq("active", "Downloading video...")
        path, meta = download(src, work)
        _hq("active", "Finding the highlight...")
        total = probe_duration(path)
        s, e = _secs(start), _secs(end)
        if s is not None or e is not None:
            s = max(0.0, s or 0.0)
            e = min(total, e if e is not None else s + hi)
            if e - s < 3:
                raise ClipError("--start/--end give less than 3 seconds")
            segs, lang = transcribe(path, s, e, work)
            words = [w for x in segs for w in x["words"] if s <= w["s"] < e]
            why = {"manual": True}
            if smart:
                s, e, moved = snap_to_scenes(s, e, scene_cuts(path, max(0, s - 4), min(total, e + 4)), e - s - 4, e - s + 4)
                why["snapped_to_scene_cut"] = moved
        elif channel == "gta" and total >= 75:           # GTA: action montage of the hottest moments (45-60 s)
            _hq("active", "Scoring action moments (sound + motion + cuts)...")
            segs_m, why = action_segments(path, total, smart=True)
            s, e, words, lang = segs_m[0][0], segs_m[-1][1], [], "gta"
        else:
            segs_m = None
            s, e, words, why, lang = find_highlight(path, total, lo, hi, work, smart)
        if s is not None and e is not None and "segs_m" not in locals():
            segs_m = None
        text = " ".join(w["w"] for w in words)
        import publish_manager as pm
        ttl = (title or meta.get("title") or "").strip()[:90]
        ch = channel if channel in ("gta", "main") else pm.detect_channel(" ".join([ttl, meta.get("description", ""), text]))
        style = style if style in ("raw", "subs") else ("raw" if ch == "gta" else "subs")
        burn = subs and style == "subs"
        keep = silence_keep(path, s, e) if tight else None
        if tight:
            why["dead_air_removed_s"] = round((e - s) - sum(b - a for a, b in keep), 1) if keep else 0
        _hq("active", "Rendering 9:16 cut (%s)..." % style)
        if segs_m and len(segs_m) >= 1 and ch == "gta":
            out = render_montage(path, segs_m, mode if mode in ("blur", "center") else "blur", os.path.join(work, "clip.mp4"), work)
        else:
            out = render(path, s, e, words, mode if mode in ("blur", "center") else "blur", os.path.join(work, "clip.mp4"), work,
                         burn, keep)
        qid = pm.queue_add(out, ttl, text, ch, source=meta.get("source"), start=round(s, 1), end=round(e, 1), style=style)
        if not keep_source and path.startswith(work):
            _recycle(path)
        res = {"ok": True, "video": out, "queue_id": qid, "channel": ch, "title": ttl, "start": round(s, 1), "end": round(e, 1),
               "seconds": round(probe_duration(out), 1), "live": bool(meta.get("live")), "style": style, "language": lang, "why": why, "mb": round(os.path.getsize(out) / 1e6, 1)}
        json.dump(res, open(os.path.join(work, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        _hq("done", "Clip ready: %s" % (ttl or cid), artifact=out)
        if route:
            res["route"] = pm.route(qid)
        return res
    except Exception as e:
        res = {"ok": False, "error": str(e)[:500], "work": work}
        _hq("error", friendly_error(str(e)))
        if route:
            try:
                import gold_alert
                if "signed-in account" in str(e):
                    gold_alert.send_telegram("✂️🔞 الفيديو بدو تسجيل دخول (عمر/أعضاء) وما قدرت استعمل كوكيز أي متصفح.\n"
                                             "الحل: سجّل دخول يوتيوب بـ Firefox (أسهل حل)، أو سكّر Edge كلياً وعيد الطلب، "
                                             "أو حط ملف cookies.txt بمجلد Jarvis.")
                else:
                    gold_alert.send_telegram("✂️❌ ما زبط القص: %s\n\n(التفاصيل: %s)" % (friendly_error(str(e)), str(e)[:200]))
            except Exception:
                pass
        return res


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if sys.argv[1:2] == ["--check"]:
        print(json.dumps(check(), ensure_ascii=False, indent=1))
        sys.exit(0)
    if sys.argv[1:2] == ["--job"]:                  # server.ps1 clip_video: UTF-8 JSON args, runs in the background
        j = json.load(open(sys.argv[2], encoding="utf-8-sig"))
        ch = str(j.get("channel") or "auto").lower()
        smart = str(j.get("smart_cuts", "")).lower() in ("1", "true", "yes")
        r = clip(j.get("url", ""), j.get("start") or None, j.get("end") or None, j.get("mode") or "blur",
                 ch if ch in ("gta", "main") else "auto", j.get("title") or None, route=True,
                 style=str(j.get("style") or "auto").lower(), smart=smart, tight=smart)
        json.dump(r, open(sys.argv[2][:-5] + ".result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        sys.exit(0 if r.get("ok") else 1)
    ap = argparse.ArgumentParser(description="long video -> 9:16 short with burned word-by-word subtitles")
    ap.add_argument("src")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--mode", default="blur", choices=["blur", "center"])
    ap.add_argument("--channel", default="auto", choices=["auto", "gta", "main"])
    ap.add_argument("--title")
    ap.add_argument("--len", default="30-60")
    ap.add_argument("--no-subs", action="store_true")
    ap.add_argument("--route", action="store_true", help="send to Telegram with buttons (or auto-publish if AUTO_PUBLISH_MODE=true)")
    ap.add_argument("--keep-source", action="store_true")
    ap.add_argument("--style", default="auto", choices=["auto", "raw", "subs"])
    ap.add_argument("--smart", action="store_true", help="PySceneDetect: action score + snap to scene cuts")
    ap.add_argument("--tight", action="store_true", help="cut out dead air / long pauses")
    a = ap.parse_args()
    r = clip(a.src, a.start, a.end, a.mode, a.channel, a.title, a.len, not a.no_subs, a.route, a.keep_source,
             a.style, a.smart, a.tight)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0 if r.get("ok") else 1)

"""
dialogue_synth.py - multi-voice Arabic dialogue (دوبلاج) for Jarvis, 100% local and free (edge-tts + ffmpeg).

Script format, one line per turn (Latin or Arabic tags, ":" optional after the brackets):
    [teacher]: اهدأ يا بني الصغير ولا تتعجل!
    [kid]: يا معلمي النجدة، تراكمت علي المهام!
    [robot]: أهلاً بالجميع، النظام جاهز للعمل فوراً!
Lines without a tag continue the previous speaker.

Output (in out_dir):  dialogue_final.mp3  (all turns + pauses)
                      dialogue_final.srt  (exact timings, built from the real length of every chunk)
                      dialogue.json       (turns, voices, start/end of every line)

  python dialogue_synth.py demo                      3-character example -> logs\\dialogue\\demo
  python dialogue_synth.py <script.txt> [out_dir]    your own script
  python dialogue_synth.py --check                   check / self-heal edge-tts and ffmpeg
"""
import asyncio, glob, json, os, re, shutil, subprocess, sys, tempfile, wave

HERE = os.path.dirname(os.path.abspath(__file__))
NO_WINDOW = 0x08000000
RATE = 24000                       # edge-tts native sample rate, mono 16-bit everywhere
PAUSE_MS = 400                     # silence between two turns
EDGE_MS = 250                      # silence at the very start and end

# character -> voice + edge-tts rate/pitch + optional ffmpeg filter
VOICES = {
    "adult": {"voice": "ar-SA-HamedNeural", "rate": "+0%", "pitch": "+0Hz"},
    "kid": {"voice": "ar-SA-ZariyahNeural", "rate": "+15%", "pitch": "+10Hz"},
    "woman": {"voice": "ar-SA-ZariyahNeural", "rate": "+0%", "pitch": "+0Hz"},
    "girl": {"voice": "ar-SY-AmanyNeural", "rate": "+5%", "pitch": "+5Hz"},
    "robot": {"voice": "ar-SA-HamedNeural", "rate": "-5%", "pitch": "-8Hz",
              "filter": "aecho=0.8:0.85:12|24:0.35|0.25,highpass=f=250,lowpass=f=3600,acrusher=bits=10:mix=0.25"},
}
ALIASES = {
    "adult": ["teacher", "wise", "narrator", "dad", "father", "man", "grandpa", "معلم", "المعلم", "الأستاذ", "استاذ", "أستاذ",
              "راوي", "الراوي", "حكيم", "الحكيم", "أب", "الأب", "بابا", "جد", "الجد", "رجل"],
    "kid": ["kid", "child", "boy", "son", "طفل", "الطفل", "ولد", "الولد", "ابن", "صبي"],
    "woman": ["woman", "mom", "mother", "lady", "teacher_f", "أم", "الأم", "ماما", "امرأة", "معلمة", "المعلمة"],
    "girl": ["girl", "daughter", "بنت", "البنت", "فتاة", "الفتاة"],
    "robot": ["robot", "ai", "bot", "machine", "computer", "روبوت", "الروبوت", "آلي", "الآلي", "حاسوب"],
}
CHAR_OF = {a.lower(): c for c, names in ALIASES.items() for a in names + [c]}
TAG = re.compile(r"^\s*\[\s*([^\]]{1,30})\s*\]\s*[:：]?\s*(.*)$")


class DialogueError(RuntimeError):
    pass


# ---------- dependencies (self-healing) ----------

def _pip(pkg):
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", pkg], capture_output=True, text=True,
                       timeout=600, creationflags=NO_WINDOW)
    return r.returncode == 0


def ensure_edge_tts():
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        if _pip("edge-tts"):
            import importlib
            importlib.invalidate_caches()
            import edge_tts  # noqa: F401
            return True
    raise DialogueError("edge-tts missing and  pip install edge-tts  failed")


_FFMPEG = None


def ffmpeg():
    """ffmpeg on PATH -> winget install folder -> imageio-ffmpeg (pip, bundled binary)."""
    global _FFMPEG
    if _FFMPEG:
        return _FFMPEG
    cand = shutil.which("ffmpeg") or next(iter(sorted(glob.glob(os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe")), reverse=True)), None)
    if not cand:
        try:
            import imageio_ffmpeg
        except ImportError:
            if not _pip("imageio-ffmpeg"):
                raise DialogueError("ffmpeg not found and  pip install imageio-ffmpeg  failed")
            import imageio_ffmpeg
        cand = imageio_ffmpeg.get_ffmpeg_exe()
    _FFMPEG = cand
    return cand


def check():
    out = {}
    try:
        ensure_edge_tts()
        import edge_tts
        out["edge_tts"] = getattr(edge_tts, "__version__", "ok")
    except Exception as e:
        out["edge_tts"] = "ERROR: %s" % e
    try:
        out["ffmpeg"] = ffmpeg()
    except Exception as e:
        out["ffmpeg"] = "ERROR: %s" % e
    out["ok"] = not any(str(v).startswith("ERROR") for v in out.values())
    return out


# ---------- parsing ----------

def parse(script):
    """-> [{"char": "kid", "tag": "kid", "text": "..."}]. Unknown tags speak with the adult voice."""
    turns = []
    for raw in str(script or "").replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            continue
        m = TAG.match(line)
        if m:
            tag, text = m.group(1).strip(), m.group(2).strip()
            if text:
                turns.append({"tag": tag, "char": CHAR_OF.get(tag.lower(), "adult"), "text": text})
        elif turns:
            turns[-1]["text"] += " " + line
        else:
            turns.append({"tag": "narrator", "char": "adult", "text": line})
    return turns


def is_dialogue(script):
    """True when the script has at least two tagged lines (used by the MPT dispatcher)."""
    return sum(1 for l in str(script or "").splitlines() if TAG.match(l.strip())) >= 2


# ---------- audio ----------

def _run(cmd, what):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise DialogueError("%s failed: %s" % (what, (r.stderr or r.stdout).strip()[-300:]))


async def _tts(text, v, mp3):
    import edge_tts
    await edge_tts.Communicate(text, v["voice"], rate=v["rate"], pitch=v["pitch"]).save(mp3)


def synth_line(text, char, wav, tries=3):
    """One turn -> mono 24 kHz 16-bit WAV (exact length known from the header)."""
    v = VOICES.get(char, VOICES["adult"])
    mp3 = wav[:-4] + ".mp3"
    err = None
    for _ in range(tries):
        try:
            asyncio.run(_tts(text, v, mp3))
            if os.path.exists(mp3) and os.path.getsize(mp3) > 1000:
                break
        except Exception as e:
            err = e
    else:
        raise DialogueError("edge-tts gave no audio for %s line (%s)" % (char, err or "empty file"))
    # trim edge-tts' own lead/tail silence so PAUSE_MS is the real gap and subtitle times are tight
    trim = "silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse"
    af = trim + ("," + v["filter"] if v.get("filter") else "")
    _run([ffmpeg(), "-y", "-loglevel", "error", "-i", mp3, "-af", af, "-ac", "1", "-ar", str(RATE), "-sample_fmt", "s16", wav],
         "ffmpeg (%s)" % char)


def _frames(path):
    with wave.open(path, "rb") as w:
        if w.getframerate() != RATE or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise DialogueError("unexpected wav format in %s" % path)
        return w.readframes(w.getnframes())


def _silence(ms):
    return b"\x00\x00" * int(RATE * ms / 1000)


# ---------- subtitles ----------

def _ts(sec):
    ms = int(round(sec * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def _cues(text, start, end, max_words=7):
    """Split one turn into short cues; time shared by character count (speech speed is ~constant per line)."""
    words = text.split()
    parts = [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)] or [text]
    total = sum(len(p) for p in parts) or 1
    out, t = [], start
    for p in parts:
        d = (end - start) * len(p) / total
        out.append((t, t + d, p))
        t += d
    return out


def build(script, out_dir=None, pause_ms=PAUSE_MS):
    """Script -> dialogue_final.mp3 + dialogue_final.srt + dialogue.json. Returns a result dict (never raises)."""
    try:
        turns = parse(script)
        if not turns:
            raise DialogueError("no lines found - use  [character]: text  one per line")
        ensure_edge_tts()
        out_dir = os.path.abspath(out_dir or os.path.join(HERE, "logs", "dialogue", "last"))
        os.makedirs(out_dir, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="dlg_", dir=out_dir)
        pcm, t, cues = bytearray(_silence(EDGE_MS)), EDGE_MS / 1000.0, []
        for i, turn in enumerate(turns):
            wav = os.path.join(tmp, "%02d_%s.wav" % (i, turn["char"]))
            synth_line(turn["text"], turn["char"], wav)
            data = _frames(wav)
            dur = len(data) / 2 / RATE
            turn.update(voice=VOICES[turn["char"]]["voice"], start=round(t, 3), end=round(t + dur, 3))
            cues += _cues(turn["text"], t, t + dur)
            pcm += data
            t += dur
            pcm += _silence(pause_ms if i < len(turns) - 1 else EDGE_MS)
            t += (pause_ms if i < len(turns) - 1 else EDGE_MS) / 1000.0
        final_wav = os.path.join(tmp, "dialogue_final.wav")
        with wave.open(final_wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(bytes(pcm))
        mp3 = os.path.join(out_dir, "dialogue_final.mp3")
        _run([ffmpeg(), "-y", "-loglevel", "error", "-i", final_wav, "-c:a", "libmp3lame", "-b:a", "128k", mp3], "ffmpeg (mp3)")
        srt = os.path.join(out_dir, "dialogue_final.srt")
        with open(srt, "w", encoding="utf-8") as f:
            for n, (a, b, txt) in enumerate(cues, 1):
                f.write("%d\n%s --> %s\n%s\n\n" % (n, _ts(a), _ts(b), txt))
        info = {"audio": mp3, "subtitles": srt, "duration": round(len(pcm) / 2 / RATE, 2), "turns": turns,
                "text": " ".join(x["text"] for x in turns)}
        json.dump(info, open(os.path.join(out_dir, "dialogue.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        shutil.rmtree(tmp, ignore_errors=True)
        info["ok"] = True
        return info
    except Exception as e:
        return {"ok": False, "error": str(e)}


DEMO = """[teacher]: اهدأ يا بني الصغير ولا تتعجل!
[kid]: يا معلمي النجدة، تراكمت علي المهام!
[robot]: أهلاً بالجميع، النظام جاهز للعمل فوراً!"""


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    if a[0] == "--check":
        r = check()
    elif a[0] == "demo":
        r = build(DEMO, a[1] if len(a) > 1 else os.path.join(HERE, "logs", "dialogue", "demo"))
    else:
        r = build(open(a[0], encoding="utf-8").read(), a[1] if len(a) > 1 else None)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0 if r.get("ok") else 1)

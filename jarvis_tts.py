"""
jarvis_tts.py - Hybrid bilingual (Arabic + English) text-to-speech for the Jarvis Telegram bot.

Tier logic (saves ElevenLabs credit, never gets stuck):
  * MANAGERS (jarvis, lucy, layla, nour, maya, rania, neo) -> ElevenLabs eleven_multilingual_v2 (premium, bilingual),
    with their own picked voice. Falls back to the free voice automatically on any error / quota / missing key.
  * ROBOTS and notifications -> edge-tts free voices only (never spend ElevenLabs credit on them).
  * Language is auto-detected per text (Arabic script -> Arabic voice, else English).

Keys live in .env on the LAPTOP only (ELEVENLABS_API_KEY). Nothing here ever runs or stores anything on the PC.
The ElevenLabs key is read from the environment / .env and is never logged or returned.

  synth(text, agent="jarvis") -> path to an mp3 (ElevenLabs or edge), or None.
  python jarvis_tts.py "<text>" [agent]      quick test (writes an mp3, prints the engine used)
"""
import os, subprocess, sys, tempfile, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
EL_MODEL = "eleven_multilingual_v2"
EL_URL = "https://api.elevenlabs.io/v1/text-to-speech/%s"

# Suggested ElevenLabs voices (default library IDs, all strong on Arabic + English in multilingual_v2):
#   jarvis = Daniel  (deep, calm, authoritative)      lucy   = Rachel    (warm, confident right hand)
#   layla  = Charlotte (warm, professional)           rania  = Matilda   (formal, official)
#   nour   = Sarah    (clear, professional analyst)   maya   = Lily      (younger, energetic)
#   neo    = Adam     (serious, technical)
VOICES = {
    "jarvis": {"el": "onwK4e9ZLuTAKqWW03F9", "g": "m", "name": "Daniel"},
    "lucy":   {"el": "21m00Tcm4TlvDq8ikWAM", "g": "f", "name": "Rachel"},
    "layla":  {"el": "XB0fDUnXU5powFXDhCwa", "g": "f", "name": "Charlotte"},
    "rania":  {"el": "XrExE9yKIg1WjnnlVkGX", "g": "f", "name": "Matilda"},
    "nour":   {"el": "EXAVITQu4vr4xnSDxMaL", "g": "f", "name": "Sarah"},
    "maya":   {"el": "pFZP5JQG7iQjIQuC4Bku", "g": "f", "name": "Lily"},
    "neo":    {"el": "pNInz6obpgDQGcFmaJgB", "g": "m", "name": "Adam"},
}
# Free edge-tts voices (robots, notifications, and the fallback for every manager):
EDGE = {"ar": {"m": "ar-SA-HamedNeural", "f": "ar-SA-ZariyahNeural"},
        "en": {"m": "en-US-GuyNeural", "f": "en-US-AriaNeural"}}

_EL_DEAD = [False]        # set once the key is rejected / out of credit this run -> stop retrying, use free voices


def _env(name):
    v = os.environ.get(name)
    if v:
        return v.strip()
    try:
        for line in open(os.path.join(HERE, ".env"), encoding="utf-8"):
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def lang_of(text):
    return "ar" if any("؀" <= c <= "ۿ" for c in str(text or "")) else "en"


def _el_enabled():
    return (not _EL_DEAD[0]) and bool(_env("ELEVENLABS_API_KEY")) and _env("ELEVENLABS_DISABLE").lower() not in ("1", "true", "yes")


def _elevenlabs(text, voice_id, out_mp3):
    """ElevenLabs multilingual TTS -> mp3. Returns path on success, None on any failure (caller falls back to edge)."""
    key = _env("ELEVENLABS_API_KEY")
    if not key:
        return None
    import json
    body = json.dumps({"text": text[:2500], "model_id": EL_MODEL,
                       "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.3}}).encode("utf-8")
    req = urllib.request.Request(EL_URL % voice_id, data=body, method="POST",
                                 headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        if len(data) < 500:
            return None
        open(out_mp3, "wb").write(data)
        return out_mp3
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429) or e.code >= 500:   # bad/expired key, quota, rate limit -> give up on EL this run
            _EL_DEAD[0] = True
        print("elevenlabs: HTTP %s (falling back to free voice)" % e.code, flush=True)
        return None
    except Exception as e:
        print("elevenlabs:", str(e)[:120], flush=True)
        return None


def _edge(text, voice, out_mp3):
    try:
        subprocess.run(["edge-tts", "--voice", voice, "--text", text[:2000], "--write-media", out_mp3],
                       capture_output=True, timeout=120, creationflags=NO_WINDOW)
        return out_mp3 if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 500 else None
    except Exception as e:
        print("edge-tts:", str(e)[:120], flush=True)
        return None


def synth(text, agent="jarvis", out_mp3=None, prefer_free=False):
    """Pick the voice for `agent`, speak `text` in its own language. -> {path, engine, voice, lang} or None."""
    text = str(text or "").strip()
    if not text:
        return None
    lang = lang_of(text)
    out_mp3 = out_mp3 or os.path.join(tempfile.mkdtemp(prefix="jtts_"), "v.mp3")
    v = VOICES.get(str(agent or "").lower())
    # managers -> ElevenLabs first (unless forced free / disabled / dead); robots -> free only
    if v and not prefer_free and _el_enabled():
        p = _elevenlabs(text, v["el"], out_mp3)
        if p:
            return {"path": p, "engine": "elevenlabs", "voice": v["name"], "lang": lang}
    g = v["g"] if v else "m"
    ev = EDGE[lang][g]
    p = _edge(text, ev, out_mp3)
    return {"path": p, "engine": "edge-tts", "voice": ev, "lang": lang} if p else None


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    a = sys.argv[1:]
    txt = a[0] if a else "مرحباً يامن، أنا جارفيس. كل الأنظمة تعمل."
    agent = a[1] if len(a) > 1 else "jarvis"
    r = synth(txt, agent)
    import json
    print(json.dumps({k: v for k, v in (r or {}).items() if k != "path"} | {"path": (r or {}).get("path")}, ensure_ascii=False, indent=1))

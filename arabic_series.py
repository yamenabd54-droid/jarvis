"""
arabic_series.py - account 3: Arabic cinematic short series (drama / thriller), 5-part arcs, 45-60 s per part.

  Script   local Qwen (Ollama, motion_studio.llm_json) writes the whole 5-part arc in Arabic: hook in the first 3 s,
           story, twist, a cliffhanger that forces the next part, a comment question, fixed CTA.
  Voice    ar-SA-HamedNeural (Microsoft neural voice via MoneyPrinterTurbo's edge-tts) + Arabic subtitles.
  Visuals  Higgsfield (higgsfield_bridge) when Yamen unlocks it; until then local MoneyPrinterTurbo stock footage.
  Publish  channel "arabic" -> own Telegram card + buttons, own IG session, own TikTok cookies. Only on Yamen's tap.

Nothing runs by itself: only the HQ ⚡ button / render_now.py arabic starts a part.

  python arabic_series.py status | plan [idea] | next
"""
import datetime, json, os, re, sys, threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

VAULT = os.path.join(HERE, "series", "arabic_series_vault.json")
AGENT = "arabic"                                   # the HQ render bot of the Arabic studio
PARTS = 5
WORDS = (95, 125)                                  # Hamed speaks ~2 Arabic words/s -> ~48-62 s
CTA = "تابعنا، الجزء الجاي بيكشف كل شي."
TAGS = "#مسلسل #قصص #دراما #تشويق #قصة_قصيرة #مسلسلات_قصيرة"
_lock = threading.Lock()

OUTLINE_SYSTEM = (
    "أنت كاتب مسلسلات عربية قصيرة (دراما وتشويق). خطّط قصة واحدة من %d أجزاء. الشخصيات والأحداث خيالية بالكامل "
    "(لا أشخاص حقيقيين، لا سياسة، لا عنف تفصيلي). أعد JSON فقط: {\"title\": \"اسم المسلسل\", "
    "\"characters\": \"الأبطال بسطر واحد\", \"beats\": [\"الجزء ١ بجملتين: شو بيصير وشو السر اللي بينكشف آخره\", "
    "\"الجزء ٢ ...\", \"الجزء ٣ ...\", \"الجزء ٤ ...\", \"الجزء ٥ (النهاية)\"]} - بالضبط %d عناصر بـ beats."
) % (PARTS, PARTS)

EPISODE_SYSTEM = (
    "أنت كاتب تعليق صوتي لمسلسل عربي قصير على الريلز. اكتب جزءاً واحداً مدته 45-60 ثانية: بين %d و %d كلمة بالمجموع. "
    "عربية فصحى بسيطة وحيّة، جمل قصيرة، بلا أي كلمة إنجليزية ولا أرقام لاتينية ولا رموز. أعد JSON فقط: "
    "{\"hook\": \"جملة صادمة قصيرة لأول 3 ثواني\", \"story\": \"القصة بالتفصيل: مكان، شخصيات، توتر، 60-80 كلمة\", "
    "\"twist\": \"تحويلة مفاجئة\", \"cliffhanger\": \"قفلة معلّقة تجبر المشاهد ينتظر الجزء التالي\", "
    "\"question\": \"سؤال للتعليقات\", \"terms\": [\"3-5 English stock-footage search terms\"], "
    "\"visual\": \"one English cinematic shot description\"}"
) % WORDS


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def load():
    try:
        return json.load(open(VAULT, encoding="utf-8"))
    except (OSError, ValueError):
        return {"arcs": [], "parts": []}


def save(v):
    os.makedirs(os.path.dirname(VAULT), exist_ok=True)
    tmp = VAULT + ".tmp"
    json.dump(v, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, VAULT)


_LATIN = re.compile(r"[A-Za-z0-9@#_/\\]+")


def _clean(t):
    return re.sub(r"\s+", " ", _LATIN.sub(" ", str(t or ""))).strip()


def script_of(p):
    return " ".join(x for x in (_clean(p.get("hook")), _clean(p.get("story")), _clean(p.get("twist")),
                                _clean(p.get("cliffhanger")), _clean(p.get("question")), CTA) if x)


def plan_arc(idea=""):
    """Pass 1: local Qwen plans the 5-part arc (title + one beat per part). Scripts are written per part at render time."""
    import motion_studio as ms
    hq.report("architect", "active", "Arabic series: planning a 5-part arc")
    user = ("فكرة المسلسل: %s" % idea) if idea else "اختار فكرة جديدة تشويقية (غموض، عائلة، سر قديم، خيانة، اختفاء)."
    d = None
    for _ in range(3):
        try:
            d = ms.llm_json(OUTLINE_SYSTEM, user, timeout=600)
        except Exception as e:
            hq.report("architect", "error", "Arabic arc: Qwen failed: %s" % str(e)[:80])
            return None
        beats = [_clean(x) for x in (d.get("beats") or []) if _clean(x)] if isinstance(d, dict) else []
        if len(beats) >= PARTS:
            break
        d = None
    if not d:
        hq.report("architect", "idle", "Arabic arc: Qwen gave no usable outline")
        return None
    title = _clean(d.get("title")) or "مسلسل بلا اسم"
    arc_id = datetime.datetime.now().strftime("ar%Y%m%d%H%M%S")
    with _lock:
        v = load()
        v["arcs"].append({"id": arc_id, "title": title, "idea": idea[:200], "characters": _clean(d.get("characters")),
                          "beats": beats[:PARTS], "at": _now()})
        for k, beat in enumerate(beats[:PARTS], 1):
            v["parts"].append({"id": "%s_%d" % (arc_id, k), "arc": arc_id, "arc_title": title, "part": k, "beat": beat,
                               "status": "ready", "at": _now()})
        save(v)
    hq.report("architect", "done", "Arabic arc planned: %s" % title[:50])
    return title


def _nwords(t):
    return len(str(t or "").split())


def write_part(p):
    """Pass 2: the full 45-60 s script of one part (Qwen), expanded once more when it comes out too short."""
    import motion_studio as ms
    arc = next((a for a in load()["arcs"] if a["id"] == p["arc"]), {})
    beats = arc.get("beats") or []
    user = ("المسلسل: %s\nالأبطال: %s\nخطة الأجزاء:\n%s\n\nاكتب الجزء %d من %d فقط: %s" % (
        p["arc_title"], arc.get("characters", ""), "\n".join("%d) %s" % (i, b) for i, b in enumerate(beats, 1)),
        p["part"], PARTS, p["beat"]))
    if p["part"] == PARTS:
        user += "\nهاد الجزء الأخير: القفلة بتكون نهاية قوية بدل التعليق."
    hq.report("architect", "active", "Arabic series: writing part %d/%d" % (p["part"], PARTS))
    best = None
    for _ in range(3):
        e = ms.llm_json(EPISODE_SYSTEM, user, timeout=600)
        if not isinstance(e, dict):
            continue
        n = _nwords(script_of(e))
        if best is None or abs(n - sum(WORDS) / 2) < abs(_nwords(script_of(best)) - sum(WORDS) / 2):
            best = e
        if WORDS[0] <= n <= WORDS[1] + 15:
            break
        user += "\n\nالنسخة السابقة كانت %d كلمة. لازم %d-%d كلمة: %s القصة." % (n, WORDS[0], WORDS[1], "طوّل" if n < WORDS[0] else "اختصر")
    if not best:
        raise RuntimeError("Qwen wrote no usable script for part %d" % p["part"])
    terms = [str(x).strip() for x in (best.get("terms") or []) if re.fullmatch(r"[A-Za-z ,'-]{3,40}", str(x).strip())][:5]
    upd = {"script": script_of(best), "question": _clean(best.get("question")), "visual": str(best.get("visual") or "")[:300],
           "terms": terms or ["dark alley night", "rain window", "old house", "mysterious man", "city night"],
           "words": _nwords(script_of(best))}
    mark(p["id"], p.get("status", "ready"), **upd)
    p.update(upd)
    hq.report("architect", "done", "Arabic part %d/%d written (%d words)" % (p["part"], PARTS, upd["words"]))
    return p


def caption(p):
    return "%s · الجزء %d/%d\n\n%s\n\n%s" % (p["arc_title"], p["part"], PARTS, p.get("question") or "شو رأيك؟ 👇", TAGS)


def next_ready():
    v = load()
    for p in v["parts"]:                          # parts in order: never part 3 before part 2 of the same arc
        if p.get("status") == "ready":
            return p
    return None


def mark(pid, status, **kw):
    with _lock:
        v = load()
        for p in v["parts"]:
            if p["id"] == pid:
                p.update(status=status, **kw)
        save(v)


def render(p):
    """One part -> MPT render (Arabic voice + subtitles) -> publish queue channel 'arabic' -> Telegram card. Never publishes."""
    import higgsfield_bridge as hb
    import local_video_generator as lvg
    if not p.get("script"):
        write_part(p)
    mark(p["id"], "rendering", started=_now())
    hs = hb.status()
    hq.report(AGENT, "active", "Rendering %s · part %d/%d (%s)" % (p["arc_title"][:30], p["part"], PARTS,
                                                                  "Higgsfield" if hs["ready"] else "local MPT"))
    r = lvg.generate_video(p["script"], channel="arabic", terms=p["terms"], lang="ar",
                           title="%s · الجزء %d/%d" % (p["arc_title"], p["part"], PARTS),
                           extra={"caption": caption(p), "series_part": p["id"], "part_tag": "%d/%d" % (p["part"], PARTS)},
                           route=False)
    if r.get("ok"):
        mark(p["id"], "finishing", qid=r.get("queue_id"), video=r.get("video"))

        def heavy():                               # FORGE lane: MPT is free for the next job while the GPU finishes this one
            fin = finish(r["video"])               # 1080x1920@60 grade on the PC RTX 4070 (laptop when the PC is off)
            import publish_manager as pm
            pm.route(r["queue_id"])                # Telegram preview + account-3 buttons, publishing only on Yamen's tap
            mark(p["id"], "rendered", finish=fin)
            hq.report(AGENT, "done", "Ready for your tap: %s %d/%d" % (p["arc_title"][:30], p["part"], PARTS), artifact=r.get("video"))
        threading.Thread(target=heavy, name="arabic_finish").start()      # non-daemon: the process waits for it
        r["finish"] = "queued on FORGE"
    else:
        mark(p["id"], "ready", last_error=str(r.get("error"))[:200])
        hq.report(AGENT, "error", "Arabic render failed: %s" % str(r.get("error"))[:100])
    return r


def finish(video):
    """Cinema finish of an MPT reel: 1080x1920 @60fps, light grade + vignette, 14 Mbps, loudness -14 LUFS. -> 'remote'/'local'/error."""
    import subprocess, motion_studio as ms, gpu_worker
    out = video[:-4] + "_cine.mp4"
    cmd = [ms._ffmpeg(), "-y", "-v", "error", "-i", video,
           "-vf", "scale=1080:1920:flags=lanczos,eq=contrast=1.06:saturation=1.08:brightness=-0.02,vignette=PI/6,fps=60,format=yuv420p",
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "medium", "-b:v", "14M", "-maxrate", "16M",
           "-bufsize", "28M", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart", out]
    hq.report(AGENT, "active", "Cinema finish (1080x1920@60)...")
    try:
        how = gpu_worker.run(cmd, lambda: subprocess.run(cmd, check=True, capture_output=True, creationflags=0x00004000 | 0x08000000))
        if os.path.exists(out) and os.path.getsize(out) > 50000:
            os.replace(out, video)
            hq.report(AGENT, "active", "Cinema finish done on %s" % ("PC RTX 4070" if how == "remote" else "laptop"))
            return how
        return "no output"
    except Exception as e:
        return "skipped: %s" % str(e)[:150]


def run_next(idea=""):
    """HQ ⚡ (Arabic studio): render the next ready part; empty vault -> write a new arc first."""
    p = next_ready()
    if not p:
        if not plan_arc(idea):
            return {"ok": False, "text": "Qwen ما قدر يكتب مسلسل هلأ"}
        p = next_ready()
    r = render(p)
    return {"ok": bool(r.get("ok")), "text": ("🎭 جاهز: %s %d/%d" % (p["arc_title"], p["part"], PARTS)) if r.get("ok")
            else "❌ %s" % r.get("error")}


def state():
    import higgsfield_bridge as hb
    v = load()
    cnt = {}
    for p in v["parts"]:
        cnt[p.get("status")] = cnt.get(p.get("status"), 0) + 1
    cur = next((p for p in v["parts"] if p.get("status") == "rendering"), None)
    return {"arcs": len(v["arcs"]), "ready": cnt.get("ready", 0), "rendered": cnt.get("rendered", 0),
            "rendering": ("%s %d/%d" % (cur["arc_title"], cur["part"], PARTS)) if cur else "", "higgs": hb.status()}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    cmd = a[0] if a else "status"
    if cmd == "plan":
        print(plan_arc(" ".join(a[1:])))
    elif cmd == "next":
        print(json.dumps(run_next(" ".join(a[1:])), ensure_ascii=False))
    else:
        print(json.dumps(state(), ensure_ascii=False, indent=1))

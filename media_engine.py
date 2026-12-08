"""
media_engine.py - Jarvis Autonomous Media Engine for account 2 (@cybe.rch). Runs inside the Telegram bot.

  Trend & Research Agent  once a day (and whenever the vault runs low): reads public, read-only headline feeds
                          (Hacker News top stories, Reddit r/Futurology + r/cyberpunk top of the day) for fresh tech /
                          sci-fi angles, then the LOCAL Qwen (Ollama) writes complete English episodes:
                            [0-3 s] scroll-stopping hook (voice + on-screen text)
                            [3-40 s] fast cinematic story          [40-50 s] shock ending + follow CTA
                            3 Higgsfield-ready scene prompts (moving camera + cinema standards), caption, tags,
                            stock-footage terms, soundtrack mood.
                          Checked: English only, 85-125 spoken words (~30-50 s), hook <= 9 words.
                          Saved to series/autonomous_ideas_vault.json (status ready -> queued -> rendered / rejected).
  Producer                keeps the niche render queue fed: max DAILY_RENDERS per day, one at a time, never during a
                          GTA render, timed so new reels land in Telegram before the Western evening peak.
                          Same pipeline as the series: bgm_forge soundtrack -> Motion Director -> MPT -> cinema export
                          (1080x1920@60, word-timed subtitles, ducked BGM) -> Telegram card with the 4 buttons.
  Learning                every rejected reel (❌ button) is stored as feedback; the next idea batch is told to avoid
                          those angles; ideas already used are never repeated.

Never publishes (Yamen's tap only), never installs or downloads code, only local models (CLAUDE.md).

  python media_engine.py ideas [n]     write n new episodes into the vault now
  python media_engine.py vault         show the vault
  python media_engine.py feed          queue the next ready episode now (if the quota allows)
"""
import datetime, hashlib, json, os, random, re, sys, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

VAULT = os.path.join(HERE, "series", "autonomous_ideas_vault.json")
DAILY_RENDERS = 3                 # reels per day for account 2
MIN_READY = 2                     # refill (one new 5-part arc) when fewer ready parts are left
RENDER_HOURS = range(8, 23)       # produce during the day so cards are waiting before the US / EU evening peak
UA = "JarvisMediaEngine/1.0 (local research bot)"
_lock = threading.Lock()
_AR = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
HANDLE = "@cybe.rch"
CTA_LINE = "Follow @cybe.rch for the next leak."   # fixed closing line of every episode
WORDS = (115, 145)                 # spoken words: Andrew @0.95 speaks ~2.45 words/s -> ~47-59 s (window 45-60 s)
CYBER = re.compile(r"(?i)cyberpunk|neon|hologram|robot|mech|drone|sci.?fi|futuristic|cyborg|android")
CYBER_TERMS = ["cyberpunk city", "cyberpunk street", "cyberpunk robot", "neon drone", "hologram interface",
               "cyberpunk mech", "futuristic hud", "cyberpunk alley"]
BGM_BY_MOOD = {"tense": 1, "rain": 2, "industrial": 3, "eerie": 4, "hacker": 5, "chase": 6, "action": 7,
               "hopeful": 8, "countdown": 9, "calm": 10}


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def load():
    try:
        return json.load(open(VAULT, encoding="utf-8"))
    except Exception:
        return {"ideas": [], "feedback": [], "trends": {}, "renders": {}}


def save(v):
    os.makedirs(os.path.dirname(VAULT), exist_ok=True)
    tmp = VAULT + ".tmp"
    json.dump(v, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for _i in range(10):                     # the bot and a CLI run may write at the same moment (Windows lock)
        try:
            os.replace(tmp, VAULT)
            return
        except PermissionError:
            __import__("time").sleep(0.2)
    os.replace(tmp, VAULT)


# ---------- Trend & Research Agent (public read-only feeds) ----------

def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def trends(limit=24):
    """Fresh tech / sci-fi headlines. -> list of short strings (empty if offline)."""
    out = []
    try:
        ids = _get("https://hacker-news.firebaseio.com/v0/topstories.json")[:15]
        for i in ids:
            t = _get("https://hacker-news.firebaseio.com/v0/item/%d.json" % i, 10).get("title")
            if t:
                out.append(t)
    except Exception as e:
        print("media_engine: HN feed:", e, flush=True)
    for sub in ("Futurology", "cyberpunk"):
        try:
            d = _get("https://www.reddit.com/r/%s/top.json?t=day&limit=8" % sub)
            out += [c["data"]["title"] for c in d["data"]["children"] if not c["data"].get("over_18")]
        except Exception as e:
            print("media_engine: reddit %s:" % sub, e, flush=True)
    return [re.sub(r"\s+", " ", t)[:140] for t in out if not _AR.search(t)][:limit]


# ---------- Qwen episode writer ----------

HOOK_FORMULAS = [
    "a forbidden fact the Corp hides ('Your dreams are rented, not yours.')",
    "a countdown or deadline ('In 9 minutes, my implant self-destructs.')",
    "a confession ('I deleted my own name from the grid.')",
    "a direct accusation of the viewer's phone / feed ('This video was approved by an AI. Watch closely.')",
    "an impossible number ('2 billion people woke up with the same memory.')",
    "a warning ('If you can read this, they already scanned your face.')",
]

SYSTEM = (
    "You are the head writer of @cybe.rch, a viral English Instagram/TikTok channel: Cyberpunk Dark Corporate "
    "Dystopia in 2050 (Western sci-fi noir: Mega-Corps, neural implants, rogue AIs, surveillance, debt, the underground "
    "resistance). Voice: a cold, clever first-person survivor's log, Blade Runner meets Black Mirror. Every line must earn the "
    "next second: concrete sensory detail, one surprising idea, rising stakes, zero filler, no cliches like 'in a world where'. "
    "Write ONE standalone 30-50 second episode, inspired by a real tech headline when given. Reply ONLY with JSON: {"
    "\"title\": 3-6 words, "
    "\"on_screen\": the hook text on screen, max 8 words, "
    "\"vo_hook\": the first spoken line, max 12 words, built on this hook formula: %s, "
    "\"beats\": [9 story sentences, EACH 11-14 words: a chase or escape, one short line of dialogue in quotes, "
    "concrete places, sounds and neon light, rising tension], "
    "\"cta\": a shocking twist sentence (8-14 words) that reframes everything, then ONE short question that makes viewers comment (e.g. 'Would you unplug?'); no follow line, it is added for you, "
    "\"caption\": one punchy English caption line, "
    "\"tags\": [5 CamelCase hashtags without #], "
    "\"terms\": [5 stock-footage search terms, 2-3 words, each must contain cyberpunk, neon, hologram, robot, mech or drone], "
    "\"scenes\": [3 objects {\"prompt\": a detailed 9:16 cinematic shot description, \"camera\": tracking / orbit / dive / push-in / crane move}], "
    "\"mood\": one of tense, rain, industrial, eerie, hacker, chase, action, hopeful, countdown, calm}. "
    "English only, no emojis in the spoken lines, no Arabic, no historical settings, no real people or brands."
)


def memory_prompt(v=None):
    """Context memory: what Yamen approved (more like this) and rejected (never again)."""
    v = v or load()
    liked = [i for i in v["ideas"] if i.get("status") == "published"][-8:]
    hated = v.get("feedback", [])[-15:]
    used = [i["title"] for i in v["ideas"]][-30:]
    out = []
    if liked:
        out.append("Yamen APPROVED these hooks, write in this spirit (do not copy): " + " | ".join(i["vo_hook"] for i in liked))
    if hated:
        out.append("Yamen REJECTED these, avoid their angle and style: " + " | ".join(f["title"] for f in hated))
    if used:
        out.append("Already used titles, never repeat the plot: " + "; ".join(used))
    return "\n".join(out)


def _expand_story(e, need):
    """A small local model writes short. Second, focused pass: lengthen only the story to the target."""
    import motion_studio as ms
    want = max(60, need)
    d = ms.llm_json("You expand short noir story text. Reply ONLY with JSON {\"beats\": [9 sentences]}. Each sentence 10-13 "
                    "words. Keep every fact, add a chase, one short line of dialogue in quotes, concrete sounds, neon light "
                    "and stakes. Do not write the ending. English only.",
                    "Hook: %s\nStory so far: %s\nEnding that must follow: %s\nWrite %d+ words in total."
                    % (e["vo_hook"], e["story"], e["cta"], want), timeout=600)
    beats = d.get("beats") if isinstance(d, dict) else None
    if isinstance(beats, list) and beats:
        e["story"] = " ".join(str(x).strip() for x in beats if str(x).strip())
    return e


def _words(t):
    return len(re.findall(r"[A-Za-z0-9']+", t or ""))


def check_episode(e):
    """-> list of problems (empty = good)."""
    p = []
    for k in ("title", "on_screen", "vo_hook", "story", "cta", "caption"):
        if not str(e.get(k) or "").strip():
            p.append("missing " + k)
    blob = json.dumps(e, ensure_ascii=False)
    if _AR.search(blob):
        p.append("arabic")
    total = _words(e.get("vo_hook")) + _words(e.get("story")) + _words(e.get("cta"))
    if not WORDS[0] <= total <= WORDS[1]:
        p.append("spoken words %d (want %d-%d for 45-60 s)" % (total, WORDS[0], WORDS[1]))
    if _words(e.get("on_screen")) > 9:
        p.append("on-screen hook too long")
    if len(e.get("scenes") or []) < 3:
        p.append("needs 3 scenes")
    return p


def write_episode(headline="", avoid=(), memory=""):
    import random as _r
    import motion_studio as ms                       # local-only Ollama call (cloud models refused)
    user = ("Headline for inspiration: %s\n" % headline if headline else "") + (memory or "") + \
           ("\nAlso avoid: %s" % "; ".join(list(avoid)[-10:]) if avoid else "")
    system = SYSTEM % _r.choice(HOOK_FORMULAS)
    last = None
    for _ in range(3):
        e = ms.llm_json(system, user or "Write a fresh episode.", timeout=600)
        e = {k: e.get(k) for k in ("title", "on_screen", "vo_hook", "beats", "story", "cta", "caption", "tags", "terms", "scenes", "mood")}
        st = e.pop("beats", None) or e.get("story")
        e["story"] = " ".join(str(x).strip() for x in st if str(x).strip()) if isinstance(st, list) else str(st or "")
        twist = re.sub(r"(?i)\s*follow\b[^.!?]*[.!?]?", "", str(e.get("cta") or "")).strip()
        e["cta"] = (twist + " " + CTA_LINE).strip()     # fixed closing line, always the account handle
        tot = lambda: _words(e.get("vo_hook")) + _words(e["story"]) + _words(e["cta"])
        if e.get("vo_hook") and twist:
            for _x in range(3):                       # lengthen just the story (Qwen 7B writes ~50 words)
                if tot() >= WORDS[0]:
                    break
                e = _expand_story(e, WORDS[0] + 8 - _words(e["vo_hook"]) - _words(e["cta"]))
        if twist and twist in e["story"]:             # the expander likes to repeat the ending: say it once
            e["story"] = e["story"].replace(twist, "").strip()
        e["story"] = re.sub(r"(?i)\s*follow\b[^.!?]*[.!?]?", " ", e["story"]).strip()
        sents = re.split(r"(?<=[.!?])\s+", e["story"])
        while tot() > WORDS[1] and len(sents) > 3:     # too long for 48 s: drop the weakest (second-to-last) beat
            sents.pop(-2)
            e["story"] = " ".join(sents)
        e["terms"] = [t for t in (e.get("terms") or []) if CYBER.search(str(t))][:3] + _r.sample(CYBER_TERMS, 3)
        probs = check_episode(e)
        if not probs:
            return e
        last = probs
        user += "\nYour last draft failed: %s. Fix it." % "; ".join(probs)
    raise ValueError("Qwen draft rejected: %s" % "; ".join(last or ["?"]))


def higgs(e):
    """Scene prompts with the cinema standards (motion_studio.higgs_prompt)."""
    import motion_studio as ms
    return [ms.higgs_prompt(str(s.get("prompt") or ""), str(s.get("camera") or "tracking shot")) for s in (e.get("scenes") or [])[:3]
            if isinstance(s, dict)]


ARC_PARTS = 5
ARC_SYSTEM = (
    "You plan a 5-part connected mini-series for a viral English cyberpunk dystopia channel (2050, Mega-Corps, implants, "
    "rogue AIs, resistance). One protagonist, one goal, escalating stakes, a cliffhanger at the end of parts 1-4 and a "
    "shocking resolution in part 5. Reply ONLY with JSON {\"arc_title\": 3-5 words, \"logline\": one sentence, "
    "\"parts\": [5 objects {\"title\": 2-5 words, \"beat\": one sentence: what happens, \"cliffhanger\": the open question "
    "that pulls viewers into the next part (part 5: the final twist)}]}. English only."
)


def plan_arc(headline="", memory=""):
    import motion_studio as ms
    d = ms.llm_json(ARC_SYSTEM, ("Inspired by this real headline: %s\n" % headline if headline else "") + (memory or ""), timeout=600)
    parts = [p for p in (d.get("parts") or []) if isinstance(p, dict) and p.get("beat")][:ARC_PARTS]
    if len(parts) < ARC_PARTS or not d.get("arc_title"):
        raise ValueError("arc outline incomplete")
    return {"title": str(d["arc_title"]).strip(), "logline": str(d.get("logline") or ""), "parts": parts}


def generate(n=None):
    """Research + write ONE 5-part arc (Part 1/5 .. 5/5) into the vault. -> list of new titles."""
    hq.report("architect", "active", "🧠 Media Engine: researching trends")
    with _lock:                                       # one writer at a time (bot loop + HQ button process)
        v0 = load()
        if time.time() - float(v0.get("generating_at") or 0) < 2400:
            return []
        v0["generating_at"] = time.time()
        save(v0)
    try:
        return _generate()
    finally:
        with _lock:
            v1 = load()
            v1["generating_at"] = 0
            save(v1)


def _generate():
    heads = trends()
    v = load()
    v["trends"] = {"at": _now(), "headlines": heads[:15]}
    avoid = [i["title"] for i in v["ideas"]] + [f["title"] for f in v.get("feedback", [])]
    new = []
    random.shuffle(heads)
    head = heads[0] if heads else ""
    try:
        arc = plan_arc(head, memory_prompt(v))
    except Exception as ex:
        print("media_engine: arc outline failed:", ex, flush=True)
        return []
    arc_id = hashlib.sha1((arc["title"] + _now()).encode("utf-8")).hexdigest()[:8]
    prev = ""
    for k in range(ARC_PARTS):
        bp = arc["parts"][k]
        ctx = ("\nThis is PART %d of %d of the mini-series '%s' (%s). Outline of all parts: %s.\n"
               "THIS part: %s. %s%s" % (
                   k + 1, ARC_PARTS, arc["title"], arc["logline"],
                   " | ".join("%d) %s" % (i + 1, p.get("beat")) for i, p in enumerate(arc["parts"])), bp.get("beat"),
                   ("Previous part ended on: %s. Open by paying that off. " % prev) if prev else "",
                   ("End the twist sentence on this cliffhanger: %s" % bp.get("cliffhanger")) if k < ARC_PARTS - 1
                   else "This is the FINALE: the twist must resolve the whole series in a shocking way."))
        e = None
        for _try in range(2):
            try:
                e = write_episode(head, avoid, memory_prompt(v) + ctx)
                break
            except Exception as ex:
                print("media_engine: part %d failed: %s" % (k + 1, ex), flush=True)
        if not e:
            break                                     # keep the parts written so far in order
        prev = e["cta"]
        e.update(arc_id=arc_id, arc_title=arc["title"], part=k + 1, parts=ARC_PARTS,
                 title="%s %d/%d: %s" % (arc["title"], k + 1, ARC_PARTS, str(bp.get("title") or e["title"]))[:80])
        e["tags"] = [re.sub(r"[^A-Za-z0-9]", "", str(t)) for t in (e.get("tags") or []) if str(t).strip()][:6]
        e["terms"] = [str(t)[:40] for t in (e.get("terms") or [])][:5]
        e["higgsfield"] = higgs(e)
        e["id"] = hashlib.sha1((e["title"] + _now()).encode("utf-8")).hexdigest()[:10]
        e.update(status="ready", created=_now(), inspired_by=head,
                 words=_words(e["vo_hook"]) + _words(e["story"]) + _words(e["cta"]))
        avoid.append(e["title"])
        new.append(e)
    with _lock:
        v2 = load()
        v2["trends"] = v["trends"]
        v2["ideas"] = (v2["ideas"] + new)[-300:]
        save(v2)
    hq.report("architect", "done", "🧠 Vault +%d episodes (%d ready)" % (len(new), sum(1 for i in load()["ideas"] if i["status"] == "ready")))
    return [e["title"] for e in new]


# ---------- Producer: vault -> niche render queue ----------

def caption(e):
    tags = list(dict.fromkeys(list(e.get("tags") or []) + ["CyberChronos", "Cyberpunk", "Dystopia", "SciFi"]))
    part = ("Part %d/%d · %s" % (e["part"], e.get("parts", ARC_PARTS), e.get("arc_title", ""))) if e.get("part") else ""
    return "\n\n".join([p for p in [str(e["caption"]).strip(), part] if p] + [CTA_LINE,
                        " ".join("#" + t for t in tags if t)])


def as_job(e):
    """Vault episode -> niche render job (same shape as a series part, so the cinema pipeline renders it)."""
    return {"idea": e["title"], "source": "media_engine", "added": _now(),
            "series": {"id": "vault", "part": 0, "vault_id": e["id"], "title": e["title"], "on_screen": e["on_screen"],
                       "vo_hook": e["vo_hook"], "lore": e["story"], "cta": e["cta"], "caption_full": caption(e),
                       "tags": e.get("tags"), "terms": e.get("terms"), "bgm_part": BGM_BY_MOOD.get(str(e.get("mood")), 1),
                       "part_tag": ("PART %d/%d" % (e["part"], e.get("parts", ARC_PARTS))) if e.get("part") else ""}}


def rendered_today():
    v = load()
    return int(v.get("renders", {}).get(datetime.date.today().isoformat(), 0))


def mark(vault_id, status, **kw):
    with _lock:
        v = load()
        for i in v["ideas"]:
            if i["id"] == vault_id:
                i.update(status=status, **kw)
                if status == "rejected":
                    v.setdefault("feedback", []).append({"title": i["title"], "at": _now(), "why": kw.get("why", "rejected")})
        if status == "queued":
            d = datetime.date.today().isoformat()
            v.setdefault("renders", {})[d] = int(v["renders"].get(d, 0)) + 1
        save(v)


def feed(force=False):
    """Queue the next ready episode if the niche queue is empty and today's quota is not used up. -> title or None."""
    import niche_ai_history as nh
    if not force and (nh.queue_len() or nh.busy() or rendered_today() >= DAILY_RENDERS
                      or datetime.datetime.now().hour not in RENDER_HOURS):
        return None
    v = load()
    ready = [i for i in v["ideas"] if i["status"] == "ready"]
    if not ready:
        return None
    e = ready[0]
    with nh._lock:
        q = nh._load(nh.QUEUE, [])
        q.append(as_job(e))
        nh._save(nh.QUEUE, q)
    mark(e["id"], "queued", queued=_now())
    hq.report("architect", "done", "🧠 Media Engine queued: %s" % e["title"][:50])
    return e["title"]


def state():
    v = load()
    c = {}
    for i in v["ideas"]:
        c[i["status"]] = c.get(i["status"], 0) + 1
    return {"counts": c, "today": rendered_today(), "daily": DAILY_RENDERS, "trends_at": v.get("trends", {}).get("at"),
            "next": [i["title"] for i in v["ideas"] if i["status"] == "ready"][:3]}


# ---------- background loop (started by jarvis_telegram) ----------
_started = [False]


def calm():
    """Heavy workers (MPT render, ffmpeg, Ollama) run at BELOW_NORMAL priority so the laptop stays responsive."""
    try:
        import psutil
        for p in psutil.process_iter(["name", "cmdline"]):
            n = (p.info["name"] or "").lower()
            cmd = " ".join(p.info["cmdline"] or []).lower()
            if n.startswith(("ffmpeg", "ollama")) or (n.startswith("python") and "moneyprinterturbo" in cmd):
                try:
                    if p.nice() != psutil.BELOW_NORMAL_PRIORITY_CLASS:
                        p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                except Exception:
                    pass
    except Exception:
        pass


def _loop():
    time.sleep(120)
    last_gen = 0
    while True:
        calm()
        try:
            v = load()
            ready = sum(1 for i in v["ideas"] if i["status"] == "ready")
            stale = (v.get("trends", {}).get("at") or "")[:10] != datetime.date.today().isoformat()
            try:                                     # Qwen + a render at once freezes the laptop: write only when idle
                import jarvis_toolkit as tk, niche_ai_history as nh
                idle = not tk.mpt_rendering() and not nh.busy()
            except Exception:
                idle = True
            if idle and (ready < MIN_READY or stale) and time.time() - last_gen > 3600:
                last_gen = time.time()
                generate()
            feed()
        except Exception as e:
            print("media_engine:", e, flush=True)
        time.sleep(600)


def start_in_background():
    if _started[0]:
        return
    _started[0] = True
    threading.Thread(target=_loop, daemon=True, name="media-engine").start()


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if a[:1] == ["ideas"]:
        print(generate(int(a[1]) if len(a) > 1 else 3))
    elif a[:1] == ["vault"]:
        print(json.dumps(state(), ensure_ascii=False, indent=1))
    elif a[:1] == ["feed"]:
        print(feed(force=True))
    else:
        print(__doc__)

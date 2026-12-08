"""
niche_ai_history.py - Account 2 ("niche") = @cybe.rch: Cyberpunk Dark Corporate Dystopia (2050).
Western sci-fi noir: Mega-Corp mind control, neural implants, rogue AIs, underground resistance.
100% ENGLISH: script, voice-over, on-screen text, caption and hashtags. Main serial: series/corporate_grid_collapse.json.

100% local + free: MoneyPrinterTurbo writes the English narration on the Script Architect's blueprint and renders a 9:16 reel
with stock footage + English voice + subtitles (CLAUDE.md: only local MPT for video generation, no external video APIs).

Own queue, never mixed with GTA:  logs/render_queue_niche.json   (ideas waiting)
                                  logs/render_done_niche.json    (what was rendered)
Finished reels go to the publish queue with channel "niche" -> Telegram bot 2 (or bot 1 if bot 2 is not set up)
with the publish buttons. Posting to Instagram #2 / TikTok happens ONLY on Yamen's tap.

  python niche_ai_history.py idea            print a random idea from the bank
  python niche_ai_history.py add "What if ..."  queue one idea (English)
  python niche_ai_history.py next            render the next queued idea now (blocking)
  python niche_ai_history.py caption "title"  show the caption + tags
  python niche_ai_history.py series [1 2 ..]  queue the 10-part "Corporate Grid Collapse" (all, or the given parts)
"""
import datetime, json, os, random, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

QUEUE = os.path.join(HERE, "logs", "render_queue_niche.json")
DONE = os.path.join(HERE, "logs", "render_done_niche.json")
_lock = threading.Lock()
_busy = {"idea": None}

IDEAS = [
    "A Mega-Corp sells premium dreams and deletes the ones you didn't pay for",
    "Your neural implant gets a forced update at midnight",
    "The last offline human in Neo-Detroit",
    "A rogue AI hides inside a vending machine to escape deletion",
    "Memory debt collectors take back your childhood",
    "The Corp patents human emotions in 2050",
    "A hacker discovers every billboard is watching back",
    "Your bank account is frozen because your thoughts were off-brand",
    "The underground clinic that removes corporate loyalty chips",
    "An enforcer drone refuses its last order",
    "The day the Corp turned off the rain",
    "Black market eyes that see the real city",
    "A city where silence is illegal",
    "The resistance hides messages inside corporate ads",
    "A synthetic doc who remembers being human",
    "Your digital twin applies for your job and wins",
    "The tower that broadcasts obedience",
    "Neural firewall: the most illegal software of 2050",
    "The Corp's last employee finds out the board is an AI",
    "A blackout in the megacity reveals the stars for the first time",
]

STYLE = (
    "You write viral 25-40 second ENGLISH voice-over scripts for @cybe.rch, a Cyberpunk Dark Corporate Dystopia "
    "channel set in 2050: Western sci-fi noir, Mega-Corp mind control, neural implants, rogue AIs, extraction squads, "
    "acid rain, holographic billboards and an underground resistance. First person, like a survivor's log. "
    "Structure: 1) a hook in the FIRST sentence (under 10 words) that stops the scroll, 2) fast noir lore in 2-3 "
    "concrete, sensory sentences (places, sounds, light), 3) a twist, 4) end with a short line telling viewers to follow "
    "for the next part. Short punchy sentences, no lists, no emojis, no greetings, no 'in this video'. "
    "English only, plain text only. No Arabic, no Middle Eastern or historical settings."
)
TERMS = ["cyberpunk city", "cyberpunk street", "cyberpunk robot", "neon drone", "hologram interface", "cyberpunk mech",
         "futuristic hud", "sci fi city night", "cyberpunk alley", "neon cyberpunk"]   # dark cyberpunk only (no everyday stock)
TAGS = ["Cyberpunk", "Dystopia", "SciFi", "TechNoir", "AIControl", "CyberChronos", "FutureNoir", "Reels", "fyp"]
CTA = "Follow @cybe.rch to survive the descent. Next part drops soon."
SERIES_FILE = os.path.join(HERE, "series", "corporate_grid_collapse.json")
_AR = __import__("re").compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def caption(title, script="", hook=""):
    """English only: headline (the idea, or the hook if the idea came in Arabic) + first script line + CTA + tags."""
    import re
    title = title if title and not _AR.search(title) else (hook or "")
    first = re.split(r"(?<=[.!?])\s+", (script or "").strip())[0][:160] if script else ""
    if _AR.search(first):
        first = ""
    tags = " ".join("#" + t for t in TAGS)
    dup = not first or first.rstrip("?!. ").lower() in title.lower()       # the hook often repeats the headline
    parts = [p for p in [title.strip(), "" if dup else first, CTA, tags] if p]
    return "\n\n".join(parts)


# ---------- serialized story: "The Corporate Grid Collapse" (10 parts, Yamen's story bible) ----------

def series():
    return json.load(open(SERIES_FILE, encoding="utf-8"))


def series_script(pt):
    """Exact voice-over from the bible: hook VO -> lore -> CTA (no LLM rewrite)."""
    return " ".join(x.strip() for x in (pt.get("vo_hook") or pt["on_screen"], pt["lore"], pt["cta"]) if x and x.strip())


def series_caption(pt, total=10, name="The Corporate Grid Collapse"):
    tags = list(dict.fromkeys(list(pt.get("tags") or []) + ["CyberChronos", "Cyberpunk", "Dystopia"]))
    return "\n\n".join([pt["caption"], "Part %d/%d: %s · %s" % (pt["part"], total, pt["title"], name),
                         "Follow @cybe.rch so you don't miss Part %d." % (pt["part"] + 1) if pt["part"] < total
                         else "Follow @cybe.rch for the next timeline.",
                         " ".join("#" + t for t in tags)])


def load_series(parts=None, source="bible", redo=False):
    """Queue the series parts in order (skips parts already queued or rendered). -> list of queued part numbers."""
    d = series()
    want = set(parts or [p["part"] for p in d["parts"]])
    added = []
    with _lock:
        q = _load(QUEUE, [])
        done = {(x.get("series"), x.get("part")) for x in _load(DONE, []) if x.get("ok")}
        have = {(x.get("series", {}).get("id"), x.get("series", {}).get("part")) for x in q if isinstance(x.get("series"), dict)}
        for pt in d["parts"]:
            key = (d["series"], pt["part"])
            if pt["part"] not in want or key in have or (key in done and not redo):
                continue
            q.append({"idea": "Part %d/%d: %s" % (pt["part"], len(d["parts"]), pt["title"]), "source": source,
                      "added": datetime.datetime.now().isoformat(timespec="seconds"),
                      "series": dict(pt, id=d["series"], name=d["name"], total=len(d["parts"]))})
            added.append(pt["part"])
        _save(QUEUE, q)
    hq.report("higgsfield", "waiting", "Niche queue: %d (series parts %s)" % (len(_load(QUEUE, [])), added))
    return added


def rerender(item):
    """Reject button: put the same series part (or idea) at the FRONT of the render queue. -> Arabic reply."""
    if item.get("vault_id"):                     # Media Engine episode: learn from the rejection, next episode instead
        import media_engine
        media_engine.mark(item["vault_id"], "rejected", why="rejected by Yamen")
        t = media_engine.feed(force=True)
        return "🔁 رفضته، والوكيل تعلّم منه (ما بيكرر هالزاوية). %s" % ("بلّش الحلقة الجاية: %s" % t if t else "ما في حلقة جاهزة هلأ، بيكتب جديد قريباً.")
    with _lock:
        q = _load(QUEUE, [])
        if item.get("series") and item.get("part"):
            d = series()
            pt = next((p for p in d["parts"] if p["part"] == int(item["part"])), None)
            if not pt:
                return "❌ ما لقيت الجزء بالسلسلة"
            job = {"idea": "Part %d/%d: %s" % (pt["part"], len(d["parts"]), pt["title"]), "source": "redo",
                   "added": datetime.datetime.now().isoformat(timespec="seconds"),
                   "series": dict(pt, id=d["series"], name=d["name"], total=len(d["parts"]))}
        else:
            idea = str(item.get("prompt") or item.get("title") or "").strip()
            if not idea:
                return "❌ ما عرفت شو الفكرة لأعيدها"
            job = {"idea": idea, "source": "redo", "added": datetime.datetime.now().isoformat(timespec="seconds")}
        q = [x for x in q if x.get("idea") != job["idea"]]
        q.insert(0, job)
        _save(QUEUE, q)
    return "🔁 رفضته، ورجعته أول القائمة لرندر جديد: %s" % job["idea"]


def _render_series(job, lvg):
    """Bible part -> Motion Director plan (on-screen hook, punch words, bar) -> MPT English render."""
    import motion_studio as ms
    pt = job["series"]
    script = series_script(pt)
    jid = "series_%s_%s" % (pt["id"], pt.get("vault_id") or pt["part"])
    bgm_part = int(pt.get("bgm_part") or pt["part"] or 1)            # Media Engine episodes: soundtrack by mood
    cap = pt.get("caption_full") or series_caption(pt, pt.get("total", 10), pt.get("name", ""))
    ms._job(jid, idea=job["idea"], niche="niche", stage="motion", hook=pt["on_screen"], blueprint=True, words=len(script.split()))
    try:                                         # this part's soundtrack must exist before the plan picks it
        import bgm_forge
        bgm_forge.ensure(bgm_part)
    except Exception as e:
        print("niche: bgm_forge skipped:", e, flush=True)
    plan = ms.motion_plan(script, pt["on_screen"], "niche", bgm_hint="part%02d" % bgm_part)
    plan["overlay"]["hook_words"] = len((pt.get("vo_hook") or pt["on_screen"]).split())
    plan["overlay"]["part_tag"] = pt.get("part_tag") or ""
    ms._job(jid, stage="editor", pace=plan["cut_every_s"], punch=plan["overlay"]["punch"])
    terms = list(pt.get("terms") or [])[:5] + random.sample(TERMS, 2)
    r = lvg.generate_video(script, channel="niche", terms=terms, title=job["idea"],
                           extra={"niche": "dystopia", "hook": pt["on_screen"], "lang": "en", "series": pt["id"], "part": pt["part"],
                                  "vault_id": pt.get("vault_id"), "caption": cap},   # caption shown in the Telegram card
                           mpt_style=plan["mpt"], motion=plan, lang="en")
    ms.finish(jid, "done" if r.get("ok") else "error", video=os.path.basename(r.get("video") or ""), qid=r.get("queue_id"),
              error=None if r.get("ok") else str(r.get("error"))[:200])
    if r.get("ok"):
        import publish_common as pc
        pc.queue_set(r["queue_id"], caption=cap)
    if pt.get("vault_id"):
        try:
            import media_engine
            media_engine.mark(pt["vault_id"], "rendered" if r.get("ok") else "failed", qid=r.get("queue_id"),
                              error=None if r.get("ok") else str(r.get("error"))[:200])
        except Exception as e:
            print("niche: vault mark:", e, flush=True)
    return r


def _load(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def _save(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = "%s.%d.tmp" % (p, os.getpid())     # own temp file per process, so two writers never share one
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    for _i in range(25):                     # the bot and a CLI run may write at the same moment (Windows lock)
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            __import__("time").sleep(0.2)
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise PermissionError("could not save %s (file locked by another process)" % p)


def random_idea():
    used = {d.get("idea") for d in _load(DONE, [])} | {q.get("idea") for q in _load(QUEUE, [])}
    fresh = [i for i in IDEAS if i not in used] or IDEAS
    return random.choice(fresh)


def add(idea=None, source="telegram"):
    idea = (idea or "").strip() or random_idea()
    with _lock:
        q = _load(QUEUE, [])
        if any(x.get("idea") == idea for x in q):
            return len(q), idea, True
        q.append({"idea": idea, "source": source, "added": datetime.datetime.now().isoformat(timespec="seconds")})
        _save(QUEUE, q)
    hq.report("higgsfield", "waiting", "Niche queue: %d ideas" % len(q))
    return len(q), idea, False


def queue_len():
    return len(_load(QUEUE, []))


def busy():
    return _busy["idea"] is not None


def render_next():
    """Render the oldest queued idea with MPT (one at a time). -> result dict or None if the queue is empty."""
    with _lock:
        q = _load(QUEUE, [])
        if not q:
            return None
        job, rest = q[0], q[1:]
        _save(QUEUE, rest)
    _busy["idea"] = job["idea"]
    try:
        import importlib, local_video_generator as lvg
        lvg = importlib.reload(lvg)
        hq.report("higgsfield", "active", "🌌 Niche: %s" % job["idea"][:50])
        ms, prep = None, None
        if isinstance(job.get("series"), dict):         # serialized story part: exact bible voice-over
            r = _render_series(job, lvg)
            done = _load(DONE, [])
            done.append({"idea": job["idea"], "ts": time.time(), "ok": bool(r.get("ok")), "video": r.get("video"),
                         "qid": r.get("queue_id"), "series": job["series"]["id"], "part": job["series"]["part"]})
            _save(DONE, done[-300:])
            if not r.get("ok"):
                try:
                    __import__("gold_alert").send_telegram("🌌 جزء من السلسلة ما طلع: %s\n%s" % (job["idea"], str(r.get("error"))[:300]))
                except Exception:
                    pass
            return r
        try:                                    # MOTION & SCRIPT STUDIO: Script Architect -> Motion Director
            import motion_studio as ms
            prep = ms.prepare(job["idea"], "niche", STYLE)
        except Exception as e:
            print("niche: studio fallback:", e, flush=True)
        if prep:                                # -> Video Editor (MPT) with the studio's script + motion plan
            r = lvg.generate_video(prep["script"], channel="niche", terms=(prep["terms"] or [])[:5] + random.sample(TERMS, 3),
                                   title=job["idea"] if not _AR.search(job["idea"]) else prep["hook"],
                                   extra={"niche": "dystopia", "hook": prep["hook"], "lang": "en"},
                                   mpt_style=prep["plan"]["mpt"], motion=prep["plan"], lang="en")
            ms.finish(prep["job"], "done" if r.get("ok") else "error", video=os.path.basename(r.get("video") or ""),
                      qid=r.get("queue_id"), error=None if r.get("ok") else str(r.get("error"))[:200])
        else:
            r = lvg.generate_video(job["idea"], channel="niche", terms=random.sample(TERMS, 5), title=job["idea"],
                                   system_prompt=STYLE, extra={"niche": "dystopia", "lang": "en"}, lang="en")
        if r.get("ok"):
            import publish_common as pc
            pc.queue_set(r["queue_id"], caption=caption(job["idea"], r.get("script", ""), (prep or {}).get("hook", "")))
        else:
            try:
                import multi_config as mc
                msg = "🌌 فيديو الحساب التاني ما طلع: %s\nالفكرة: %s" % (str(r.get("error"))[:300], job["idea"])
                (mc.tg2_send if mc.bot2_ready() else __import__("gold_alert").send_telegram)(msg)
            except Exception:
                pass
        done = _load(DONE, [])
        done.append({"idea": job["idea"], "ts": time.time(), "ok": bool(r.get("ok")), "video": r.get("video"), "qid": r.get("queue_id")})
        _save(DONE, done[-300:])
        return r
    finally:
        _busy["idea"] = None


def state():
    today = datetime.date.today().isoformat()
    done = [d for d in _load(DONE, []) if datetime.date.fromtimestamp(d.get("ts", 0)).isoformat() == today]
    return {"queue": queue_len(), "queue_items": [x["idea"][:60] for x in _load(QUEUE, [])[:5]], "busy": _busy["idea"],
            "today_rendered": sum(1 for d in done if d.get("ok")), "today_failed": sum(1 for d in done if not d.get("ok"))}


# ---------- worker: renders niche ideas one by one, never while a GTA render is running ----------
_started = [False]


def _loop():
    while True:
        try:
            if queue_len():
                try:
                    import gta_autopilot
                    gta_busy = gta_autopilot.busy()
                except Exception:
                    gta_busy = False
                if not gta_busy:                          # the PC renders one video at a time
                    render_next()
                    continue
        except Exception as e:
            print("niche:", e, flush=True)
        time.sleep(10)


def start_in_background():
    if _started[0]:
        return
    _started[0] = True
    threading.Thread(target=_loop, daemon=True, name="niche-ai-history").start()


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if a[:1] == ["idea"]:
        print(random_idea())
    elif a[:1] == ["add"]:
        print(add(" ".join(a[1:]), "cli"))
    elif a[:1] == ["next"]:
        print(json.dumps(render_next(), ensure_ascii=False, indent=1))
    elif a[:1] == ["series"]:
        print(load_series([int(x) for x in a[1:]] or None, "cli"))
    elif a[:1] == ["caption"]:
        print(caption(" ".join(a[1:])))
    else:
        print(__doc__)

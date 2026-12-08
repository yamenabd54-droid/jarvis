"""
local_video_generator.py - "Higgsfield Studio" of the Pixel HQ, 100% local.

Policy (CLAUDE.md): no Fal.ai / Higgsfield / external video APIs. Every video is rendered by the local
MoneyPrinterTurbo (port 8090) through jarvis_toolkit. MPT writes the Arabic script + stock-footage terms itself.

  generate_video(prompt, channel="auto", aspect="9:16")
      prompt = an idea ("أسرار خريطة GTA 6") -> MPT writes the script
             | a ready Arabic script (12+ words) or [role]: dialogue -> used as is
      -> MPT render (3 tries, fixer restarts the API) -> logs/generated/<id>.mp4
      -> publish_manager queue + Telegram video with [🎮 GTA] [🌐 العامة] [🔥 كلاهما] [❌ إلغاء]. Nothing is posted before Yamen taps.

  python local_video_generator.py "فكرة الفيديو" [--channel gta|main] [--no-route]
"""
import json, os, re, shutil, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jarvis_toolkit as tk

OUT = os.path.join(HERE, "logs", "generated")
ARABIC = re.compile(r"[؀-ۿ]")


def _hq(state, status, artifact=None):
    try:
        import hq_telemetry
        hq_telemetry.report("higgsfield", state, status, artifact=artifact)
    except Exception:
        pass


def _post(path, body, timeout=180):
    req = urllib.request.Request(tk.MPT_API + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")).get("data") or {}


def is_script(prompt):
    import dialogue_synth
    words = [w for w in prompt.split() if ARABIC.search(w)]
    return dialogue_synth.is_dialogue(prompt) or len(words) >= 12


def write_script(prompt, system_prompt=None, paragraphs=2, lang="ar"):
    """MPT's own LLM writes a short Arabic voice-over (2 paragraphs) + English stock-footage search terms.
    system_prompt: a niche style (e.g. niche_ai_history.STYLE) instead of MPT's default narrator."""
    body = {"video_subject": prompt, "video_language": lang, "paragraph_number": paragraphs}
    if system_prompt:
        body["custom_system_prompt"] = system_prompt
    d = _post("/scripts", body)
    script = (d.get("video_script") or "").strip()
    if not script:
        raise RuntimeError("MPT /scripts returned no script")
    t = _post("/terms", {"video_subject": prompt, "video_script": script, "amount": 6})
    return script, t.get("video_terms") or []


def generate_video(prompt, channel="auto", aspect="9:16", route=True, timeout_min=40, terms=None, title=None,
                   system_prompt=None, extra=None, mpt_style=None, motion=None, lang="ar"):
    """-> {"ok", "video", "queue_id", "channel", "script"} or {"ok": False, "error"}. Never raises.
    mpt_style / motion: from motion_studio (Motion Director): MPT pacing + kinetic text burned after the render."""
    prompt = re.sub(r"\s+", " ", str(prompt or "")).strip()
    if len(prompt) < 3:
        return {"ok": False, "error": "اكتب فكرة الفيديو بعد /generate_video"}
    try:
        _hq("active", "Waking MoneyPrinterTurbo...")
        up = tk.mpt_ensure_api()
        if not up.get("ok"):
            raise RuntimeError("MoneyPrinterTurbo API is down: %s" % (up.get("error") or up))
        fixed_terms = list(terms or [])
        if is_script(prompt) or (lang == "en" and len(prompt.split()) >= 25):
            script, terms = prompt, fixed_terms
        else:
            _hq("active", "Writing the script: %s" % prompt[:40])
            script, t2 = write_script(prompt, system_prompt, lang=lang)
            terms = (fixed_terms + [x for x in t2 if x not in fixed_terms])[:8]
        import publish_manager as pm
        ch = channel if channel in ("gta", "main", "niche", "arabic", "power") else pm.detect_channel(prompt + " " + script)
        if ch == "gta" and not terms:
            terms = ["gta 6", "vice city", "miami night", "neon city", "sports car"]
        video, last_err = None, ""
        for attempt in range(1, 4):                      # FIXER PROTOCOL: max 3 attempts
            _hq("active", "Rendering %s video (try %d/3)..." % (aspect, attempt))
            r = tk.mpt_create_task(script, terms, subject=(title or prompt)[:60], aspect=aspect, style=mpt_style, lang=lang, attempt=attempt)
            if not r.get("ok") or not r.get("task_id"):
                last_err = r.get("error") or "MPT refused the task"
                tk.mpt_ensure_api(restart=attempt > 1)
                continue
            tid, start, state, last_prog = r["task_id"], time.time(), None, -1
            while time.time() - start < timeout_min * 60:
                time.sleep(8)
                try:
                    d = tk._mpt_task(tid)
                except urllib.error.HTTPError as e:       # 404: MPT restarted and forgot the task -> next try now
                    last_err = "MPT lost the task (%s)" % e.code
                    state = None
                    break
                except Exception as e:
                    last_err = "MPT not answering: %s" % e
                    tk.mpt_ensure_api()
                    continue
                state, prog = d.get("state"), int(d.get("progress") or 0)
                if state == 4 and prog != last_prog:      # only on change, not every poll
                    last_prog = prog
                    _hq("active", "Rendering... %s%%" % prog)
                if state in (1, -1):
                    break
            files = sorted(__import__("glob").glob(os.path.join(tk.MPT_DIR, "storage", "tasks", tid, "final-*.mp4")))
            if state == 1 and files:
                video = files[0]
                break
            if not last_err.startswith("MPT lost the task"):    # keep the real reason (MPT restarted) instead of "timed out"
                last_err = "render %s (task %s)" % ("failed" if state == -1 else "timed out", tid)
            tk.mpt_ensure_api(restart=True)
        if not video:
            raise RuntimeError(last_err or "render failed")
        os.makedirs(OUT, exist_ok=True)
        dst = os.path.join(OUT, time.strftime("%Y%m%d_%H%M%S") + ".mp4")
        shutil.copy2(video, dst)
        if motion:                                       # Motion Director: hook title, punch words, progress bar
            try:
                import motion_studio
                srt = os.path.join(os.path.dirname(video), "subtitle.srt")
                aud = os.path.join(os.path.dirname(video), "audio.mp3")          # clean TTS voice (cinema subtitles)
                mv = motion_studio.apply_overlay(dst, motion, srt if os.path.exists(srt) else None,
                                                 audio=aud if os.path.exists(aud) else None)
                if mv:
                    os.replace(mv, dst)
            except Exception as e:
                print("motion overlay skipped:", e, flush=True)
        title = (title or prompt)[:90]
        qid = pm.queue_add(dst, title, script, ch, kind="generated", prompt=prompt[:300], **(extra or {}))
        res = {"ok": True, "video": dst, "queue_id": qid, "channel": ch, "script": script, "terms": terms}
        _hq("done", "Video ready: %s" % title[:40], artifact=dst)
        if route:
            res["route"] = pm.route(qid)                 # Telegram video + 4 publish buttons (or auto mode)
        return res
    except Exception as e:
        _hq("error", "%s: %s" % (type(e).__name__, str(e)[:120]))
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:400])}


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    ch = a[a.index("--channel") + 1] if "--channel" in a else "auto"
    words = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] != "--channel")]
    r = generate_video(" ".join(words), ch, route="--no-route" not in a)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0 if r.get("ok") else 1)

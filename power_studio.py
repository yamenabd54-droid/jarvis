"""
power_studio.py - account 4 "قواعد السلطة · آدم": the Hybrid Pipeline.

Each episode = one Higgsfield hero clip (the first 6 s, cold open, dropped by Yamen in Higgsfield_Inbox)
+ a locally generated body (MoneyPrinterTurbo: Arabic voice-over ar-SA-HamedNeural + stock-footage scenes +
burned Arabic subtitles). The two are merged and finished to 1080x1920, 60 fps, h264_nvenc 14 Mbps, AAC 320k
on the PC RTX 4070 (laptop libx264 fallback when the PC is off). Nothing is published without Yamen's tap.

There is NO local AI scene generator: the "scenes" are pixabay/pexels stock clips assembled by MPT, exactly like
the Arabic series (account 3). The RTX 4070 does the NVENC encode, not scene generation.

  python power_studio.py            status
  python power_studio.py build [ep] build episode <ep> (default power_ep1) from its hero clip + MPT body
  python power_studio.py build <path_to_hero.mp4>   build from an explicit hero clip
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq
import higgsfield_inbox as inbox

SERIES = os.path.join(HERE, "series", "power", "power_series.json")
OUT = os.path.join(HERE, "logs", "generated")
AGENT = "arabic"                 # the HQ render desk the power studio reports through (FORGE lane)
HERO_SECONDS = 6
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _alert_node_down(ep_id, err=""):
    """Tell Yamen the RTX node was lost instead of silently dropping to the slow laptop."""
    msg = ("🛑 عقدة الريندر (RTX 4070) مش موصولة — ما حوّلت للابتوب.\n"
           "الحلقة %s وقفت بانتظار العقدة.\n"
           "تأكد: الـ PC شغال، Tailscale موصول، وRENDER_NODE_URL يشير لـ IP الصح :8095." % ep_id)
    if err:
        msg += "\nتفصيل: %s" % str(err)[:160]
    try:
        import jarvis_commands as jc
        jc._send(msg)
    except Exception:
        try:
            import gold_alert
            gold_alert.send_telegram(msg)
        except Exception:
            pass
    try:
        hq.report(AGENT, "error", "RTX node offline - %s waiting (no laptop fallback)" % ep_id)
    except Exception:
        pass


def load():
    return json.load(open(SERIES, encoding="utf-8"))


def save(v):
    tmp = SERIES + ".tmp"
    json.dump(v, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, SERIES)


def episode(ep_id="power_ep1"):
    for e in load().get("episodes", []):
        if e.get("id") == ep_id:
            return e
    return None


def mark(ep_id, **kw):
    v = load()
    for e in v.get("episodes", []):
        if e.get("id") == ep_id:
            e.update(kw)
    save(v)


def find_hero(ep):
    """Locate the hero clip for an episode in the inbox root, _done, or the raw cache. Accepts the .mp4.mp4 double ext."""
    base = os.path.splitext(ep.get("hero_clip") or (ep["id"] + ".mp4"))[0]
    for folder in (*inbox.INBOXES, inbox.DONE, inbox.VAULT):
        if not os.path.isdir(folder):
            continue
        for n in sorted(os.listdir(folder)):
            stem = os.path.splitext(n)[0].lower()
            while stem.endswith(".mp4"):
                stem = stem[:-4]
            if os.path.splitext(n)[1].lower() in inbox.EXTS and base.lower() in stem:
                return os.path.join(folder, n)
    return None


def _finish_cmd(hero, body, out, nvenc=True):
    """ffmpeg argv: hero (first 6 s, silent cold open) + body (MPT voice+subs) -> 1080x1920 @60, 14 Mbps, AAC 320k."""
    import motion_studio as ms
    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=60,setsar=1,format=yuv420p"
    fc = ("[0:v]trim=0:%d,setpts=PTS-STARTPTS,%s[v0];[1:v]%s[v1];[v0][v1]concat=n=2:v=1:a=0[vout];"
          "[2:a][1:a]concat=n=2:v=0:a=1[aout]") % (HERO_SECONDS, vf, vf)
    venc = (["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "cbr", "-b:v", "14M", "-maxrate", "14M", "-bufsize", "28M"]
            if nvenc else ["-c:v", "libx264", "-preset", "medium", "-b:v", "14M", "-maxrate", "16M", "-bufsize", "28M"])
    return [ms._ffmpeg(), "-y", "-v", "error",
            "-i", hero, "-i", body, "-f", "lavfi", "-t", str(HERO_SECONDS), "-i", "anullsrc=r=48000:cl=stereo",
            "-filter_complex", fc, "-map", "[vout]", "-map", "[aout]",
            *venc, "-r", "60", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", out]


def build(ep_id="power_ep1", hero_path=None):
    """Hero cold open + MPT body -> merged 1080x1920@60 reel -> power publish queue + Telegram preview (no auto-publish)."""
    import local_video_generator as lvg, gpu_worker, publish_manager as pm
    ep = episode(ep_id)
    if not ep:
        return {"ok": False, "error": "no episode %s in %s" % (ep_id, SERIES)}
    hero = hero_path or find_hero(ep)
    if not hero or not os.path.exists(hero):
        return {"ok": False, "error": "hero clip for %s not found (drop %s in Higgsfield_Inbox)" % (ep_id, ep.get("hero_clip"))}
    if not ep.get("script"):
        return {"ok": False, "error": "episode %s has no script" % ep_id}

    mark(ep_id, status="rendering", started=time.strftime("%Y-%m-%d %H:%M:%S"))
    hq.report(AGENT, "active", "قواعد السلطة · %s: body على MoneyPrinterTurbo المحلي" % ep_id)
    body = lvg.generate_video(ep["script"], channel="power", terms=ep.get("scenes") or [], lang="ar",
                              title=ep.get("title") or ep_id, route=False)
    if not body.get("ok"):
        mark(ep_id, status="ready", last_error=str(body.get("error"))[:200])
        hq.report(AGENT, "error", "MPT body فشل: %s" % str(body.get("error"))[:100])
        return {"ok": False, "error": "MPT body: %s" % body.get("error")}
    body_mp4 = body["video"]

    import remote_render as rr
    node = rr.node_status(0)
    if not node:                                   # RTX node required - NO silent laptop fallback (Yamen's rule)
        mark(ep_id, status="ready", last_error="RTX node offline - render not started")
        _alert_node_down(ep_id)
        return {"ok": False, "error": "RTX 4070 render node offline - fix Tailscale/RenderNode, then rebuild"}

    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "%s_full_%s.mp4" % (ep_id, time.strftime("%Y%m%d_%H%M%S")))
    cmd = _finish_cmd(hero, body_mp4, out, nvenc=True)
    hq.report(AGENT, "active", "دمج الـ hero + body والإنهاء 1080x1920@60 NVENC على RTX 4070 (%s)" % (node.get("gpu") or "RTX 4070"))
    try:
        how = gpu_worker.run_gpu(cmd)              # RTX 4070 only; raises if the node drops - never the laptop
    except Exception as e:
        mark(ep_id, status="ready", last_error="RTX finish failed: %s" % str(e)[:160])
        _alert_node_down(ep_id, str(e))
        return {"ok": False, "error": "RTX finish: %s" % e}
    if not (os.path.exists(out) and os.path.getsize(out) > 50000):
        mark(ep_id, status="ready", last_error="no output file")
        return {"ok": False, "error": "finish produced no file"}

    qid = None
    try:
        qid = pm.queue_add(out, ep.get("title") or ep_id, ep.get("script", ""), "power",
                           kind="hero", source="power_studio", episode=ep_id)
    except Exception as e:
        print("power_studio queue:", e, flush=True)
    mark(ep_id, status="rendered", video=out, qid=qid, how=how, body=body_mp4,
         finished=time.strftime("%Y-%m-%d %H:%M:%S"))
    hq.report(AGENT, "done", "👑 قواعد السلطة %s جاهز لكبستك" % ep_id, artifact=out)
    try:
        inbox._preview(out, "power", qid)        # same Telegram preview + hero_buttons, no auto-publish
    except Exception as e:
        print("power_studio preview:", e, flush=True)
    return {"ok": True, "video": out, "qid": qid, "channel": "power", "how": how, "episode": ep_id}


TARGET = 62                                       # exact episode length in seconds


def _dur(path):
    import motion_studio as ms
    ff = ms._ffmpeg()
    pr = os.path.join(os.path.dirname(ff), "ffprobe.exe") if os.path.dirname(ff) else "ffprobe"
    if not os.path.exists(pr):
        import shutil as _sh
        pr = _sh.which("ffprobe") or "ffprobe"
    try:
        o = subprocess.run([pr, "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                           capture_output=True, text=True, timeout=60)
        return float(json.loads(o.stdout)["format"]["duration"])
    except Exception:
        return 0.0


def _srt_ts(sec):
    sec = max(0, sec)
    h = int(sec // 3600); m = int((sec % 3600) // 60); s = int(sec % 60); ms = int(round((sec - int(sec)) * 1000))
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def _write_srt(segments, scale, out_path):
    """segments authored for TARGET seconds -> scaled to the real voice-over length (scale = D/TARGET)."""
    lines = []
    for i, (s, e, text) in enumerate(segments, 1):
        lines += [str(i), "%s --> %s" % (_srt_ts(s * scale), _srt_ts(e * scale)), text, ""]
    open(out_path, "w", encoding="utf-8").write("\n".join(lines))
    return out_path


def _latest_stock():
    """Newest MoneyPrinterTurbo combined-1.mp4 (stock footage, no burned subtitles) to fill the body visuals."""
    import jarvis_toolkit as tk, glob
    cand = sorted(glob.glob(os.path.join(tk.MPT_DIR, "storage", "tasks", "*", "combined-1.mp4")),
                  key=os.path.getmtime, reverse=True)
    return cand[0] if cand else None


def find_heroes(ep):
    """Every Higgsfield clip for this episode (power_ep1, power_ep1_part1, _part2 ...) in name order, deduped by basename.
    These are the primary visual base; drop more clips in Higgsfield_Inbox to cover the whole 62 s with real Higgsfield footage."""
    base = os.path.splitext(ep.get("hero_clip") or (ep["id"] + ".mp4"))[0].lower()
    seen, out = set(), []
    for folder in (*inbox.INBOXES, inbox.DONE, inbox.VAULT):
        if not os.path.isdir(folder):
            continue
        for n in sorted(os.listdir(folder)):
            if os.path.splitext(n)[1].lower() not in inbox.EXTS:
                continue
            stem = os.path.basename(n).lower()
            while stem.endswith(".mp4"):
                stem = stem[:-4]
            if base in stem and n.lower() not in seen:
                seen.add(n.lower()); out.append(os.path.join(folder, n))
    out.sort(key=lambda p: os.path.basename(p).lower())   # power_ep1 < power_ep1_part1 < power_ep1_part2
    return out


def build62(ep_id="power_ep1", hero_path=None, stock=None, rate="+24%"):
    """Dynamic-duration Hybrid: hero (full, cold open) + MPT stock fill = exactly TARGET s, with a full Arabic
    voice-over (edge-tts ar-SA-HamedNeural) and burned Arabic subtitles synced to it. RTX 4070 NVENC, no laptop."""
    import remote_render as rr, jarvis_toolkit as tk, publish_manager as pm
    ep = episode(ep_id)
    if not ep:
        return {"ok": False, "error": "no episode %s" % ep_id}
    heroes = [hero_path] if hero_path else find_heroes(ep)
    heroes = [h for h in heroes if h and os.path.exists(h)]
    if not heroes:
        return {"ok": False, "error": "no Higgsfield clips for %s" % ep_id}
    if not ep.get("segments") or not ep.get("script"):
        return {"ok": False, "error": "episode %s has no segments/script" % ep_id}
    node = rr.node_status(0)
    if not node:
        mark(ep_id, status="ready", last_error="RTX node offline")
        _alert_node_down(ep_id)
        return {"ok": False, "error": "RTX 4070 render node offline"}

    os.makedirs(OUT, exist_ok=True)
    mark(ep_id, status="rendering", started=time.strftime("%Y-%m-%d %H:%M:%S"))
    # 1) full Arabic voice-over, sped to land near TARGET seconds
    vo = os.path.join(OUT, "%s_vo.mp3" % ep_id)
    hq.report(AGENT, "active", "قواعد السلطة · %s: توليد التعليق الصوتي (Hamed)" % ep_id)
    r = tk.generate_voiceover_edge(ep["script"], vo, voice="ar-SA-HamedNeural", rate=rate)
    if not r.get("ok") or not os.path.exists(vo):
        mark(ep_id, status="ready", last_error="VO: %s" % r.get("error"))
        return {"ok": False, "error": "voice-over failed: %s" % r.get("error")}
    D = _dur(vo) or TARGET
    total = max(D, TARGET)                          # never cut the voice-over; pad the video if VO < TARGET
    Hsum = sum(_dur(h) for h in heroes)
    gap = max(0.0, total - Hsum)                    # seconds the Higgsfield clips don't cover -> stock, last resort only
    # 2) subtitles synced to the real VO length
    srt = _write_srt(ep["segments"], D / float(TARGET), os.path.join(OUT, "%s.srt" % ep_id))
    # 3) stock footage ONLY as a last resort, for the gap the Higgsfield clips leave uncovered
    if gap > 0.5 and not stock:
        hq.report(AGENT, "active", "لقطات Higgsfield ما بتغطي الـ62ث كاملة — ستوك احتياطي للفجوة (%.0fث)" % gap)
        before = _latest_stock()
        try:
            import local_video_generator as lvg
            lvg.generate_video(ep["script"], channel="power", terms=ep.get("scenes") or [], lang="ar",
                               title=ep.get("title") or ep_id, route=False)
        except Exception as e:
            print("power_studio62 stock gen:", e, flush=True)
        fresh = _latest_stock()
        stock = fresh if (fresh and fresh != before) else before
    use_stock = gap > 0.5 and bool(stock) and os.path.exists(stock or "")
    # 4) assemble on the RTX 4070: Higgsfield clips (primary base) [+ stock fill] -> subs burned -> 1080x1920@60 NVENC
    out = os.path.join(OUT, "%s_62_%s.mp4" % (ep_id, time.strftime("%Y%m%d_%H%M%S")))
    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=60,setsar=1,format=yuv420p"
    srt_arg = srt.replace("\\", "/").replace(":", "\\:")      # remote_render matches this variant and rewrites it on the node
    inputs, parts, labels = list(heroes), [], []
    for i in range(len(heroes)):
        parts.append("[%d:v]%s,setpts=PTS-STARTPTS[vh%d]" % (i, vf, i)); labels.append("[vh%d]" % i)
    if use_stock:
        si = len(inputs); inputs.append(stock)
        parts.append("[%d:v]%s,trim=0:%.3f,setpts=PTS-STARTPTS[vs]" % (si, vf, gap)); labels.append("[vs]")
    voidx = len(inputs); inputs.append(vo)
    concat = "".join(labels) + "concat=n=%d:v=1:a=0[vc]" % len(labels)
    sub = ("[vc]subtitles='%s':force_style='FontName=Arial,FontSize=15,Outline=2,Shadow=1,Alignment=2,"
           "MarginV=90,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000'[vout]") % srt_arg
    fc = ";".join(parts + [concat, sub])
    ff = __import__("motion_studio")._ffmpeg()
    cmd = [ff, "-y", "-v", "error"]
    for p in inputs:
        cmd += ["-i", p]
    cmd += ["-filter_complex", fc, "-map", "[vout]", "-map", "%d:a" % voidx,
            "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "cbr", "-b:v", "14M", "-maxrate", "14M", "-bufsize", "28M",
            "-r", "60", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2", "-t", "%.3f" % total,
            "-movflags", "+faststart", out]
    hq.report(AGENT, "active", "دمج 62ث (%d لقطة Higgsfield%s) + ترجمة، NVENC على RTX" % (
        len(heroes), (" + ستوك %.0fث" % gap) if use_stock else ""))
    try:
        how = rr.run_ffmpeg(cmd, extra_files=[srt], fallback_local=False)
    except Exception as e:
        mark(ep_id, status="ready", last_error="RTX assemble: %s" % str(e)[:160])
        _alert_node_down(ep_id, str(e))
        return {"ok": False, "error": "RTX assemble: %s" % e}
    if not (os.path.exists(out) and os.path.getsize(out) > 50000):
        mark(ep_id, status="ready", last_error="no output")
        return {"ok": False, "error": "assemble produced no file"}

    qid = None
    try:
        qid = pm.queue_add(out, ep.get("title") or ep_id, ep.get("script", ""), "power",
                           kind="hero", source="power_studio62", episode=ep_id)
    except Exception as e:
        print("power_studio62 queue:", e, flush=True)
    mark(ep_id, status="rendered", video=out, qid=qid, how=how, seconds=round(total, 1),
         finished=time.strftime("%Y-%m-%d %H:%M:%S"))
    hq.report(AGENT, "done", "👑 قواعد السلطة %s جاهز (%.0fث) لكبستك" % (ep_id, total), artifact=out)
    try:
        inbox._preview(out, "power", qid)
    except Exception as e:
        print("power_studio62 preview:", e, flush=True)
    return {"ok": True, "video": out, "qid": qid, "channel": "power", "how": how, "seconds": round(total, 1), "episode": ep_id}


def state():
    v = load()
    eps = v.get("episodes", [])
    return {"series": v.get("series"), "episodes": len(eps), "map_parts": len(v.get("map_30_episodes", [])),
            "statuses": {e["id"]: e.get("status", "ready") for e in eps}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] in (["build"], ["build62"]):
        fn = build62 if a[0] == "build62" else build
        arg = a[1] if len(a) > 1 else "power_ep1"
        if os.path.exists(arg):                  # explicit hero path
            print(json.dumps(fn("power_ep1", hero_path=arg), ensure_ascii=False, indent=1))
        else:
            print(json.dumps(fn(arg), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(state(), ensure_ascii=False, indent=1))

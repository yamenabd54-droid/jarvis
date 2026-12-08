"""
higgsfield_inbox.py - the drop folder for Higgsfield hero shots. Laptop only.

Yamen generates the hero clips himself on higgsfield.ai in his normal browser (his own subscription / free points)
and saves the downloaded mp4 into the Higgsfield_Inbox folder. Jarvis never touches his account, cookies or password.

A background watcher picks up each finished clip, notifies Telegram, and sends it to the PC RTX 4070 (render node
:8095, Tailscale) for the heavy finish: 1080x1920, 60 fps, h264_nvenc 14 Mbps, AAC 320k. Nothing renders on the
laptop; PC off -> the clip waits in the inbox and is retried.

  python higgsfield_inbox.py            status (folder, queue, RTX state)
  python higgsfield_inbox.py scan       process any clip waiting now (what the watcher does each tick)
"""
import json, os, shutil, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
INBOX = os.path.join(HERE, "Higgsfield_Inbox")
# watch the Jarvis inbox and, if it exists, the RenderNode drop folder too (both feed the same pipeline):
INBOXES = [INBOX, r"C:\RenderNode\Higgsfield_Inbox"]
DONE = os.path.join(INBOX, "_done")
VAULT = os.path.join(HERE, "logs", "higgsfield_cache")
OUT_DIR = os.path.join(HERE, "logs", "generated")
STATE = os.path.join(HERE, "logs", "hf_inbox_state.json")
PEND = os.path.join(HERE, "logs", "hf_pending_channel.txt")   # /hero <ch> sets it; the next unmarked clip uses it
EXTS = (".mp4", ".mov", ".webm", ".m4v")
POLL = int(os.environ.get("HF_INBOX_POLL", "20"))      # seconds between folder scans

# which account a dropped clip belongs to, from its file name (Yamen names it after /hero <ch>):
CH_WORDS = {"power": ("power", "adam", "آدم", "سلطة", "sulta"), "niche": ("cyber", "niche", "cybe"),
            "arabic": ("arabic", "arab", "عرب")}


def set_pending_channel(ch):
    try:
        os.makedirs(os.path.dirname(PEND), exist_ok=True)
        open(PEND, "w", encoding="utf-8").write(str(ch))
    except OSError:
        pass


def get_pending_channel():
    try:
        return open(PEND, encoding="utf-8").read().strip() or None
    except OSError:
        return None


def channel_of(name):
    low = os.path.basename(name).lower()
    for ch, words in CH_WORDS.items():
        if any(w in low for w in words):
            return ch
    return get_pending_channel() or "niche"


def _readme():
    os.makedirs(INBOX, exist_ok=True)
    os.makedirs(DONE, exist_ok=True)
    f = os.path.join(INBOX, "READ_ME.txt")
    if not os.path.exists(f):
        open(f, "w", encoding="utf-8").write(
            "Drop Higgsfield hero clips here (.mp4 / .mov).\r\n"
            "Jarvis finishes each one on the PC RTX 4070 and sends you a Telegram preview.\r\n"
            "Processed clips move to _done\\. Nothing is published without your tap.\r\n")


def set_state(state, msg=""):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({"state": state, "msg": str(msg)[:200], "at": time.time()},
              open(STATE, "w", encoding="utf-8"), ensure_ascii=False)


def get_state():
    try:
        s = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        s = {"state": "ready", "msg": "", "at": 0}
    if s.get("state") == "pulling" and time.time() - s.get("at", 0) > 3600:
        s["state"] = "ready"                           # stale (process died mid-finish)
    return s


def _dedupe_ext(path):
    """Collapse a repeated final extension (power_ep1.mp4.mp4 -> power_ep1.mp4) at read time. Returns the final path."""
    folder, name = os.path.dirname(path), os.path.basename(path)
    ext = os.path.splitext(name)[1].lower()
    if ext not in EXTS:
        return path
    stem = name
    while stem.lower().endswith(ext + ext):          # ...mp4.mp4 -> ...mp4
        stem = stem[:-len(ext)]
    if stem == name:
        return path
    dst = os.path.join(folder, stem)
    try:
        if not os.path.exists(dst):
            os.rename(path, dst)
            return dst
    except OSError:
        pass
    return path


def waiting_clips():
    out = []
    for folder in INBOXES:
        if not os.path.isdir(folder):
            continue
        for n in sorted(os.listdir(folder)):
            p = os.path.join(folder, n)
            if os.path.splitext(n)[1].lower() in EXTS and os.path.isfile(p):
                out.append(_dedupe_ext(p))
    return out


def _stable(path, tries=3, gap=2):
    """True once the file size stops changing (download finished)."""
    last = -1
    for _ in range(tries):
        try:
            sz = os.path.getsize(path)
        except OSError:
            return False
        if sz == last and sz > 10000:
            return True
        last = sz
        time.sleep(gap)
    return os.path.getsize(path) == last and last > 10000


def _tg(text):
    try:
        import jarvis_commands as jc
        jc._send(text)
    except Exception as e:
        print("telegram:", e, flush=True)


def _hq(state, text, artifact=None):
    try:
        import hq_telemetry as hq
        hq.report("higgsfield", state, text, **({"artifact": artifact} if artifact else {}))
    except Exception:
        pass


def finish_cmd(src, out):
    """ffmpeg argv: one hero clip -> 1080x1920, 60 fps, h264_nvenc 14 Mbps CBR, AAC 320k stereo."""
    import motion_studio as ms
    return [ms._ffmpeg(), "-y", "-v", "error", "-i", src,
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=60,setsar=1,format=yuv420p",
            "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "cbr", "-b:v", "14M", "-maxrate", "14M", "-bufsize", "28M", "-r", "60",
            "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", out]


def process_one(src):
    """One clip -> RTX 4070 finish. Returns result dict. Clip moves to _done only on success."""
    import remote_render as rr, gpu_worker
    name = os.path.basename(src)
    if channel_of(name) == "power":              # account 4: full Hybrid Pipeline (hero cold open + MPT body), not a plain finish
        ep = os.path.splitext(name)[0]
        while ep.lower().endswith(".mp4"):
            ep = ep[:-4]
        ep = ep if ep.lower().startswith("power_ep") else "power_ep1"
        import power_studio
        r = power_studio.build62(ep, hero_path=src)        # dynamic-duration 62s hybrid (hero + fill + VO + subs)
        if r.get("ok"):
            try:
                shutil.copy2(src, os.path.join(VAULT, name))
                shutil.move(src, os.path.join(DONE, name))
            except OSError:
                pass
        return r
    if not rr.node_status(0):
        set_state("ready", "RTX 4070 off - %s waiting" % name)
        _hq("idle", "Inbox clip waiting for RTX 4070: %s" % name)
        return {"ok": False, "error": "render node down"}
    set_state("pulling", name)
    _hq("active", "Finishing %s on RTX 4070" % name)
    _tg("📥 لقطة Higgsfield وصلت: %s\n⚙️ المونتاج عالـ RTX 4070 (%s) انطلق." % (name, rr.node_status(0).get("codec") or "NVENC"))
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(VAULT, exist_ok=True)
    out = os.path.join(OUT_DIR, "hero_%s_%s.mp4" % (time.strftime("%Y%m%d_%H%M%S"), os.path.splitext(name)[0][:40]))
    try:
        gpu_worker.run_gpu(finish_cmd(src, out))
    except Exception as e:
        set_state("error", "%s: %s" % (name, str(e)[:120]))
        _hq("error", "RTX finish failed: %s" % str(e)[:100])
        _tg("❌ الريندر عالـ RTX 4070 فشل للقطة %s: %s" % (name, str(e)[:200]))
        return {"ok": False, "error": str(e)}
    try:
        shutil.copy2(src, os.path.join(VAULT, name))   # keep the raw hero clip
        shutil.move(src, os.path.join(DONE, name))
    except OSError:
        pass
    ch = channel_of(name)
    qid = None
    try:
        import publish_manager as pm
        qid = pm.queue_add(out, os.path.splitext(name)[0][:120], "", ch, kind="hero", source="higgsfield_inbox")
    except Exception as e:
        print("hf_inbox queue:", e, flush=True)
    set_state("ready", "last: " + os.path.basename(out))
    _hq("done", "🎬 Hero reel ready (RTX 4070)", artifact=out)
    _preview(out, ch, qid)
    return {"ok": True, "video": out, "qid": qid, "channel": ch}


def _preview(path, ch, qid):
    """Telegram preview of a finished hero reel + the 3 publish buttons. Nothing posts until Yamen taps."""
    label = {"power": "👑 قواعد السلطة · آدم", "niche": "🌌 @cybe.rch", "arabic": "🎭 المسلسلات العربية"}.get(ch, ch or "")
    cap = "🎬 جاهز عالـ RTX 4070 — %s\n%s\n🆔 %s\nاختار النشر من الأزرار. ما في نشر إلا بكبستك." % (
        label, os.path.basename(path), qid or "—")
    if qid:
        try:
            import jarvis_toolkit as tk, publish_manager as pm
            tk.telegram_send_video(pm.tg_preview(path), cap, confirm=True, keyboard=pm.hero_buttons(qid))
            return
        except Exception as e:
            print("hf_inbox preview:", e, flush=True)
            cap += "\n/publish_tiktok %s · /publish_insta %s · /publish_both %s" % (qid, qid, qid)
    _tg(cap)


def scan():
    _readme()
    res = []
    for src in waiting_clips():
        if _stable(src):
            res.append(process_one(src))
    return {"processed": len(res), "results": res}


def start_in_background():
    """Bot start: watch Higgsfield_Inbox every POLL seconds."""
    _readme()
    set_state("ready", "watching Higgsfield_Inbox")

    def loop():
        while True:
            try:
                scan()
            except Exception as e:
                print("hf_inbox:", e, flush=True)
            time.sleep(POLL)
    threading.Thread(target=loop, daemon=True, name="hf_inbox").start()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] == ["scan"]:
        print(json.dumps(scan(), ensure_ascii=False))
    else:
        try:
            import remote_render as rr
            node = "up" if rr.node_status(0) else "down"
        except Exception:
            node = "?"
        print(json.dumps({"inbox": INBOX, "waiting": [os.path.basename(p) for p in waiting_clips()],
                          "rtx": node, "state": get_state()}, ensure_ascii=False, indent=1))

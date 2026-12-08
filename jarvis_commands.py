"""
jarvis_commands.py - Jarvis as the single control point on Telegram (the HQ buttons call the same code paths).

  /render gta | cyber | arabic   start one render now (same as the HQ ⚡ button: render_now.py in its own process).
                                 Heavy encodes go to the PC RTX 4070 through render_route; PC off -> this laptop.
  /waiting                       every reel waiting for Yamen, each with its project's publish buttons
                                 (the same pub_* callbacks as the preview cards and the HQ drawer). Nothing posts by itself.
  /status                        one report: bot, HQ, MPT, render node, Bob, accounts, waiting reels.
"""
import json, os, subprocess, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import publish_common as pc

ACC = {"gta": "gta", "cyber": "niche", "niche": "niche", "arabic": "arabic", "ar": "arabic", "عربي": "arabic",
       "power": "power", "adam": "power", "آدم": "power", "سلطة": "power"}
NAME = {"gta": "🎮 GTA", "niche": "🌌 @cybe.rch", "arabic": "🎭 المسلسلات العربية", "power": "👑 قواعد السلطة · آدم"}


def _send(text, keyboard=None):
    tok, chat = pc.env("TELEGRAM_TOKEN").strip(), pc.env("TELEGRAM_CHAT_ID").strip()
    body = {"chat_id": chat, "text": text[:3900]}
    if keyboard:
        body["reply_markup"] = keyboard
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % tok, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8")).get("ok")


def render(arg):
    acc = ACC.get((arg or "").strip().lower())
    if not acc:
        return _send("⚡ اكتب لأي مشروع:\n/render gta\n/render cyber\n/render arabic")
    log = open(os.path.join(HERE, "logs", "render_now.log"), "a", encoding="utf-8")
    subprocess.Popen([sys.executable, os.path.join(HERE, "render_now.py"), acc], cwd=HERE, stdout=log, stderr=subprocess.STDOUT,
                     creationflags=0x08000000 | 0x00000008)
    return _send("⚡ %s: الرندر انطلق. المعاينة بتوصلك هون مع أزرار النشر، وما بينشر شي إلا بكبستك." % NAME[acc])


def waiting():
    import publish_manager as pm
    q = pc.queue_all()
    items = [(k, v) for k, v in q.items() if v.get("status") == "waiting"]
    if not items:
        return _send("📭 ما في ولا ريل ناطر كبستك.")
    _send("📤 %d ريل ناطرين كبستك (أحدث 8):" % len(items))
    for k, v in items[-8:]:
        ch = v.get("channel") or "gta"
        _send("%s %s\n%s" % ({"niche": "🌌", "arabic": "🎭"}.get(ch, "🎮"), str(v.get("title") or "")[:120], v.get("path") or ""),
              pm.buttons(k))
    return True


def _http(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


MODELS = [("auto", "⚡ Auto (Smart Router) — اختيار تلقائي ذكي"), ("deepseek", "🧠 DeepSeek V4.1 Flash — تفكير ومنطق اقتصادي"),
          ("gemini", "🚀 Gemini Flash — سرعة فائقة ومجاني"), ("claude", "🛠️ Claude Sonnet 5.5 — هندسة برمجية متقدمة"),
          ("orfree", "🆓 OpenRouter Free Auto — أفضل مجاني لحظياً"), ("qwen", "💻 Qwen (RTX 4070) — رد محلي سريع")]


def brain(body=None):
    """Jarvis' active model (brain.json via 8770 /api/brain, loopback). Returns provider + label, never keys."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request("http://127.0.0.1:8770/api/brain", data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json; charset=utf-8", "X-Jarvis": "1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return {"error": "Jarvis (8770) did not answer: %s" % e}


def _label(p):
    return dict(MODELS).get(p, p or "?")


def model():
    """/model: inline buttons, one tap switches the brain for the Jarvis app, the HQ and the chat."""
    cur = brain().get("provider")
    kb = {"inline_keyboard": [[{"text": ("✅ " if p == cur else "") + lbl, "callback_data": "mdl_" + p}] for p, lbl in MODELS]}
    return _send("🧠 النموذج الفعّال: %s\nاختار النموذج:\n\n🎥 Higgsfield AI و 🎙️ Neural TTS محركات بخط الإنتاج (مش شات)، "
                 "وHiggsfield (/hero) دايماً بينطر كبستك قبل التوليد." % _label(cur), kb)


def on_model_button(data):
    p = data[4:]
    if p not in dict(MODELS):
        return "؟"
    r = brain({"provider": p})
    return ("⚠️ " + r["error"]) if r.get("error") else "🧠 صار النموذج الفعّال: %s" % _label(r.get("provider"))


def hero(arg=""):
    """/hero [cyber|arabic|power]: how the Higgsfield inbox works, which channel, and what is waiting now."""
    import higgsfield_inbox as inbox
    ch = ACC.get((arg or "").strip().lower())
    if ch == "gta":
        ch = None
    w = inbox.get_state()
    waiting = [os.path.basename(p) for p in inbox.waiting_clips()]
    try:
        import remote_render as rr
        rtx = "✅ جاهز" if rr.node_status(0) else "⛔ مطفي"
    except Exception:
        rtx = "؟"
    lines = ["🎥 Higgsfield (مجلد الاستلام)"]
    if ch:
        inbox.set_pending_channel(ch)                     # the next unmarked clip belongs to this channel
        lines.append("🎯 المسار: %s" % NAME.get(ch, ch))
    else:
        lines.append("اختار مسار: /hero cyber · /hero arabic · /hero power")
    lines += ["", "ولّد اللقطة بإيدك على higgsfield.ai بمتصفحك، ونزّلها بالمجلد:", inbox.INBOX,
              "سمّي الملف بأول كلمة المسار (cyber / arabic / power) لييتوجّه للحساب الصح.", "",
              "جارفيس بيلتقطها، بيعمل المونتاج عالـ RTX 4070 (1080p60 · NVENC 14M · AAC 320k)، "
              "وبيبعتلك معاينة مع أزرار النشر. ما في نشر إلا بكبستك.",
              "", "⚙️ RTX 4070: %s" % rtx,
              "📥 ناطرين بالمجلد: %s" % (", ".join(waiting) if waiting else "ولا شي")]
    if w.get("state") == "error":
        lines.append("⚠️ آخر خطأ: %s" % w.get("msg", ""))
    return _send("\n".join(lines))


def publish_job(kind, arg=""):
    """/publish_tiktok | /publish_insta | /publish_both <job_id>: Yamen's manual tap. Nothing posts on its own."""
    import importlib, publish_manager
    pm = importlib.reload(publish_manager)
    qid = (arg or "").strip()
    item = pc.queue_get(qid)
    if not item:
        return _send("❌ ما لقيت فيديو بهالـ job_id: %s\nاكتب /waiting لتشوف الأرقام." % (qid or "—"))
    dest = {"tiktok": "ptt", "insta": "pig", "both": "pboth"}.get(kind)
    if not dest:
        return _send("؟")
    where = {"tiktok": "🎵 تيك توك", "insta": "📸 إنستغرام", "both": "🌍 تيك توك + إنستغرام"}[kind]
    _send("🚀 عم انشر %s على %s..." % (NAME.get(item.get("channel"), item.get("channel") or ""), where))
    out = pm.publish(qid, dest)
    return _send(pm.report(out) or ("✅ تم" if out.get("ok") else "❌ ما انتشر"))


def render_hero(arg=""):
    """/render_hero: scan the inbox now and finish any waiting clip on the RTX 4070 (after the PC comes on)."""
    import higgsfield_inbox as inbox, threading
    threading.Thread(target=inbox.scan, name="hero_scan").start()
    return _send("⚙️ عم افحص مجلد الاستلام وبكمّل أي لقطة ناطرة عالـ RTX 4070.")


def status_text():
    lines = ["🧠 Jarvis: حالة المنظومة"]
    b = brain()
    lines.append("🤖 النموذج الفعّال: %s" % (_label(b.get("provider")) if b.get("provider") else "⚠️ 8770 ما رد"))
    try:
        import remote_render as rr
        n = rr.node_status(0)
        lines.append("🖥 عقدة الرندر RTX 4070: %s" % (("✅ %s · %s" % (n.get("codec"), (n.get("gpu") or "").split(",")[1].strip() + " GPU"))
                                                     if n else "⛔ مطفية → الرندر عاللابتوب"))
    except Exception as e:
        lines.append("🖥 عقدة الرندر: ❌ %s" % e)
    try:
        import gpu_worker
        g = gpu_worker.status()
        lines.append("⚙️ FORGE (Heavy Render): %s · الطابور %d · أنجز %d (PC %d / لابتوب %d)" % (
            ("عم يرندر " + g["current"]) if g["current"] else "جاهز", g["queued"], g["done"], g.get("remote", 0), g.get("local", 0)))
    except Exception as e:
        lines.append("⚙️ FORGE: ❌ %s" % e)
    import jarvis_toolkit as tk
    up = _http(tk.MPT_URL + "/docs") if hasattr(tk, "MPT_URL") else _http("http://127.0.0.1:8090/docs")
    lines.append("🎬 MoneyPrinterTurbo: %s%s" % ("✅" if up == 200 else "❌", " · عم يرندر" if tk.mpt_rendering(window=600) else ""))
    lines.append("🏢 المقر (8780): %s" % ("✅" if _http("http://127.0.0.1:8780/api/sys") == 200 else "❌"))
    try:
        import datetime
        h = json.load(open(os.path.join(HERE, "logs", "healer.json"), encoding="utf-8"))
        lr = h.get("last_run")
        lines.append("🩺 Bob + Healer: آخر فحص %s" % (datetime.datetime.fromtimestamp(lr).strftime("%H:%M") if isinstance(lr, (int, float)) else lr or "?"))
    except Exception:
        pass
    try:
        import multi_config as mc
        h = mc.health(False)
        for acc, a in h["accounts"].items():
            ig, tt = a.get("instagram") or {}, a.get("tiktok")
            lines.append("%s: IG %s · TikTok %s" % (NAME.get(acc, acc), "✅" if ig.get("ok") else "❌",
                                                    "—" if tt is None else "✅" if tt.get("ok") else "❌"))
    except Exception as e:
        lines.append("📡 الحسابات: ❌ %s" % e)
    q = pc.queue_all()
    w = {}
    for v in q.values():
        if v.get("status") == "waiting":
            ch = v.get("channel") if v.get("channel") in NAME else "gta"
            w[ch] = w.get(ch, 0) + 1
    lines.append("📤 ناطرين كبستك: " + (" · ".join("%s %d" % (NAME[k], n) for k, n in w.items()) or "ولا شي"))
    try:
        import higgsfield_bridge as hb
        hs = hb.status()
        lines.append("🎥 Higgsfield (مجلد الاستلام): %s" % hs["why"])
    except Exception as e:
        lines.append("🎥 Higgsfield: ❌ %s" % e)
    lines.append("\n/render gta|cyber|arabic · /hero cyber|arabic|power · /render_hero · /waiting · /status · /model")
    lines.append("نشر (بعد المعاينة): /publish_tiktok · /publish_insta · /publish_both <job_id>")
    return "\n".join(lines)


def status():
    return _send(status_text())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(status_text())

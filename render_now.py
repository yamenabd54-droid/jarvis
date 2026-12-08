"""
render_now.py - the HQ "⚡ ابدأ ريندر الفيديو الآن" button (POST /api/render_now, key-protected).

  niche (@cybe.rch)  next ready 5-part arc episode from series/autonomous_ideas_vault.json -> niche render queue now
                     (no daily quota / hour gate). Vault empty -> Qwen writes a new arc in the background, then queues it.
  gta                the strongest GTA 6 trend from logs/trends.json that is not done yet -> GTA render queue now.

The render workers live in the Telegram bot and pick the job up within seconds. Publishing still needs Yamen's tap.
"""
import json, os, sys, threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq


def _tell(text):
    try:
        import gold_alert
        gold_alert.send_telegram(text)
    except Exception:
        pass


def niche(blocking=False):
    import media_engine as me
    t = me.feed(force=True)
    if t:
        hq.report("motion", "active", "⚡ Manual render: %s" % t[:50])
        _tell("⚡ رندر يدوي بلّش (@cybe.rch): %s" % t)
        return {"ok": True, "text": "⚡ بلّش الرندر: %s" % t}

    def bg():
        titles = me.generate()
        t2 = me.feed(force=True) if titles else None
        _tell("⚡ رندر يدوي (@cybe.rch): %s" % (("كتبت سلسلة جديدة وبلّشت: %s" % t2) if t2 else "Qwen ما قدر يكتب سلسلة هلأ"))
    if blocking:                                 # own process (HQ button): write the arc right here
        bg()
        return {"ok": True, "text": "arc written"}
    threading.Thread(target=bg, daemon=True).start()
    hq.report("architect", "active", "⚡ Manual render: writing a new 5-part arc first")
    return {"ok": True, "text": "🧠 المخزن فاضي: Qwen عم يكتب سلسلة جديدة (5-10 دقايق) وبعدها بيبلّش الرندر لحاله"}


def gta():
    import gta_autopilot as ga
    items = ga._load(ga.TRENDS, {}).get("items", [])
    for it in items:
        pos, known = ga.enqueue(it["url"], "gta", it["title"], it["src"])
        if not known:
            hq.report("clipper", "active", "⚡ Manual render: %s" % it["title"][:50])
            _tell("⚡ رندر يدوي بلّش (GTA): %s" % it["title"][:80])
            return {"ok": True, "text": "⚡ دخل الطابور (رقم %d): %s" % (pos, it["title"][:70])}
    return {"ok": False, "text": "ما في ترند GTA جديد بالقائمة هلأ. اطلب /trends أو ابعت رابط."}


def arabic():
    """Account 3: next part of the Arabic series (own process, blocking). Refuses while MPT renders something else."""
    import jarvis_toolkit as tk
    if tk.mpt_rendering(window=600):
        _tell("🎭 MPT مشغول برندر تاني هلأ. اكبس ⚡ بعد ما يخلص.")
        return {"ok": False, "text": "MPT busy"}
    import arabic_series
    r = arabic_series.run_next()
    _tell("🎭 المسلسلات العربية: %s" % r.get("text"))
    return r


def run(account, blocking=False):
    if account == "arabic":
        return arabic()
    if account == "power":                         # قواعد السلطة: no local engine - finish any waiting hero clip on the RTX 4070
        import higgsfield_inbox as inbox
        return inbox.scan()
    return niche(blocking) if account == "niche" else gta()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else "niche", blocking=True), ensure_ascii=False), flush=True)

"""
publish_common.py - shared helpers for publish_youtube.py / publish_instagram.py / publish_tiktok.py.

  env()          reads C:\\Users\\yamen\\Jarvis\\.env (keys stay out of the code and out of git)
  queue_get/set  logs/yt_queue.json: videos waiting for Yamen's tap in Telegram
  caption()      Arabic title, description and hashtags from the video's subject/script/keywords

Publishing only ever starts from Yamen's button tap in Telegram (jarvis_telegram.py).
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(HERE, "logs", "yt_queue.json")


def env(key=None, default=""):
    vals = {}
    try:
        for line in open(os.path.join(HERE, ".env"), encoding="utf-8-sig"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"')
    except OSError:
        pass
    if key is None:
        return vals
    return vals.get(key) or os.environ.get(key) or default


def missing(*keys):
    """Names of .env keys that are still empty - used for clear 'not set up yet' messages."""
    return [k for k in keys if not env(k)]


def queue_all():
    return json.load(open(QUEUE, encoding="utf-8")) if os.path.exists(QUEUE) else {}


def queue_get(qid):
    return queue_all().get(qid)


def queue_set(qid, **fields):
    q = queue_all()
    if qid in q:
        q[qid].update(fields)
        os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
        json.dump(q, open(QUEUE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _clean(t):
    return re.sub(r"\s+", " ", str(t or "")).strip()


def caption(item, limit=2200):
    """-> (title, description, tags). Arabic first, platform-neutral hashtags.
    English items (account 2, @cyber_chronos_ai, lang "en"): the ready English caption, no Arabic tags."""
    if item.get("lang") == "en":
        title = _clean(item.get("title")) or _clean(item.get("hook")) or "Cyber Chronos"
        desc = str(item.get("caption") or "").strip() or ("%s\n\n#Cyberpunk #Dystopia #SciFi #TechNoir #CyberChronos" % title)
        return title[:90], desc[:limit], ["Cyberpunk", "Dystopia", "SciFi", "TechNoir", "CyberChronos"]
    script = _clean(item.get("script"))
    title = _clean(item.get("title")) or (re.split(r"[؟?.!]", script)[0] if script else "فيديو من جارفيس")
    tags = [t.strip() for t in (item.get("keywords") or []) if str(t).strip()][:8]
    hashtags = " ".join("#" + re.sub(r"\s+", "_", t) for t in tags + ["هل_تعلم", "عربي"])
    desc = ("%s\n\n%s\n\n%s" % (title, script, hashtags)).strip()
    return title[:90], desc[:limit], tags


def result(ok, **kw):
    kw["ok"] = bool(ok)
    return kw

"""
hq_map.py - the Jarvis HQ office map as a small state manager (laptop only).

Independent offices on the map, each with its owner and role. report() mixes the REAL pipeline signals it can read
(clips waiting in the inbox, whether a render is running, reels waiting for a tap) with the office roster, so Jarvis
can give a live, honest report ("the robots are pulling a new clip; Layla is in her office"). It never invents
activity for the conversational team members - they are reported as available in their office.

  python hq_map.py            print the live office report (Arabic)
  python hq_map.py json       the raw office + signal state
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OFFICES = [
    {"id": "jarvis", "who": "جارفيس", "office": "المكتب المركزي", "role": "إدارة ومتابعة كل المشاريع", "live": True},
    {"id": "layla",  "who": "ليلى",   "office": "مكتب الفوود ترك", "role": "مشروع الفوود ترك والحسابات", "live": False},
    {"id": "nour",   "who": "نور",    "office": "مكتب الأسهم",     "role": "تحليل الأسهم والتداول", "live": False},
    {"id": "maya",   "who": "مايا",   "office": "مكتب الـ AI",     "role": "أخبار وفيديوهات الذكاء الاصطناعي", "live": False},
    {"id": "rania",  "who": "رانيا",  "office": "مكتب الإدارة",    "role": "السياسة والأوراق الرسمية والإدارة", "live": False},
    {"id": "robots", "who": "الروبوتات", "office": "ورشة الروبوتات", "role": "سحب ومعالجة ودمج الفيديوهات", "live": True},
]


def signals():
    """Real pipeline signals the map can read safely. Nothing here blocks or raises."""
    s = {"inbox_waiting": 0, "render_active": False, "reels_waiting": 0}
    try:
        import higgsfield_inbox as hb
        s["inbox_waiting"] = len(hb.waiting_clips())
    except Exception:
        pass
    try:
        import gpu_worker
        st = gpu_worker.status() if hasattr(gpu_worker, "status") else {}
        s["render_active"] = bool((st or {}).get("current"))
        s["gpu"] = (st or {}).get("node") or ""
    except Exception:
        pass
    try:
        import publish_common as pc
        qa = pc.queue_all()
        items = qa.values() if isinstance(qa, dict) else qa
        s["reels_waiting"] = sum(1 for it in items if it.get("status") == "waiting")
    except Exception:
        pass
    return s


def report():
    sg = signals()
    busy = sg["render_active"] or sg["inbox_waiting"]
    robots = "الروبوتات بورشتها عم تسحب/تعالج فيديو هلأ" if busy else "الروبوتات بورشتها جاهزة"
    if sg["inbox_waiting"]:
        robots += " (%d لقطة بالاستلام)" % sg["inbox_waiting"]
    team = "، ".join("%s بـ%s" % (o["who"], o["office"]) for o in OFFICES if o["id"] not in ("jarvis", "robots"))
    tap = (" · %d ريل ناطر كبستك" % sg["reels_waiting"]) if sg["reels_waiting"] else ""
    return "جارفيس بالمكتب المركزي عم يتابع. %s. %s — كل وحدة بمكتبها جاهزة%s." % (robots, team, tap)


def state():
    return {"offices": OFFICES, "signals": signals(), "report": report()}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if sys.argv[1:2] == ["json"]:
        print(json.dumps(state(), ensure_ascii=False, indent=1))
    else:
        print(report())

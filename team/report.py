"""
team/report.py - one standard Telegram format for every finished agent run (see team/checklists.md).

  from team.report import card
  card("قص ريلز: GTA 6 trailer", r"C:\\...\\clip.mp4", "اختار القناة من الأزرار تحت 👇", "ابعتلي رابط تاني")

  ✅ تم: [Action]
  📁 الملفات: [Path]
  ⚠️ بانتظار قرارك: [Inline Buttons]
  ➡️ التالي: [Next recommended task]
"""
NONE = "—"


def card(action, files=None, decision=None, next_step=None, limit=1024):
    """Telegram caption limit is 1024 chars (videos/documents); long actions are cut, the other lines are kept."""
    if isinstance(files, (list, tuple)):
        files = "\n".join(str(f) for f in files if f) or None
    tail = "\n".join([
        "📁 الملفات: %s" % (files or NONE),
        "⚠️ بانتظار قرارك: %s" % (decision or "ولا شي، كله تمام"),
        "➡️ التالي: %s" % (next_step or NONE),
    ])
    head = "✅ تم: %s" % str(action or "").strip()
    room = max(40, limit - len(tail) - 1)
    if len(head) > room:
        head = head[:room - 1] + "…"
    return head + "\n" + tail

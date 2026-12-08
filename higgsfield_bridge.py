"""
higgsfield_bridge.py - status shim between the Higgsfield inbox (higgsfield_inbox.py) and the HQ / FORGE / Telegram.

No Higgsfield API, no API key, no browser automation. Yamen makes the hero clips himself on higgsfield.ai in his
own browser (his subscription / free points) and drops them into the Higgsfield_Inbox folder. higgsfield_inbox watches the
folder and finishes each clip on the PC RTX 4070 (render node :8095). This module only reports status.

  python higgsfield_bridge.py                    status
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import higgsfield_inbox as inbox

POLICY_LINE = "Never call Fal.ai or external video APIs"


class Locked(RuntimeError):
    pass


def policy_locked():
    """True while CLAUDE.md forbids external video services or the approval rule is gone (Yamen edits CLAUDE.md)."""
    try:
        t = open(os.path.join(HERE, "CLAUDE.md"), encoding="utf-8").read().lower()
    except OSError:
        return True
    return POLICY_LINE.lower() in t or "cost gate" not in t


def status():
    """State for the HQ / FORGE / Telegram. 'web' key kept for the HQ: ready | pulling | error (inbox states)."""
    locked = policy_locked()
    w = inbox.get_state()
    st = w.get("state", "ready")
    try:
        import remote_render as rr
        rtx = bool(rr.node_status(0))
    except Exception:
        rtx = False
    waiting = len(inbox.waiting_clips())
    why = ("CLAUDE.md forbids external video services" if locked else
           "processing: " + w.get("msg", "") if st == "pulling" else
           "error: " + w.get("msg", "") if st == "error" else
           "%d clip(s) in inbox, RTX %s" % (waiting, "on" if rtx else "off") if waiting else
           "watching Higgsfield_Inbox")
    return {"mode": "inbox", "locked": locked, "ready": not locked, "why": why,
            "web": st, "web_msg": w.get("msg", ""), "inbox": inbox.INBOX, "waiting": waiting, "rtx": rtx}


def gpu_finish(name=""):
    """Manual re-scan of the inbox (e.g. /render_hero after the PC comes on)."""
    return inbox.scan()


def is_button(data):
    return False


def on_button(data):
    return "النظام صار مجلد استلام: حط اللقطة بـ Higgsfield_Inbox وبيكمّل لحاله."


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(status(), ensure_ascii=False, indent=1))

"""
network_inbox_watcher.py - watch a Higgsfield inbox that lives on the PC (RTX 4070), over a network share.

Runs on the LAPTOP (Jarvis HQ). Zero Jarvis code goes on the PC: the PC only shares the drop folder and runs the
render node (:8095, Tailscale). Yamen drops a clip into the shared folder on the PC; this watcher (on the laptop)
sees it within POLL seconds and hands it to the SAME pipeline as the local inbox:

  higgsfield_inbox.process_one -> power clip -> power_studio.build62 (merge + Arabic Hamed voice-over +
  burned harakat subtitles, exactly 62 s) -> heavy encode on the PC RTX 4070 (h264_nvenc) via remote_render.

Set the share path once (UNC to the PC), then run:

  setx JARVIS_NET_INBOX \\\\PC-IP\\Higgsfield_Inbox
  python network_inbox_watcher.py            status (is the share reachable? what is waiting?)
  python network_inbox_watcher.py scan       process whatever is waiting now
  python network_inbox_watcher.py watch      loop forever (every POLL seconds) - what the bot runs

Nothing publishes by itself; every finished reel waits for Yamen's tap (publish_manager buttons).
"""
import os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import higgsfield_inbox as hb

# UNC path to the shared Higgsfield_Inbox ON THE PC, e.g. \\100.78.65.98\Higgsfield_Inbox or \\PC-NAME\Higgsfield_Inbox.
# Fallbacks keep the local C:\RenderNode path working too; the watcher skips any folder that is not reachable.
NET_INBOX = os.environ.get("JARVIS_NET_INBOX", "").strip()
POLL = int(os.environ.get("HF_INBOX_POLL", "20"))


def _targets():
    """Every network/extra inbox this watcher adds on top of the local ones, de-duplicated."""
    out = []
    for p in [NET_INBOX, r"C:\RenderNode\Higgsfield_Inbox"]:
        if p and p not in out:
            out.append(p)
    return out


def _ensure_watched():
    """Register the network share(s) with higgsfield_inbox so its scan() covers them with the exact same pipeline."""
    for p in _targets():
        if p not in hb.INBOXES:
            hb.INBOXES.append(p)


def reachable(path):
    try:
        return bool(path) and os.path.isdir(path)
    except OSError:
        return False


def scan():
    _ensure_watched()
    return hb.scan()                                 # reuse: stability check, .mp4.mp4 fix, channel detect, build62, RTX, preview


def watch():
    _ensure_watched()
    print("network watcher up. watching: %s (every %ds)" % (", ".join(_targets()) or "(none set)", POLL), flush=True)
    while True:
        try:
            scan()
        except Exception as e:
            print("net_inbox:", e, flush=True)
        time.sleep(POLL)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] == ["watch"]:
        watch()
    elif a[:1] == ["scan"]:
        import json
        print(json.dumps(scan(), ensure_ascii=False))
    else:
        import json
        print(json.dumps({"net_inbox_env": NET_INBOX or "(JARVIS_NET_INBOX not set)",
                          "targets": [{"path": p, "reachable": reachable(p)} for p in _targets()],
                          "local_inboxes": hb.INBOXES, "poll_seconds": POLL}, ensure_ascii=False, indent=1))

"""
gpu_worker.py - FORGE, the Heavy Render / AI Video Specialist (HQ agent id "gpu").

Owns the heavy lane. Every heavy encode (cinema overlay, GTA clip + montage, Arabic cinema finish) goes through
its queue in this process, one at a time, to the PC render node (RTX 4070, NVENC, Tailscale :8095) via render_route,
with the laptop as automatic fallback. Light work (scripts, TTS, MPT stock assembly, whisper) never waits here.

  run(cmd, local, cwd, filter_files)     heavy encode, wait for it (pipelines that need the file right away)
  submit(cmd, local, cwd, filter_files, on_done=None) -> Future     async: the caller goes on with its next job
  run_gpu(cmd)                           heavy encode on the RTX 4070 only (Higgsfield hero reels): PC off -> error
  scan_higgs()                           finish clips waiting in Higgsfield_Inbox on the RTX 4070
  status()                               queue, current job, node + GPU load (HQ /api/gpu, Telegram /status)

  python gpu_worker.py                   status
"""
import concurrent.futures as cf, json, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hq_telemetry as hq

AGENT = "gpu"
_pool = cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix="gpu_forge")   # one heavy encode at a time
_lock = threading.Lock()
_state = {"queued": 0, "current": "", "done": 0, "remote": 0, "local": 0, "last": "", "since": time.time()}


def _label(cmd):
    return os.path.basename(str(cmd[-1]))[:48] if cmd else "?"


def _job(cmd, local, cwd, filter_files):
    import render_route
    with _lock:
        _state["queued"] -= 1
        _state["current"] = _label(cmd)
    hq.report(AGENT, "active", "Rendering %s on %s" % (_state["current"], "RTX 4070" if node() else "laptop (PC off)"))
    t = time.time()
    try:
        how = render_route.route(cmd, local, cwd=cwd, filter_files=filter_files)
        with _lock:
            _state["done"] += 1
            _state[how] = _state.get(how, 0) + 1
            _state["last"] = "%s · %s · %.0f s" % (_state["current"], how, time.time() - t)
        hq.report(AGENT, "done" if not _state["queued"] else "active", "✅ %s" % _state["last"])
        return how
    except Exception as e:
        hq.report(AGENT, "error", "Render failed: %s" % str(e)[:100])
        raise
    finally:
        with _lock:
            _state["current"] = ""


def submit(cmd, local, cwd=None, filter_files=(), on_done=None):
    with _lock:
        _state["queued"] += 1
    hq.report(AGENT, "active", "Queued: %s (%d waiting)" % (_label(cmd), _state["queued"]))
    f = _pool.submit(_job, cmd, local, cwd, tuple(filter_files))
    if on_done:
        f.add_done_callback(lambda fu: on_done(fu))
    return f


def run(cmd, local, cwd=None, filter_files=()):
    return submit(cmd, local, cwd, filter_files).result()


def node():
    try:
        import remote_render as rr
        return rr.node_status()
    except Exception:
        return None


def _gpu_job(cmd):
    import remote_render as rr
    with _lock:
        _state["queued"] -= 1
        _state["current"] = _label(cmd)
    t = time.time()
    try:
        if not rr.node_status(0):
            raise RuntimeError("RTX 4070 render node is off (no laptop fallback for this job)")
        hq.report(AGENT, "active", "Rendering %s on RTX 4070 (exclusive)" % _state["current"])
        rr.run_ffmpeg(cmd, fallback_local=False)
        if not (os.path.exists(cmd[-1]) and os.path.getsize(cmd[-1]) > 10000):
            raise RuntimeError("render node returned no usable file")
        with _lock:
            _state["done"] += 1
            _state["remote"] = _state.get("remote", 0) + 1
            _state["last"] = "%s · remote · %.0f s" % (_state["current"], time.time() - t)
        hq.report(AGENT, "done" if not _state["queued"] else "active", "✅ %s" % _state["last"])
        return "remote"
    except Exception as e:
        hq.report(AGENT, "error", "RTX render failed: %s" % str(e)[:100])
        raise
    finally:
        with _lock:
            _state["current"] = ""


def run_gpu(cmd):
    """Heavy encode on the PC RTX 4070 only (same one-at-a-time queue). Raises if the PC is off - never the laptop."""
    with _lock:
        _state["queued"] += 1
    hq.report(AGENT, "active", "Queued (RTX only): %s" % _label(cmd))
    return _pool.submit(_gpu_job, cmd).result()


def scan_higgs():
    """Finish any Higgsfield clip waiting in Higgsfield_Inbox on the RTX 4070 (Yamen drops clips there himself)."""
    import higgsfield_inbox as inbox
    return inbox.scan()


def status():
    n = node()
    gpu = (n or {}).get("gpu") or ""
    parts = [x.strip() for x in gpu.split(",")]
    with _lock:
        s = dict(_state)
    s.update(node="up" if n else "down", codec=(n or {}).get("codec"), gpu_name=parts[0] if parts else "",
             gpu_load=parts[1] if len(parts) > 1 else "", vram=" / ".join(parts[2:4]) if len(parts) > 3 else "")
    try:
        import higgsfield_bridge as hb
        h = hb.status()
        s["higgs"] = {"locked": h["locked"], "ready": h["ready"], "why": h["why"], "web": h["web"], "web_msg": h["web_msg"],
                      "waiting": h.get("waiting", 0), "rtx": h.get("rtx", False)}
    except Exception as e:
        s["higgs"] = {"error": str(e)}
    return s


def start_in_background():
    """Bot start: heartbeat so the HQ shows FORGE idle / rendering / GPU load even between jobs."""
    def beat():
        while True:
            s = status()
            if not s["current"] and not s["queued"]:
                hq.report(AGENT, "idle", "GPU %s · %s" % (s["node"], ("load " + s["gpu_load"]) if s["gpu_load"] else "laptop fallback"))
            time.sleep(120)
    threading.Thread(target=beat, daemon=True, name="gpu_beat").start()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(status(), ensure_ascii=False, indent=1))

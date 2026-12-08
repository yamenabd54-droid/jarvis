"""
remote_render.py - laptop side. Drop this file next to the MPT render engine / clipper.

Sends an ffmpeg job to the PC's RTX 4070 over Tailscale and brings the finished
video back to the same output path. If the PC is off or unreachable (e.g. you're gaming
with it shut down), it silently renders locally on the laptop instead.

.env on the laptop:
    RENDER_NODE_URL=http://100.x.y.z:8095      # PC's Tailscale IP (tailscale ip -4 on the PC)
    RENDER_NODE_TOKEN=<contents of render_token.txt on the PC>

Change in your engine - wherever it does:
    subprocess.run(cmd, check=True)
do:
    from remote_render import run_ffmpeg
    run_ffmpeg(cmd)

`cmd` is your normal local ffmpeg list, e.g.
    ["ffmpeg", "-y", "-i", r"C:\\clips\\a.mp4", "-i", "music.mp3",
     "-vf", "scale=1080:1920,fps=60", "-c:v", "libx264", "-crf", "18", r"C:\\out\\final.mp4"]
Every local file in it is uploaded, -c:v libx264/-crf/-preset are swapped for NVENC on the PC,
and the result is downloaded to C:\\out\\final.mp4.

Files referenced *inside* a filter string (subtitles=..., movie=..., fontfile=...) are not
auto-detected; pass them via extra_files=[path, ...] and they'll be uploaded and rewritten.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

def _load_dotenv():
    """Read RENDER_* keys from the .env next to this file (no python-dotenv needed). Real env vars win."""
    f = Path(__file__).resolve().with_name(".env")
    if not f.is_file():
        return
    for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
        k, sep, v = line.strip().partition("=")
        if sep and k.strip().startswith("RENDER_NODE_"):
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()
NODE_URL = os.getenv("RENDER_NODE_URL", "").rstrip("/")
NODE_TOKEN = os.getenv("RENDER_NODE_TOKEN", "")
RUN_TIMEOUT = int(os.getenv("RENDER_NODE_TIMEOUT", "7200"))
_health_cache: tuple[float, dict | None] = (0.0, None)


class RemoteRenderError(RuntimeError):
    pass


def _req(method: str, path: str, data=None, headers=None, timeout=60):
    h = {"Authorization": f"Bearer {NODE_TOKEN}", **(headers or {})}
    return urllib.request.urlopen(urllib.request.Request(NODE_URL + path, data=data, headers=h, method=method),
                                  timeout=timeout)


def _json(method: str, path: str, body: dict | None = None, timeout=60) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    with _req(method, path, data, {"Content-Type": "application/json"} if data else None, timeout) as r:
        return json.loads(r.read())


def node_status(max_age: float = 30) -> dict | None:
    """Returns the PC's /health dict, or None if it's off/unreachable. Cached for 30s."""
    global _health_cache
    if not (NODE_URL and NODE_TOKEN):
        return None
    ts, val = _health_cache
    if time.time() - ts < max_age:
        return val
    try:
        val = _json("GET", "/health", timeout=3)
    except Exception:
        val = None
    _health_cache = (time.time(), val)
    return val


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)[-100:]


def run_remote(cmd: list[str], extra_files: list[str] | None = None, gpu: bool = True) -> dict:
    args = list(cmd[1:] if Path(cmd[0]).stem.lower() == "ffmpeg" else cmd)
    args = [a for a in args if a not in ("-y", "-n", "-nostdin")]
    local_out = Path(args[-1])

    # map every existing local file in the command (+ extra_files) to a safe remote name
    uploads: dict[str, str] = {}
    for i, a in enumerate(args[:-1]):
        if os.path.isfile(a):
            uploads.setdefault(a, f"in{len(uploads)}_{_safe(Path(a).name)}")
            args[i] = uploads[a]
    for p in extra_files or []:
        remote = uploads.setdefault(p, f"in{len(uploads)}_{_safe(Path(p).name)}")
        variants = {p, p.replace("\\", "/"), p.replace("\\", "/").replace(":", "\\:")}
        args = [_replace_all(a, variants, remote) for a in args]
    remote_out = "out_" + _safe(local_out.name)
    args[-1] = remote_out

    job = _json("POST", "/jobs")["job"]
    try:
        for local, remote in uploads.items():
            size = os.path.getsize(local)
            with open(local, "rb") as fh:
                with _req("PUT", f"/jobs/{job}/files/{remote}", fh,
                          {"Content-Length": str(size), "Content-Type": "application/octet-stream"},
                          timeout=600) as r:
                    r.read()

        res = _json("POST", f"/jobs/{job}/run", {"args": args, "gpu": gpu}, timeout=RUN_TIMEOUT)
        if not res.get("ok"):
            raise RemoteRenderError(f"ffmpeg failed on render node (rc={res.get('returncode')}):\n{res.get('log')}")

        local_out.parent.mkdir(parents=True, exist_ok=True)
        tmp = local_out.with_suffix(local_out.suffix + ".part")
        with _req("GET", f"/jobs/{job}/files/{remote_out}", timeout=600) as r, open(tmp, "wb") as fh:
            shutil.copyfileobj(r, fh, 1024 * 1024)
        os.replace(tmp, local_out)
        return res
    finally:
        try:
            _json("DELETE", f"/jobs/{job}", timeout=10)
        except Exception:
            pass


def _replace_all(s: str, olds: set[str], new: str) -> str:
    for o in olds:
        s = s.replace(o, new)
    return s


def run_ffmpeg(cmd: list[str], extra_files: list[str] | None = None, gpu: bool = True,
               fallback_local: bool = True) -> str:
    """Render on the PC if it's up, otherwise locally. Returns 'remote' or 'local'."""
    st = node_status()
    if st:
        try:
            res = run_remote(cmd, extra_files, gpu)
            print(f"[render] PC {st.get('codec')} done in {res['seconds']}s -> {cmd[-1]}")
            return "remote"
        except RemoteRenderError:
            raise  # a real ffmpeg error - local run would fail the same way
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            if not fallback_local:
                raise
            print(f"[render] PC unreachable mid-job ({e}); rendering locally")
    subprocess.run(cmd, check=True)
    return "local"


if __name__ == "__main__":
    print(json.dumps(node_status(0), indent=2) if node_status(0) else "Render node not reachable - check RENDER_NODE_URL/TOKEN")

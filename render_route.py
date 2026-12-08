"""
render_route.py - send a heavy ffmpeg encode to the PC render node (RTX 4070, NVENC, over Tailscale) via
remote_render.run_ffmpeg; when the PC is off, unreachable or the remote job fails, run the normal local command.

  route(cmd, local, cwd=None, filter_files=())
    cmd           the ffmpeg argv, output file last (the same list the local run uses)
    local         zero-arg callable doing today's local run (keeps cwd, BELOW_NORMAL priority, error handling)
    cwd           folder that relative names in cmd live in (the local run's cwd)
    filter_files  relative names used inside filter strings (ass=motion.ass): uploaded and rewritten for the PC
  -> "remote" or "local"
"""
import os

_IN_FILTER = ("-vf", "-af", "-filter_complex")


def route(cmd, local, cwd=None, filter_files=()):
    try:
        import remote_render as rr
        if not rr.node_status():
            local()
            return "local"
        base = cwd or os.getcwd()
        rcmd, extra = list(cmd), []
        for i, a in enumerate(rcmd[:-1]):             # inputs relative to the local cwd -> absolute
            if i and rcmd[i - 1] == "-i" and not os.path.isabs(a) and os.path.isfile(os.path.join(base, a)):
                rcmd[i] = os.path.join(base, a)
        if not os.path.isabs(rcmd[-1]):
            rcmd[-1] = os.path.join(base, rcmd[-1])
        for name in filter_files:                    # ass=motion.ass -> escaped absolute path, remote_render uploads + renames it
            p = os.path.abspath(os.path.join(base, name))
            esc = p.replace("\\", "/").replace(":", "\\:")
            rcmd = [a.replace(name, esc) if i and rcmd[i - 1] in _IN_FILTER else a for i, a in enumerate(rcmd)]
            extra.append(p)
        rr.run_ffmpeg(rcmd, extra_files=extra, fallback_local=False)
        out = rcmd[-1]
        if os.path.exists(out) and os.path.getsize(out) > 10000:
            return "remote"
        print("[render] PC returned no usable file; rendering locally", flush=True)
    except Exception as e:                             # PC off mid-job, NVENC error, ...: the laptop still delivers
        print("[render] PC render failed (%s); rendering locally" % str(e)[:300], flush=True)
    local()
    return "local"

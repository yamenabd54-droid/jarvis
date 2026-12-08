"""
render_cleanup.py - Bob's self-cleaning sweep (Task Scheduler "Jarvis_Render_Cleanup", every 6 h).

Moves render temp / cache older than 24 h to the Recycle Bin (recoverable). Finished videos are never touched:
  - MoneyPrinterTurbo: failed task folders (no final-*.mp4) + stock-clip cache      (jarvis_toolkit.mpt_cleanup)
  - %TEMP%\\motion_*      motion_studio work dirs
  - %TEMP%\\jarvis_diag_* diagnostics bundles (they hold code + masked logs)
Skips the whole run while MPT is rendering.

  python render_cleanup.py            sweep now
  python render_cleanup.py --dry      show what would go
"""
import glob, json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
HOURS = 24


def _old(p, cutoff):
    try:
        return os.path.getmtime(p) < cutoff
    except OSError:
        return False


def _size(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    return sum(os.path.getsize(os.path.join(r, n)) for r, _, fs in os.walk(p) for n in fs)


def sweep(dry=False):
    import jarvis_toolkit as tk
    import hq_telemetry as hq
    if tk.mpt_rendering(window=600):
        return {"ok": True, "skipped": "MPT is rendering"}
    cutoff = time.time() - HOURS * 3600
    tmp = tempfile.gettempdir()
    victims = [p for pat in ("motion_*", "jarvis_diag_*") for p in glob.glob(os.path.join(tmp, pat)) if _old(p, cutoff)]
    mb = round(sum(_size(v) for v in victims) / 1e6, 1)
    done = 0
    if not dry:
        from void_resolver import _recycle            # deletions go to the Recycle Bin (no extra package needed)
        done = sum(1 for v in victims if _recycle(v))
    mpt = tk.mpt_cleanup(hours=HOURS, dry_run=dry)
    res = {"ok": True, "dry": dry, "temp_items": len(victims), "temp_recycled": done, "temp_mb": mb, "mpt": mpt}
    if not dry:
        hq.report("sentry", "done", "🧹 Cleanup: %d temp items (%.0f MB) + MPT %s MB to Recycle Bin"
                  % (done, mb, mpt.get("mb", 0)))
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(sweep("--dry" in sys.argv), ensure_ascii=False, indent=1))

"""
deep_research.py - Jarvis bridge to the two external AI tools in plugins/ (isolated, each in its own venv):

  local-deep-research  (plugins/local_deep_research)  -> deep agentic web research, local Ollama. Wired to /deep_research.
  Soup / soup-cli      (plugins/soup)                 -> fine-tune / post-train LLMs on the RTX 4070 (future "Adam" model).

Jarvis never imports these into its own process; it shells out to each tool's own venv, so a broken dependency in a
plugin can never take down Jarvis. No cloud keys: deep research runs on the LOCAL / PC Ollama only.

  python deep_research.py "research question"      run a deep research now (prints the summary)
  python deep_research.py --status                 are the plugins installed and ready?
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LDR_DIR = os.path.join(HERE, "plugins", "local_deep_research")
LDR_PY = os.path.join(LDR_DIR, ".venv", "Scripts", "python.exe")
LDR_RUNNER = os.path.join(HERE, "plugins", "ldr_runner.py")
SOUP_DIR = os.path.join(HERE, "plugins", "soup")
SOUP_PY = os.path.join(SOUP_DIR, ".venv", "Scripts", "python.exe")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _ollama_url():
    """Prefer the PC RTX 4070 Ollama (brain.json pcOllama) when it answers, else local."""
    url = "http://127.0.0.1:11434"
    try:
        b = json.load(open(os.path.join(HERE, "brain.json"), encoding="utf-8"))
        pc = str(b.get("pcOllama") or "").rstrip("/")
        if pc:
            import urllib.request
            try:
                urllib.request.urlopen(pc + "/api/tags", timeout=3)
                return pc
            except Exception:
                pass
    except Exception:
        pass
    return url


def ready():
    return {"ldr_installed": os.path.exists(LDR_PY), "soup_installed": os.path.exists(SOUP_PY),
            "ollama": _ollama_url()}


def run(query, mode="quick", model=None, timeout=1200):
    """Deep research via local-deep-research in its own venv -> {ok, summary, ...}. Never raises."""
    query = str(query or "").strip()
    if not query:
        return {"ok": False, "error": "اكتب سؤال البحث بعد /deep_research"}
    if not os.path.exists(LDR_PY):
        return {"ok": False, "error": "local-deep-research مش مثبّت بعد (plugins/local_deep_research/.venv ناقص)"}
    env = dict(os.environ)
    env["JARVIS_OLLAMA"] = _ollama_url()
    env["JARVIS_LDR_MODE"] = "detailed" if mode == "detailed" else "quick"
    if model:
        env["JARVIS_LDR_MODEL"] = model
    try:
        r = subprocess.run([LDR_PY, LDR_RUNNER, query], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=env, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "البحث أخذ وقت أطول من المسموح"}
    line = (r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else ""
    try:
        return json.loads(line)
    except ValueError:
        return {"ok": False, "error": "LDR لم يرجّع نتيجة: %s" % ((r.stderr or r.stdout or "")[-300:])}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    a = sys.argv[1:]
    if a[:1] == ["--status"]:
        print(json.dumps(ready(), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(run(" ".join(a)), ensure_ascii=False, indent=1))

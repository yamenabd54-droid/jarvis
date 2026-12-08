"""
ldr_runner.py - runs INSIDE the local-deep-research venv (plugins/local_deep_research/.venv).
Jarvis calls this through deep_research.py; it never imports LDR into the main Jarvis process (isolation).

  <ldr-venv-python> ldr_runner.py "the research question"

Env:
  JARVIS_OLLAMA     Ollama base URL (default http://127.0.0.1:11434; the PC RTX Ollama when set by deep_research.py)
  JARVIS_LDR_MODEL  Ollama model name (default qwen2.5:7b)
  JARVIS_LDR_MODE   "quick" (default) or "detailed"
"""
import json, os, sys

os.environ.setdefault("OLLAMA_BASE_URL", os.environ.get("JARVIS_OLLAMA", "http://127.0.0.1:11434"))


def main():
    q = " ".join(sys.argv[1:]).strip()
    if not q:
        print(json.dumps({"ok": False, "error": "empty query"})); return
    model = os.environ.get("JARVIS_LDR_MODEL", "qwen2.5:7b")
    mode = os.environ.get("JARVIS_LDR_MODE", "quick")
    search = os.environ.get("JARVIS_LDR_SEARCH", "wikipedia")   # free, no API key (searxng default needs a self-hosted instance)
    override = {"llm.provider": "ollama", "llm.model": model, "llm.ollama.url": os.environ["OLLAMA_BASE_URL"],
                "llm.ollama.enable_thinking": False,   # qwen2.5:7b has no thinking mode -> 400 without this
                "search.tool": search}
    try:
        from local_deep_research.api import quick_summary, detailed_research
        fn = detailed_research if mode == "detailed" else quick_summary
        r = fn(q, provider="ollama", settings_override=override)
        out = {"ok": True, "summary": r.get("summary") or r.get("formatted_findings") or "",
               "iterations": r.get("iterations"), "questions": r.get("questions")}
    except Exception as e:
        out = {"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:400])}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jarvis_agent.py  -  Jarvis coding agent that can RUN commands, like Claude Code.

It writes code and proposes shell commands. Before ANY command runs, it shows
you the exact command and waits for you to press y/Enter. The command output is
fed back so Jarvis continues. There is NO blind-execution mode: every command is
confirmed by you, and a safety blocklist refuses obviously destructive commands
even if you confirm.

Model from config.json (use_deepseek). OPENROUTER_API_KEY from .env.
"""
import re, subprocess, shutil
import jarvis_brain as jb   # reuse chat(), pick_model(), .env key

# obviously destructive commands: refused even if you confirm
BLOCKED = re.compile(
    r"(?i)(\bformat\b|\bdiskpart\b|rm\s+-rf\s+/|Remove-Item.*-Recurse.*-Force.*[A-Za-z]:\\?\s*$|"
    r"\b(shutdown|Restart-Computer|Stop-Computer)\b|\breg\s+delete\b|\bbcdedit\b|"
    r"\bnet\s+user\b.*/add|Set-ExecutionPolicy|\bdel\s+/[sqf]\b|cipher\s+/w|"
    r"Invoke-WebRequest.*\|\s*iex|curl.*\|\s*(ba)?sh)")

BLOCK_SYSTEM = (
    "\n\nWhen a shell command is needed, put it ALONE inside a ```powershell or ```bash code "
    "block (one command block at a time). The user is asked to confirm before it runs; its "
    "output is returned to you as the next message. Do not claim a command ran until you get "
    "its output.")


def extract_cmd(text):
    """Return (lang, command) for the first shell code block, or (None, None)."""
    m = re.search(r"```(bash|sh|powershell|ps1|cmd)\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if not m:
        return None, None
    return m.group(1).lower(), m.group(2).strip()


def run_cmd(lang, cmd):
    if BLOCKED.search(cmd):
        return "REFUSED by safety blocklist (destructive command)."
    try:
        if lang in ("bash", "sh"):
            if not shutil.which("bash"):
                return "bash not available on this machine."
            p = subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True, timeout=120)
        else:
            p = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                               capture_output=True, text=True, timeout=120)
        out = (p.stdout or "") + (("\n[stderr]\n" + p.stderr) if p.stderr else "")
        return out.strip()[:4000] or "(no output)"
    except subprocess.TimeoutExpired:
        return "command timed out (120s)."
    except Exception as e:
        return "run error: %s" % e


def main():
    api_key = jb.t212.read_env(jb.t212.ENV_PATH).get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        print("OPENROUTER_API_KEY missing in .env"); return
    model = jb.pick_model()
    print("Jarvis agent | model:", model, "| runs commands only after you confirm. 'exit' to quit.")
    messages = [{"role": "system", "content": jb.SYSTEM_PROMPT + BLOCK_SYSTEM}]
    while True:
        try:
            user = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print(); break
        if not user:
            continue
        if user.lower() in ("exit", "quit", "q"):
            break
        messages.append({"role": "user", "content": user})
        # let Jarvis act, running confirmed commands and feeding back output
        for _ in range(8):   # max 8 command steps per user turn
            reply = jb.chat(messages, model, api_key)
            print("\n" + reply)
            messages.append({"role": "assistant", "content": reply})
            lang, cmd = extract_cmd(reply)
            if not cmd:
                break
            print("\n--- command to run (%s) ---\n%s" % (lang, cmd))
            ans = input("run this? [y/N] ").strip().lower()
            if ans not in ("y", "yes"):
                messages.append({"role": "user", "content": "User declined to run that command. Continue without it."})
                continue
            out = run_cmd(lang, cmd)
            print("\n[output]\n" + out)
            messages.append({"role": "user", "content": "Command output:\n" + out})
        # trim history, keep system prompt
        if len(messages) > 30:
            messages = [messages[0]] + messages[-28:]


if __name__ == "__main__":
    main()

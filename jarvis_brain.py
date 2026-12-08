#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jarvis_brain.py  -  Jarvis coding assistant via OpenRouter (interactive).

A direct coding agent: give it a task or an error, it returns clean, drop-in
code. Model picked from config.json (use_deepseek -> deepseek/deepseek-chat,
else openrouter/auto). OPENROUTER_API_KEY read from .env.

It only CHATS/returns code. It does not run commands by itself. To execute
something it writes, use the Jarvis server's run_command (which asks you first).
"""
import json, urllib.request, urllib.error
import trading212_check as t212   # reuse its .env reader

CONFIG_PATH = r"C:\Users\yamen\Jarvis\config.json"
OR_URL = "https://openrouter.ai/api/v1/chat/completions"
HISTORY_MAX = 12   # keep last N turns for context

SYSTEM_PROMPT = (
    "You are Jarvis, a senior software engineer and coding agent, like Claude Code. "
    "Be concise, direct and technical. When asked for code, a fix or a script, output "
    "production-ready, clean, drop-in code IMMEDIATELY, with the exact file path and only "
    "the lines that matter. Analyze errors deeply and give the fully fixed replacement. "
    "No business talk, no food-truck/catering, no life advice, no filler, no summaries. "
    "If a request is unclear, ask one short question. Reply in the user's language."
)


def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"use_deepseek": True}


def pick_model():
    return "deepseek/deepseek-chat" if load_config().get("use_deepseek", True) else "openrouter/auto"


def chat(messages, model, api_key):
    body = json.dumps({"model": model, "messages": messages}).encode("utf-8")
    req = urllib.request.Request(OR_URL, data=body, method="POST",
                                 headers={"Authorization": "Bearer " + api_key,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read().decode("utf-8"))
        return d["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        return "ERROR %d: %s" % (e.code, e.read().decode()[:300])
    except Exception as e:
        return "ERROR: %s" % e


def ask_jarvis(prompt):
    """One-shot helper (no history)."""
    api_key = t212.read_env(t212.ENV_PATH).get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return "OPENROUTER_API_KEY missing in .env"
    return chat([{"role": "system", "content": SYSTEM_PROMPT},
                 {"role": "user", "content": prompt}], pick_model(), api_key)


def main():
    api_key = t212.read_env(t212.ENV_PATH).get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        print("OPENROUTER_API_KEY missing in .env"); return
    model = pick_model()
    print("Jarvis coding agent | model:", model, "| type 'exit' to quit.")
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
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
        reply = chat(messages, model, api_key)
        print("\n" + reply)
        messages.append({"role": "assistant", "content": reply})
        # trim history but keep the system prompt
        if len(messages) > HISTORY_MAX * 2 + 1:
            messages = [messages[0]] + messages[-HISTORY_MAX * 2:]


if __name__ == "__main__":
    main()

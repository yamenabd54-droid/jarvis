"""History Limiter for Jarvis - reduces token usage.

Keeps: the System Prompt(s) at the start + only the last N messages.
Everything accumulated in the middle is cut.
"""

MAX_HISTORY_MESSAGES = 6  # last 4-6 messages (excluding system prompt)


def limit_history(messages, max_messages=MAX_HISTORY_MESSAGES):
    """messages: list of dicts like {"role": "...", "content": "..."}.
    The current user message must already be the last item in the list.
    Returns: [system messages] + [last max_messages non-system messages].
    """
    if not messages:
        return messages

    system_msgs = [m for m in messages if m.get("role") == "system"]
    other_msgs = [m for m in messages if m.get("role") != "system"]

    # last N messages only (the current message is the last one, so it is always kept)
    trimmed = other_msgs[-max_messages:] if max_messages > 0 else other_msgs[-1:]

    # Do not start with an orphan tool result or assistant reply:
    # the first kept message must be a user message so the API accepts it.
    while len(trimmed) > 1 and trimmed[0].get("role") != "user":
        trimmed = trimmed[1:]

    return system_msgs + trimmed


# ---- How to use in the main script ----
# from history_limiter import limit_history
#
# history.append({"role": "user", "content": user_text})
# messages_to_send = limit_history(history, max_messages=6)
# response = client.chat.completions.create(model=MODEL, messages=messages_to_send)
# history.append({"role": "assistant", "content": response.choices[0].message.content})
#
# Note: the full "history" list stays in memory/on disk; only the copy sent to the API is cut.

"""
env_check.py - startup check for keys in C:\\Users\\yamen\\Jarvis\\.env

Each bot calls  env_check.require("Vega_Trade_Bot", ["TELEGRAM_TOKEN", ...])  at startup.
For every key that is missing or empty it prints, and appends to logs/env_check.log, one line
naming the exact .env field to fill. It never prints key values and never stops the bot:
the bot keeps running and the part that needs the key reports its own error.

Fill keys with set_api_keys.bat (masked input, validation, backup).
"""
import datetime, os

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(HERE, ".env")
LOG = os.path.join(HERE, "logs", "env_check.log")

# what each service needs; the key window and .env.example use the same list
REQUIRED = {
    "Vega_Trade_Bot":        ["TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "TRADING212_KEY", "TRADING212_SECRET"],
    "Vega_Position_Guard":   ["TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "TRADING212_KEY", "TRADING212_SECRET"],
    "Jarvis_Healer":         ["TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"],
    "Jarvis_Security_Guard": ["TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"],
    "Jarvis_Honey_Trap":     ["TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"],
    "GTA_Publisher":         ["TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "IG_GTA_USERNAME", "IG_GTA_PASSWORD"],
}


def read_env(path=ENV_PATH):
    env = {}
    try:
        with open(path, encoding="utf-8-sig") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def _log(line):
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def require(service, keys=None):
    """-> list of missing key names (empty list = all good)."""
    keys = keys or REQUIRED.get(service, [])
    env = read_env()
    missing = [k for k in keys if not (env.get(k) or "").strip()]
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not os.path.exists(ENV_PATH):
        _log("%s [ERROR] %s: %s not found - run set_api_keys.bat" % (now, service, ENV_PATH))
    for k in missing:
        _log("%s [ERROR] %s: fill %s= in %s (run set_api_keys.bat)" % (now, service, k, ENV_PATH))
    if not missing:
        _log("%s [ok] %s: all required .env keys are set" % (now, service))
    return missing


if __name__ == "__main__":
    bad = 0
    for svc in REQUIRED:
        bad += len(require(svc))
    print("missing fields:", bad)

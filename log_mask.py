"""
log_mask.py - one masking function for every Jarvis log write.

mask(text): values of keys matching token|key|secret|password|cookie|session|bearer -> ***, plus Bearer headers,
Telegram bot tokens inside URLs (bot123456:ABC...) and long sk-/hf- style API keys.
install(): wraps sys.stdout / sys.stderr so everything the process prints (= the bot log) goes through mask().
"""
import re, sys

_KV = re.compile(r'(?i)((?:token|key|secret|password|passwd|cookie|session|bearer|auth)[\w.-]*["\']?\s*[=:]\s*["\']?)([^\s"\',;&]+)')
_BEARER = re.compile(r'(?i)(bearer\s+)\S+')
_TGBOT = re.compile(r'(bot)\d{6,}:[\w-]{20,}')
_APIKEY = re.compile(r'\b(sk|hf|pk|rk)[-_][A-Za-z0-9_-]{16,}\b')


def mask(text):
    s = str(text)
    s = _BEARER.sub(r'\1***', s)
    s = _KV.sub(r'\1***', s)
    s = _TGBOT.sub(r'\1***', s)
    return _APIKEY.sub(r'\1-***', s)


class _Masked:
    def __init__(self, stream):
        self._s = stream

    def write(self, data):
        return self._s.write(mask(data))

    def __getattr__(self, name):
        return getattr(self._s, name)


def install():
    for name in ("stdout", "stderr"):
        st = getattr(sys, name)
        if st is not None and not isinstance(st, _Masked):
            setattr(sys, name, _Masked(st))

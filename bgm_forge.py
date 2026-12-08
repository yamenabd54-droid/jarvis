"""
bgm_forge.py - local soundtrack generator for @cyber_chronos_ai (numpy + ffmpeg, no downloads, no external APIs).

Builds instrumental Dark Synthwave / Dystopian Ambient beds procedurally (detuned saw pads, sub bass, arps, drums,
rain / static textures, risers, convolution reverb) from a per-episode recipe. The music is generated here, so it is
Jarvis' own work: royalty-free, no licence or attribution issues on Instagram / TikTok.

Files: assets/bgm_cyber/partNN.mp3 (48 s, loops cleanly; motion_studio loops / trims it to the reel and ducks it).

  python bgm_forge.py all          make every missing part02..part10 (+ part01)
  python bgm_forge.py 5 --force    rebuild one part
  python bgm_forge.py list
"""
import os, subprocess, sys, tempfile, wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets", "bgm_cyber")
SR = 44100
DUR = 48.0
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}

# part: bpm, key, scale, progression (scale degrees), layers + mood
RECIPES = {
    1: dict(bpm=85, key="E", minor=True, prog=[0, 5, 3, 4], layers="pad sub pulse kick heart static riser", cutoff=900),
    2: dict(bpm=80, key="D", minor=True, prog=[0, 3, 5, 4], layers="pad sub rain kick_sparse brass", cutoff=750),
    3: dict(bpm=95, key="E", minor=True, prog=[0, 0, 5, 6], layers="dist_bass kick snare clicks pad", cutoff=1100),
    4: dict(bpm=70, key="F#", minor=True, prog=[0, 5, 2, 6], layers="pad glass_arp sub_sparse static", cutoff=1400),
    5: dict(bpm=110, key="A", minor=True, prog=[0, 5, 3, 6], layers="pump_pad arp sub kick hats", cutoff=1600),
    6: dict(bpm=128, key="C", minor=True, prog=[0, 0, 5, 6], layers="dist_bass kick snare hats siren pad", cutoff=1300),
    7: dict(bpm=140, key="D", minor=True, prog=[0, 5, 3, 4], layers="octave_bass kick snare hats pad riser", cutoff=1800),
    8: dict(bpm=90, key="G", minor=True, prog=[0, 3, 4, 0], layers="pad warm_lead sub kick_slow crowd", cutoff=1000),
    9: dict(bpm=120, key="B", minor=True, prog=[0, 0, 5, 5], layers="tick sub kick riser glitch pad", cutoff=1200),
    10: dict(bpm=60, key="C", minor=False, prog=[0, 5, 3, 4], layers="soft_pad keys hum", cutoff=1500),
}


def freq(midi):
    return 440.0 * 2 ** ((midi - 69) / 12.0)


def scale_note(root, deg, minor):
    steps = [0, 2, 3, 5, 7, 8, 10] if minor else [0, 2, 4, 5, 7, 9, 11]
    return root + steps[deg % 7] + 12 * (deg // 7)


def lowpass(x, cutoff, q=0.7):
    """Smooth FFT low-pass (whole buffer)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / np.sqrt(1 + (f / cutoff) ** (4 * q + 2))
    return np.fft.irfft(X, len(x))


def highpass(x, cutoff):
    return x - lowpass(x, cutoff)


def reverb(x, secs=2.8, mix=0.35, seed=1):
    rng = np.random.default_rng(seed)
    n = int(secs * SR)
    ir = rng.standard_normal(n) * np.exp(-np.linspace(0, 7, n))
    ir = lowpass(ir, 5000)
    ir /= np.sqrt(np.sum(ir ** 2))
    L = len(x) + n
    y = np.fft.irfft(np.fft.rfft(x, L) * np.fft.rfft(ir, L), L)[:len(x) + n]
    wet = y[:len(x)].copy()
    wet[:n] += y[len(x):len(x) + n]               # wrap the tail -> seamless loop
    return x * (1 - mix) + wet * mix


def saw(f, t, phase=0.0):
    return 2 * np.mod(f * t + phase, 1.0) - 1


def env(n, a=0.005, d=0.2, s=0.0, curve=4.0):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4))
    rel = np.exp(-curve * np.maximum(0, t - a) / max(d, 1e-3))
    return e * (s + (1 - s) * rel)


class Track:
    def __init__(self, r, seed):
        self.r, self.rng = r, np.random.default_rng(seed)
        self.n = int(DUR * SR)
        self.t = np.arange(self.n) / SR
        self.beat = 60.0 / r["bpm"]
        self.L, self.R = np.zeros(self.n), np.zeros(self.n)
        self.root = 36 + NOTE[r["key"]]            # C2-based
        bars = DUR / (4 * self.beat)
        self.chord_len = max(1, int(round(bars / len(r["prog"])))) * 4 * self.beat

    def add(self, sig, gain=1.0, pan=0.0):
        self.L += sig * gain * (1 - max(0, pan))
        self.R += sig * gain * (1 + min(0, pan))

    def hit(self, sound, times, gain=1.0, pan=0.0):
        buf = np.zeros(self.n)
        for tt in times:
            i = int(tt * SR)
            if 0 <= i < self.n:
                k = min(len(sound), self.n - i)
                buf[i:i + k] += sound[:k]
        self.add(buf, gain, pan)

    def chord_at(self, tt):
        return self.r["prog"][int(tt // self.chord_len) % len(self.r["prog"])]

    def steps(self, div):
        return np.arange(0, DUR, self.beat / div)

    # ---------- layers ----------
    def pad(self, gain=0.22, cutoff=None, pump=False, soft=False):
        cutoff = cutoff or self.r["cutoff"]
        for side, pan in ((0.0, -0.6), (0.37, 0.6)):
            sig = np.zeros(self.n)
            for ci in range(int(np.ceil(DUR / self.chord_len))):
                a, b = int(ci * self.chord_len * SR), min(self.n, int((ci + 1) * self.chord_len * SR))
                deg = self.r["prog"][ci % len(self.r["prog"])]
                tt = self.t[a:b]
                for k, iv in enumerate((0, 2, 4, 6)):
                    m = scale_note(self.root + 24, deg + iv, self.r["minor"])
                    for det in (-0.12, 0.0, 0.11):
                        osc = np.sin(2 * np.pi * freq(m + det) * tt + side) if soft else saw(freq(m + det), tt, side + k * 0.13)
                        sig[a:b] += osc * (0.6 if k == 3 else 1.0)
                fade = min(int(0.4 * SR), (b - a) // 4)
                sig[a:a + fade] *= np.linspace(0, 1, fade)
                sig[b - fade:b] *= np.linspace(1, 0, fade)
            sig = lowpass(sig, cutoff)
            sig *= 0.75 + 0.25 * np.sin(2 * np.pi * self.t / (self.chord_len * 2))
            if pump:
                ph = np.mod(self.t, self.beat) / self.beat
                sig *= 0.35 + 0.65 * np.minimum(1, ph * 3)
            self.add(sig / 12, gain, pan)

    def sub(self, gain=0.5, sparse=False, pulse=False):
        sig = np.zeros(self.n)
        div = 0.5 if sparse else (2 if pulse else 1)
        for tt in self.steps(div):
            m = scale_note(self.root, self.chord_at(tt), self.r["minor"])
            n = int(self.beat / div * SR * 0.95)
            seg = np.sin(2 * np.pi * freq(m) * np.arange(n) / SR) * env(n, 0.01, self.beat / div * 0.9, 0.3)
            i = int(tt * SR)
            k = min(n, self.n - i)
            sig[i:i + k] += seg[:k]
        self.add(lowpass(sig, 180), gain)

    def dist_bass(self, gain=0.30, octave=False):
        sig = np.zeros(self.n)
        for j, tt in enumerate(self.steps(2)):
            m = scale_note(self.root + 12, self.chord_at(tt), self.r["minor"]) + (12 if octave and j % 2 else 0)
            n = int(self.beat / 2 * SR)
            x = np.arange(n) / SR
            seg = (saw(freq(m), x) + saw(freq(m) * 1.005, x)) * env(n, 0.003, 0.18, 0.2)
            i = int(tt * SR)
            k = min(n, self.n - i)
            sig[i:i + k] += seg[:k]
        sig = np.tanh(lowpass(sig, 900 if octave else 650) * 2.2)
        self.add(sig, gain)

    def kick(self, gain=0.75, every=1.0):
        n = int(0.32 * SR)
        x = np.arange(n) / SR
        f = 45 + 110 * np.exp(-x * 28)
        snd = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.001, 0.28, 0.0, 5)
        self.hit(snd, np.arange(0, DUR, self.beat * every), gain)

    def heart(self, gain=0.45):
        n = int(0.2 * SR)
        x = np.arange(n) / SR
        snd = np.sin(2 * np.pi * (40 + 40 * np.exp(-x * 30)) * x) * env(n, 0.002, 0.15)
        times = [b + o for b in np.arange(0, DUR, self.beat * 2) for o in (0, 0.22)]
        self.hit(lowpass(snd, 200), times, gain)

    def snare(self, gain=0.30):
        n = int(0.25 * SR)
        noise = highpass(lowpass(self.rng.standard_normal(n), 6000), 900) * env(n, 0.001, 0.16)
        tone = np.sin(2 * np.pi * 185 * np.arange(n) / SR) * env(n, 0.001, 0.08)
        self.hit(noise * 0.8 + tone * 0.5, np.arange(self.beat, DUR, self.beat * 2), gain)

    def hats(self, gain=0.10, div=2, pan=0.3):
        n = int(0.06 * SR)
        snd = highpass(self.rng.standard_normal(n), 7000) * env(n, 0.001, 0.04)
        times = self.steps(div)
        times = times[1::2] if div == 2 else times
        self.hit(snd, times, gain, pan)

    def arp(self, gain=0.12, glass=False):
        sig = np.zeros(self.n)
        div = 2 if glass else 4
        pattern = [0, 2, 4, 7, 4, 2, 9, 4]
        for j, tt in enumerate(self.steps(div)):
            m = scale_note(self.root + (48 if glass else 36), self.chord_at(tt) + pattern[j % 8], self.r["minor"])
            n = int(self.beat / div * SR)
            x = np.arange(n) / SR
            osc = np.sin(2 * np.pi * freq(m) * x) + 0.3 * np.sin(2 * np.pi * freq(m) * 3.01 * x) if glass else \
                np.sign(np.sin(2 * np.pi * freq(m) * x)) * 0.6 + saw(freq(m) * 1.003, x) * 0.4
            seg = osc * env(n, 0.002, 0.12 if not glass else 0.4)
            i = int(tt * SR)
            k = min(n, self.n - i)
            sig[i:i + k] += seg[:k]
        sig = lowpass(sig, 2600 if not glass else 5000)
        d = int(self.beat * 0.75 * SR)                     # dotted-8th delay, ping-pong
        dl = np.roll(sig, d) * 0.45
        self.L += (sig + dl) * gain
        self.R += (sig + np.roll(dl, d) * 0.6) * gain

    def rain(self, gain=0.08):
        x = lowpass(self.rng.standard_normal(self.n), 3500)
        drops = (self.rng.random(self.n) > 0.9993) * self.rng.standard_normal(self.n) * 6
        self.add(highpass(x + lowpass(drops, 4000), 300), gain, -0.2)
        self.add(highpass(lowpass(self.rng.standard_normal(self.n), 3200), 300), gain, 0.2)

    def static(self, gain=0.035):
        crack = (self.rng.random(self.n) > 0.9996) * self.rng.standard_normal(self.n) * 8
        hiss = highpass(self.rng.standard_normal(self.n), 4000) * (0.3 + 0.7 * (np.sin(2 * np.pi * self.t / 7.3) > 0.6))
        self.add(crack + hiss * 0.4, gain, 0.4)

    def clicks(self, gain=0.12):
        n = int(0.03 * SR)
        snd = highpass(self.rng.standard_normal(n), 2500) * env(n, 0.0005, 0.015)
        times = [tt for j, tt in enumerate(self.steps(4)) if j % 3 == 0 or j % 7 == 0]
        self.hit(snd, times, gain, -0.4)

    def riser(self, gain=0.12):
        sig = np.zeros(self.n)
        span = 4 * self.beat * 2
        for start in np.arange(span * 2, DUR, span * 3):
            n = int(span * SR)
            x = np.arange(n) / SR
            f = 200 * 2 ** (x / span * 3)
            seg = (np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.4 + self.rng.standard_normal(n) * 0.2) * (x / span) ** 2
            i = int(start * SR)
            k = min(n, self.n - i)
            sig[i:i + k] += lowpass(seg, 4000)[:k]
        self.add(sig, gain)

    def siren(self, gain=0.05):
        f = 620 + 180 * np.sin(2 * np.pi * self.t / 2.4)
        self.add(lowpass(np.sin(2 * np.pi * np.cumsum(f) / SR), 1500) * (np.sin(2 * np.pi * self.t / 16) > 0.2), gain, 0.5)

    def brass(self, gain=0.10):
        sig = np.zeros(self.n)
        for tt in np.arange(0, DUR, self.chord_len):
            m = scale_note(self.root + 12, self.chord_at(tt), self.r["minor"])
            n = int(self.chord_len * 0.8 * SR)
            x = np.arange(n) / SR
            seg = (saw(freq(m), x) + saw(freq(m + 7) * 1.002, x)) * env(n, 0.6, self.chord_len, 0.0, 2)
            i = int(tt * SR)
            k = min(n, self.n - i)
            sig[i:i + k] += seg[:k]
        self.add(lowpass(sig, 700), gain)

    def warm_lead(self, gain=0.10):
        melody = [4, 2, 0, 2, 4, 4, 5, 4]
        sig = np.zeros(self.n)
        for j, tt in enumerate(np.arange(self.chord_len / 2, DUR, self.beat * 2)):
            m = scale_note(self.root + 48, self.chord_at(tt) + melody[j % 8], self.r["minor"])
            n = int(self.beat * 1.9 * SR)
            x = np.arange(n) / SR
            vib = 1 + 0.004 * np.sin(2 * np.pi * 5 * x)
            seg = saw(freq(m) * vib, x) * env(n, 0.08, 1.2, 0.3, 2)
            i = int(tt * SR)
            k = min(n, self.n - i)
            sig[i:i + k] += seg[:k]
        self.add(lowpass(sig, 1800), gain, 0.15)

    def crowd(self, gain=0.04):
        x = lowpass(self.rng.standard_normal(self.n), 900) * (0.6 + 0.4 * np.sin(2 * np.pi * self.t / 5.1))
        self.add(highpass(x, 150), gain, -0.3)

    def tick(self, gain=0.12):
        n = int(0.02 * SR)
        snd = np.sin(2 * np.pi * 3200 * np.arange(n) / SR) * env(n, 0.0005, 0.01)
        self.hit(snd, self.steps(4), gain, 0.3)

    def glitch(self, gain=0.10):
        for tt in np.arange(4 * self.beat * 4 - self.beat, DUR, 4 * self.beat * 4):
            a, b = int(tt * SR), int((tt + self.beat) * SR)
            if b >= self.n:
                continue
            seg = (self.L[a:a + int(SR * 0.06)] + self.R[a:a + int(SR * 0.06)]) / 2
            rep = np.tile(seg, int((b - a) / max(1, len(seg))) + 1)[:b - a]
            self.add(np.pad(rep, (a, self.n - b)), gain * 4, 0)

    def keys(self, gain=0.14):
        sig = np.zeros(self.n)
        pat = [0, 4, 7, 9, 7, 4]
        for j, tt in enumerate(self.steps(1)):
            m = scale_note(self.root + 36, self.chord_at(tt) + pat[j % 6], self.r["minor"])
            n = int(2.5 * SR)
            x = np.arange(n) / SR
            seg = (np.sin(2 * np.pi * freq(m) * x) + 0.25 * np.sin(4 * np.pi * freq(m) * x)) * env(n, 0.003, 1.6, 0.0, 3)
            i = int(tt * SR)
            k = min(n, self.n - i)
            sig[i:i + k] += seg[:k]
        self.add(sig, gain, -0.1)

    def hum(self, gain=0.05):
        self.add(lowpass(saw(50, self.t) * 0.5 + np.sin(2 * np.pi * 100 * self.t), 300) * np.linspace(1, 0.2, self.n), gain)

    # ---------- build ----------
    def build(self):
        ly = self.r["layers"].split()
        if "pad" in ly: self.pad()
        if "soft_pad" in ly: self.pad(0.28, 1100, soft=True)
        if "pump_pad" in ly: self.pad(0.24, pump=True)
        if "sub" in ly: self.sub()
        if "pulse" in ly: self.sub(0.35, pulse=True)
        if "sub_sparse" in ly: self.sub(0.45, sparse=True)
        if "dist_bass" in ly: self.dist_bass()
        if "octave_bass" in ly: self.dist_bass(0.28, octave=True)
        if "kick" in ly: self.kick()
        if "kick_sparse" in ly: self.kick(0.6, every=2)
        if "kick_slow" in ly: self.kick(0.6, every=2)
        if "heart" in ly: self.heart()
        if "snare" in ly: self.snare()
        if "hats" in ly: self.hats()
        if "arp" in ly: self.arp()
        if "glass_arp" in ly: self.arp(0.10, glass=True)
        if "rain" in ly: self.rain()
        if "static" in ly: self.static()
        if "clicks" in ly: self.clicks()
        if "riser" in ly: self.riser()
        if "siren" in ly: self.siren()
        if "brass" in ly: self.brass()
        if "warm_lead" in ly: self.warm_lead()
        if "crowd" in ly: self.crowd()
        if "tick" in ly: self.tick()
        if "keys" in ly: self.keys()
        if "hum" in ly: self.hum()
        if "glitch" in ly: self.glitch()
        L, R = reverb(self.L, mix=0.3, seed=2), reverb(self.R, mix=0.3, seed=3)
        st = np.stack([L, R], 1)
        st = np.tanh(st / (np.max(np.abs(st)) + 1e-9) * 1.4)          # gentle glue
        st *= 0.89 / (np.max(np.abs(st)) + 1e-9)                       # -1 dBFS peak
        return st


def path(part):
    return os.path.join(OUT, "part%02d.mp3" % part)


def make(part, force=False):
    """-> path of assets/bgm_cyber/partNN.mp3 (built if missing). Raises on failure."""
    p = path(part)
    if os.path.exists(p) and os.path.getsize(p) > 20000 and not force:
        return p
    r = RECIPES.get(part) or RECIPES[1 + (part - 1) % len(RECIPES)]
    audio = Track(r, seed=1000 + part).build()
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(tempfile.gettempdir(), "bgm_part%02d.wav" % part)
    with wave.open(tmp, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((audio * 32767).astype("<i2").tobytes())
    try:
        import video_clipper
        ff = video_clipper.ffmpeg()
    except Exception:
        ff = "ffmpeg"
    res = subprocess.run([ff, "-y", "-v", "error", "-i", tmp, "-c:a", "libmp3lame", "-b:a", "192k",
                          "-metadata", "title=Cyber Chronos part %02d" % part,
                          "-metadata", "comment=Generated locally by Jarvis bgm_forge (original, royalty-free)", p],
                         capture_output=True, text=True, timeout=300)
    os.remove(tmp)
    if res.returncode or not os.path.exists(p):
        raise RuntimeError("ffmpeg mp3 failed: %s" % res.stderr[-200:])
    return p


def ensure(part):
    """Called before a series part renders: make sure its track exists. Never raises (returns '' on failure)."""
    try:
        return make(part)
    except Exception as e:
        print("bgm_forge part %s failed: %s" % (part, e), flush=True)
        return ""


if __name__ == "__main__":
    a = sys.argv[1:]
    force = "--force" in a
    a = [x for x in a if x != "--force"]
    if a[:1] == ["list"]:
        for k in sorted(RECIPES):
            print("part%02d" % k, RECIPES[k]["bpm"], RECIPES[k]["key"], RECIPES[k]["layers"], "OK" if os.path.exists(path(k)) else "-")
    elif a[:1] == ["all"]:
        for k in sorted(RECIPES):
            print(make(k, force), flush=True)
    elif a and a[0].isdigit():
        print(make(int(a[0]), force))
    else:
        print(__doc__)

"""Pure-Python audio tools on 16-bit mono samples (no numpy, APK friendly)."""
import math, wave
from array import array

def clip(v):
    return 32767 if v > 32767 else -32768 if v < -32768 else int(v)

def read_wav(path):
    with wave.open(path, "rb") as w:
        rate, ch = w.getframerate(), w.getnchannels()
        if w.getsampwidth() != 2:
            raise ValueError("Voice engine did not return 16-bit audio")
        data = array("h", w.readframes(w.getnframes()))
    return (data[::ch] if ch > 1 else data), rate

def write_wav(path, data, rate):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())

def silence(rate, ms):
    return array("h", bytes(2 * int(rate * ms / 1000)))

def trim_quiet(data, limit=250):
    a, b = 0, len(data)
    while a < b and abs(data[a]) < limit:
        a += 1
    while b > a and abs(data[b - 1]) < limit:
        b -= 1
    return data[max(0, a - 200):b + 200]

def resample(data, factor):
    """factor > 1 raises pitch and shortens."""
    if abs(factor - 1) < 0.01 or len(data) < 2:
        return data
    out, last = array("h"), len(data) - 1
    for i in range(int(last / factor)):
        p = i * factor
        j = int(p)
        out.append(int(data[j] + (data[j + 1] - data[j]) * (p - j)))
    return out

def effects(data, rate, bass=0, clarity=0, echo=0, volume=100, fade=0):
    """bass/clarity in dB, echo/volume in %, fade in ms."""
    bg = 10 ** (bass / 20) - 1
    cg = 10 ** (clarity / 20) - 1
    kl = 1 - math.exp(-2 * math.pi * 200 / rate)
    kh = 1 - math.exp(-2 * math.pi * 3000 / rate)
    low = mid = 0.0
    out = array("d")
    for x in data:
        low += kl * (x - low)
        mid += kh * (x - mid)
        out.append((x + bg * low + cg * (x - mid)) * volume / 100)
    if echo:
        d = int(rate * 0.09)
        out.extend([0.0] * (d * 3))
        for i in range(d, len(out)):
            out[i] += out[i - d] * echo / 200
    n = min(int(rate * fade / 1000), len(out) // 2)
    for i in range(n):
        out[i] *= i / n
        out[-1 - i] *= i / n
    peak = max(map(abs, out), default=0)
    g = min(1.0, 32000 / peak) if peak else 1.0
    return array("h", [clip(v * g) for v in out])

"""Hazır müzik kütüphanesi.

Altlıklar internetten indirilmez: ilk kullanımda kodla (numpy ile) üretilir ve önbelleğe yazılır.
Hepsi döngüye uygun (sonu başına bağlanır), telif sorunu yoktur. Videodan kısaysa render sırasında döngüye girer.
"""
import math
import wave
from pathlib import Path

import numpy as np

from .config import CACHE, DATA

SR = 44100
SURUM = 2                                   # sentez değişirse önbelleği tazelemek için artır
DIR = CACHE / "muzik" / f"v{SURUM}"
PREFIX = "kutuphane:"


def mf(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _fft_filter(x, lo=0.0, hi=None, soft=1.0):
    """Hızlı bant süzgeci (yumuşak kenarlı)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if lo:
        g *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** (4 * soft))
    if hi:
        g *= 1 / (1 + (f / hi) ** (4 * soft))
    return np.fft.irfft(X * g, len(x))


# ------------------------------------------------------------------ çalgılar (mono diziler döndürür)
def _t(d):
    return np.arange(max(1, int(SR * d))) / SR


def kick(f0=150, f1=48, dec=0.28, click=0.3):
    t = _t(dec * 4)
    f = f1 + (f0 - f1) * np.exp(-t * 32)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / dec)
    n = min(len(t), 300)
    x[:n] += click * np.random.default_rng(1).uniform(-1, 1, n) * np.exp(-np.arange(n) / 40)
    return np.tanh(1.6 * x)


def k808(m, dur):
    t = _t(dur + 0.08)
    f = mf(m) * (1 + 1.2 * np.exp(-t * 45))
    x = np.sin(2 * np.pi * np.cumsum(f) / SR)
    env = np.exp(-t / max(0.25, dur * 0.9)) * np.clip((dur + 0.08 - t) / 0.08, 0, 1)
    return np.tanh(2.2 * x) * env


def snare(tone=190, dec=0.13, seed=2):
    t = _t(0.35)
    n = np.random.default_rng(seed).uniform(-1, 1, len(t))
    n = _fft_filter(n, 1200, 9000) * np.exp(-t / dec)
    return 0.45 * np.sin(2 * np.pi * tone * t) * np.exp(-t / 0.05) + 1.4 * n


def clap(seed=3):
    t = _t(0.4)
    n = _fft_filter(np.random.default_rng(seed).uniform(-1, 1, len(t)), 800, 3500)
    env = np.zeros_like(t)
    for o in (0.0, 0.011, 0.022):
        env += (t >= o) * np.exp(-np.maximum(0, t - o) / 0.009)
    env += (t >= 0.03) * np.exp(-np.maximum(0, t - 0.03) / 0.11)
    return 1.6 * n * env


def hat(open_=False, seed=4):
    t = _t(0.5 if open_ else 0.12)
    n = _fft_filter(np.random.default_rng(seed).uniform(-1, 1, len(t)), 7000, None)
    return 1.2 * n * np.exp(-t / (0.2 if open_ else 0.03))


def shaker(seed=5):
    t = _t(0.12)
    n = _fft_filter(np.random.default_rng(seed).uniform(-1, 1, len(t)), 4000, 11000)
    return n * np.clip(t / 0.012, 0, 1) * np.exp(-t / 0.035)


def tom(f, dec=0.45, seed=6):
    t = _t(dec * 3)
    fr = f * (1 + 0.6 * np.exp(-t * 18))
    x = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t / dec)
    n = _fft_filter(np.random.default_rng(seed).uniform(-1, 1, len(t)), 100, 2500) * np.exp(-t / 0.08)
    return np.tanh(1.5 * x + 0.5 * n)


def tick():
    t = _t(0.03)
    return np.sin(2 * np.pi * 3200 * t) * np.exp(-t / 0.004)


def additive(freq, dur, amps, decay=1.0, power=0.8, attack=0.004, release=0.12, detune=0.0, ratios=None):
    """Harmoniklerden çalgı: her harmonik kendi hızında söner (piyano, pluck, zil...)."""
    t = _t(dur + release)
    out = np.zeros_like(t)
    for k, a in enumerate(amps, 1):
        r = ratios[k - 1] if ratios else k
        if freq * r > 15000 or a == 0:
            continue
        dk = decay * (r ** power)
        ph = (k * 1.7) % (2 * np.pi)
        out += a * np.sin(2 * np.pi * freq * r * t + ph) * np.exp(-t * dk)
        if detune:
            out += a * 0.6 * np.sin(2 * np.pi * freq * r * (1 + detune) * t) * np.exp(-t * dk)
    env = np.clip(t / attack, 0, 1) * np.clip((dur + release - t) / release, 0, 1)
    return out * env


def piano(m, dur, vel=1.0):
    return vel * 0.5 * additive(mf(m), dur, [1, 0.55, 0.3, 0.22, 0.1, 0.07, 0.04, 0.03], decay=1.4, power=0.75,
                                attack=0.003, release=0.25, detune=0.0012)


def rhodes(m, dur, vel=1.0):
    t = _t(dur + 0.3)
    x = additive(mf(m), dur, [1, 0.12, 0.28, 0.05, 0.06], decay=0.9, power=0.9, attack=0.004, release=0.3,
                 detune=0.002)
    x[:len(t)] *= 1 + 0.18 * np.sin(2 * np.pi * 4.5 * t[:len(x)])
    return vel * 0.45 * x


def pluck(m, dur, vel=1.0, bright=12):
    return vel * 0.42 * additive(mf(m), dur, [1 / k for k in range(1, bright + 1)], decay=3.2, power=1.0,
                                 attack=0.002, release=0.06)


def bell(m, dur, vel=1.0):
    return vel * 0.3 * additive(mf(m), dur, [1, 0.5, 0.35, 0.2], decay=1.8, power=0.6, attack=0.002, release=0.3,
                                ratios=[1, 2.76, 5.4, 8.93])


def saw(m, dur, nh=10, attack=0.3, release=0.6, vel=1.0, detune=0.004):
    """Yavaş açılan, ayrık detune'lu testere dalgası pad / yaylılar."""
    t = _t(dur + release)
    f = mf(m)
    out = np.zeros_like(t)
    for d in (-detune, 0.0, detune):
        for k in range(1, nh + 1):
            if f * k > 14000:
                break
            out += (1 / k) * np.sin(2 * np.pi * f * (1 + d) * k * t + k * (1 + d * 900))
    env = np.clip(t / attack, 0, 1) * np.clip((dur + release - t) / release, 0, 1)
    return vel * 0.16 * out * env


def brass(m, dur, vel=1.0):
    t = _t(dur + 0.15)
    f = mf(m)
    out = np.zeros_like(t)
    for k in range(1, 12):
        if f * k > 12000:
            break
        rise = np.clip(t / (0.02 + 0.012 * k), 0, 1)
        fall = 0.45 + 0.55 * np.exp(-t * (1.5 + 0.6 * k))
        out += (1 / k ** 0.9) * np.sin(2 * np.pi * f * k * t) * rise * fall
    env = np.clip((dur + 0.15 - t) / 0.15, 0, 1)
    return vel * 0.2 * np.tanh(1.3 * out) * env


def bass(m, dur, vel=1.0, bright=0.3):
    t = _t(dur + 0.05)
    f = mf(m)
    x = np.sin(2 * np.pi * f * t) + bright * np.sin(4 * np.pi * f * t) * np.exp(-t * 6)
    env = np.clip(t / 0.006, 0, 1) * np.clip((dur + 0.05 - t) / 0.05, 0, 1)
    return vel * 0.55 * np.tanh(1.4 * x) * env


def whistle(m, dur, vel=1.0):
    t = _t(dur + 0.08)
    f = mf(m) * (1 + 0.006 * np.sin(2 * np.pi * 5.5 * t) * np.clip(t / 0.25, 0, 1))
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.08 * np.sin(4 * np.pi * np.cumsum(f) / SR)
    env = np.clip(t / 0.03, 0, 1) * np.clip((dur + 0.08 - t) / 0.08, 0, 1)
    return vel * 0.28 * x * env


def swell(d, seed=9):
    """Ters zil / yükselen gürültü (bölüm geçişi)."""
    t = _t(d)
    n = _fft_filter(np.random.default_rng(seed).uniform(-1, 1, len(t)), 3000, 14000)
    return 0.5 * n * (t / d) ** 2.5


# ------------------------------------------------------------------ parça yazıcı
class Parca:
    def __init__(self, bpm, bars, seed=1):
        self.bpm, self.bars = bpm, bars
        self.sb = 60.0 / bpm                         # vuruş süresi
        self.n = int(round(SR * self.sb * 4 * bars))
        self.L = np.zeros(self.n + SR * 5)
        self.R = np.zeros(self.n + SR * 5)
        self.rng = np.random.default_rng(seed)

    def add(self, x, beat, gain=1.0, pan=0.0):
        i = int(round(beat * self.sb * SR))
        if i >= self.n or i < 0:
            return
        x = x[: len(self.L) - i]
        a = (pan + 1) * math.pi / 4
        self.L[i:i + len(x)] += x * gain * math.cos(a) * 1.414
        self.R[i:i + len(x)] += x * gain * math.sin(a) * 1.414

    def chord(self, fn, notes, beat, dur, gain=1.0, strum=0.0, spread=0.5, **kw):
        for j, m in enumerate(notes):
            pan = (j / max(1, len(notes) - 1) - 0.5) * spread
            self.add(fn(m, dur, **kw), beat + j * strum / self.sb, gain / len(notes) ** 0.5, pan)

    def bitir(self, hi=None, drive=1.3):
        tail = len(self.L) - self.n
        for ch in (self.L, self.R):
            ch[:tail] += ch[self.n:]                  # döngü: kuyruk başa sarılır
        x = np.stack([self.L[:self.n], self.R[:self.n]])
        for k in range(2):
            x[k] = _fft_filter(x[k], 32, hi)
        x = np.tanh(drive * x / (np.max(np.abs(x)) + 1e-9)) / math.tanh(drive)
        rms = math.sqrt(float(np.mean(x ** 2))) + 1e-9
        x = np.tanh(1.2 * x * (0.16 / rms)) / math.tanh(1.2)       # parçalar arasında benzer ses yüksekliği
        return 0.92 * x / max(1.0, float(np.max(np.abs(x))))


def _swing(b, amt=0.16):
    """8'lik ara vuruşları geciktirir."""
    frac = b % 1
    return b + amt if abs(frac - 0.5) < 1e-6 else b


# ------------------------------------------------------------------ stiller
def _trap():
    p = Parca(140, 16, 11)
    prog = [(36, [60, 63, 67]), (32, [56, 60, 63]), (29, [53, 56, 60]), (31, [55, 59, 62])]   # Cm Ab Fm G
    K, S, H, HO = kick(130, 45, 0.25), clap(), hat(), hat(True)
    kicks = [[0, 1.75, 2.5], [0, 0.75, 2.5, 3.25], [0, 1.75, 2.5], [0, 0.75, 1.5, 3.5]]
    mel = [0, 2, 1, 2, 0, 2, 1, 3]
    for bar in range(16):
        b0 = bar * 4
        root, ch = prog[(bar // 2) % 4]
        ks = kicks[bar % 4]
        for j, k in enumerate(ks):
            p.add(K, b0 + k, 0.9)
            nxt = ks[j + 1] if j + 1 < len(ks) else 4
            p.add(k808(root, (nxt - k) * p.sb * 0.95), b0 + k, 0.75)
        p.add(S, b0 + 2, 0.75)
        if bar % 4 == 3:
            p.add(S, b0 + 3.75, 0.35)
        for s in range(8):
            p.add(H, b0 + s * 0.5, 0.32 if s % 2 else 0.4, 0.25)
        if bar % 2:
            for r in range(6):
                p.add(H, b0 + 3 + r / 6, 0.22 + 0.03 * r, 0.25)
        if bar >= 4:
            p.chord(saw, ch, b0, 4 * p.sb, 0.22, nh=6, attack=0.8, release=0.8)
        if bar >= 8:
            for s in range(8):
                m = ch[mel[s] % 3] + (12 if mel[s] == 3 else 0) + 12
                p.add(bell(m, 0.4), b0 + s * 0.5, 0.42, 0.2 * (-1) ** s)
            p.add(HO, b0 + 1.5, 0.2, -0.3)
    p.add(swell(4 * p.sb * 0.9), 7 * 4 + 0.4, 0.5)
    return p.bitir()


def _lofi():
    p = Parca(80, 16, 22)
    prog = [[50, 53, 57, 60, 64], [55, 59, 62, 65], [52, 55, 59, 60], [57, 60, 64, 67]]   # Dm9 G7 Cmaj7 Am7
    roots = [38, 43, 36, 45]
    K, S, H = kick(110, 50, 0.2, 0.1), snare(170, 0.09), hat()
    scale = [62, 64, 65, 67, 69, 72, 74]
    for bar in range(16):
        b0 = bar * 4
        ch, rt = prog[bar % 4], roots[bar % 4]
        p.chord(rhodes, ch, b0, 2.6 * p.sb, 0.55, strum=0.018)
        p.chord(rhodes, ch[1:], b0 + _swing(2.5), 1.2 * p.sb, 0.3, strum=0.012)
        p.add(bass(rt, 1.4 * p.sb, bright=0.1), b0, 0.6)
        p.add(bass(rt, 0.9 * p.sb, bright=0.1), b0 + _swing(2.5), 0.5)
        for k in (0, _swing(1.5) + (0.0 if bar % 2 else 0.5), 2.0 if bar % 2 else 2.75):
            p.add(K, b0 + k, 0.75)
        p.add(S, b0 + 1, 0.55)
        p.add(S, b0 + 3, 0.55)
        for s in range(8):
            p.add(H, b0 + _swing(s * 0.5), (0.22 if s % 2 else 0.3) * (0.8 + 0.4 * p.rng.random()), 0.3)
        if bar >= 8:
            for s in range(0, 8):
                if p.rng.random() < 0.45:
                    m = scale[int(p.rng.integers(0, len(scale)))] + 12
                    p.add(pluck(m, 0.5, bright=6), b0 + _swing(s * 0.5), 0.3, -0.2)
    # plak cızırtısı + hışırtı
    n = p.n
    cr = np.zeros(n)
    idx = p.rng.integers(0, n, n // 1800)
    cr[idx] = p.rng.uniform(-1, 1, len(idx))
    cr = _fft_filter(cr, 1000, 6000) * 3 + 0.012 * _fft_filter(p.rng.uniform(-1, 1, n), 200, 4000)
    p.L[:n] += cr * 0.5
    p.R[:n] += np.roll(cr, 77) * 0.5
    return p.bitir(hi=5200, drive=1.1)


def _epik():
    p = Parca(92, 16, 33)
    prog = [[50, 57, 62, 65], [46, 53, 58, 62], [41, 48, 57, 60], [48, 55, 60, 64]]   # Dm Bb F C
    roots = [26, 22, 29, 24]
    T1, T2, S = tom(70, 0.5), tom(110, 0.35), snare(220, 0.1)
    for bar in range(16):
        b0 = bar * 4
        ch, rt = prog[bar % 4], roots[bar % 4]
        p.chord(saw, ch, b0, 4 * p.sb, 0.5, nh=14, attack=0.5, release=0.9, spread=0.9)
        p.chord(saw, [m + 12 for m in ch[1:]], b0, 4 * p.sb, 0.25 if bar >= 8 else 0.12, nh=9, attack=0.7)
        for s in range(8):
            p.add(bass(rt + 12, 0.38 * p.sb, bright=0.5), b0 + s * 0.5, 0.42 if s % 2 else 0.55)
        for k in (0, 1.5, 2):
            p.add(T1, b0 + k, 0.95)
        p.add(T2, b0 + 3, 0.7, 0.3)
        p.add(T2, b0 + 3.5, 0.6, -0.3)
        if bar >= 8:
            p.chord(brass, ch, b0, 0.9 * p.sb, 0.75)
            p.chord(brass, ch, b0 + 2.5, 0.6 * p.sb, 0.55)
            p.add(S, b0 + 1, 0.45)
            p.add(S, b0 + 3, 0.45)
        if bar % 4 == 3:
            for r in range(8):
                p.add(S, b0 + 2 + r * 0.25, 0.15 + 0.05 * r)
    p.add(swell(4 * p.sb), 7 * 4, 0.8)
    p.add(swell(4 * p.sb, 10), 15 * 4, 0.6)
    return p.bitir(drive=1.4)


def _gerilim():
    p = Parca(100, 16, 44)
    B, TK = kick(90, 35, 0.8, 0.05), tick()
    acc = [1, 0, 0, 1, 0, 0, 1, 0, 1, 0, 0, 1, 0, 0, 1, 0]
    notes = [50, 50, 51, 50]
    for bar in range(16):
        b0 = bar * 4
        if bar % 4 == 0:
            p.chord(saw, [26, 33], b0, 16 * p.sb, 0.55, nh=8, attack=1.5, release=1.5)
            p.add(B, b0, 0.95)
            p.add(swell(1.2, 12 + bar), b0 - 1.2 / p.sb if bar else 0, 0.35)
        m = notes[bar % 4]
        for s in range(16):
            p.add(pluck(m, 0.12, bright=8), b0 + s * 0.25, 0.45 if acc[s] else 0.2, 0.3 * (-1) ** s)
        for s in range(4):
            p.add(TK, b0 + s, 0.4, 0.5)
            p.add(TK, b0 + s + 0.5, 0.18, -0.5)
        if bar >= 8:
            p.chord(saw, [74, 75], b0, 4 * p.sb, 0.12, nh=4, attack=1.0)
            p.add(B, b0 + 0, 0.55)
            p.add(B, b0 + 0.35, 0.4)
            p.add(B, b0 + 2, 0.55)
            p.add(B, b0 + 2.35, 0.4)
    return p.bitir(drive=1.2)


def _eglenceli():
    p = Parca(118, 16, 55)
    prog = [[60, 64, 67, 72], [55, 59, 62, 67], [57, 60, 64, 69], [53, 57, 60, 65]]   # C G Am F
    roots = [36, 43, 45, 41]
    K, C, SH = kick(140, 55, 0.18), clap(), shaker()
    motif = [[72, 74, 76, None, 79, None, 76, 74], [74, None, 71, 74, 79, None, None, None],
             [76, 74, 72, None, 76, 72, 69, None], [72, None, 69, 72, 77, 76, 74, None]]
    for bar in range(16):
        b0 = bar * 4
        ch, rt = prog[bar % 4], roots[bar % 4]
        for k in (0.5, 1.5, 2.5, 3.0, 3.5):
            p.chord(pluck, ch, b0 + k, 0.35 * p.sb, 0.55, strum=0.012, bright=10)
        for k, d, o in ((0, 0.45, 0), (1.5, 0.4, 0), (2, 0.45, 7), (3, 0.4, 12)):
            p.add(bass(rt + o, d * p.sb), b0 + k, 0.6)
        p.add(K, b0, 0.8)
        p.add(K, b0 + 2, 0.8)
        p.add(C, b0 + 1, 0.55)
        p.add(C, b0 + 3, 0.55)
        for s in range(16):
            p.add(SH, b0 + s * 0.25, 0.35 if s % 2 == 0 else 0.2, 0.4)
        if bar >= 8:
            for s, m in enumerate(motif[bar % 4]):
                if m:
                    p.add(whistle(m, 0.42 * p.sb), b0 + s * 0.5, 0.5, -0.15)
    return p.bitir(drive=1.2)


def _house():
    p = Parca(124, 16, 66)
    prog = [[57, 60, 64, 67], [50, 53, 57, 60], [55, 59, 62, 65], [52, 55, 60, 64]]   # Am7 Dm7 G7 C/E
    roots = [33, 38, 43, 40]
    K, C, H, HO = kick(140, 50, 0.22), clap(), hat(), hat(True)
    for bar in range(16):
        b0 = bar * 4
        ch, rt = prog[bar % 4], roots[bar % 4]
        for s in range(4):
            p.add(K, b0 + s, 0.9)
            p.add(HO, b0 + s + 0.5, 0.3, 0.2)
            p.add(bass(rt + (12 if s == 3 else 0), 0.4 * p.sb, bright=0.6), b0 + s + 0.5, 0.6)
        p.add(C, b0 + 1, 0.55)
        p.add(C, b0 + 3, 0.55)
        for s in range(16):
            p.add(H, b0 + s * 0.25, 0.12, -0.3)
        for k in (0.5, 1.25, 2.0, 2.75, 3.5) if bar >= 4 else (0.5, 2.0):
            p.chord(piano, ch, b0 + k, 0.3 * p.sb, 0.55)
        if bar >= 8:
            p.chord(saw, ch, b0, 4 * p.sb, 0.22, nh=10, attack=0.4)
    p.add(swell(2 * p.sb * 1.8), 7 * 4 + 2, 0.5)
    return p.bitir(drive=1.3)


def _duygusal():
    p = Parca(72, 16, 77)
    prog = [(41, [53, 57, 60]), (36, [48, 52, 55]), (38, [50, 53, 57]), (34, [46, 50, 53])]   # F C Dm Bb
    K, SH = kick(100, 50, 0.3, 0.05), shaker()
    arp = [0, 1, 2, 3, 2, 1, 2, 3]
    mel = [[77, None, 76, 72], [76, None, 74, 72], [74, 72, 69, None], [70, 72, 74, None]]
    for bar in range(16):
        b0 = bar * 4
        rt, ch = prog[bar % 4]
        notes = [ch[0], ch[1], ch[2], ch[0] + 12]
        p.add(piano(rt, 3.8 * p.sb, 0.9), b0, 0.6, -0.2)
        p.add(piano(rt + 12, 3.8 * p.sb, 0.6), b0, 0.35, -0.2)
        for s, a in enumerate(arp):
            p.add(piano(notes[a] + 12, 1.2 * p.sb, 0.55 + 0.1 * (s == 0)), b0 + s * 0.5, 0.45, 0.25)
        if bar >= 4:
            p.chord(saw, [m + 12 for m in ch], b0, 4 * p.sb, 0.16, nh=6, attack=0.9, release=1.2)
        if bar >= 8:
            p.add(K, b0, 0.5)
            p.add(K, b0 + 2.5, 0.35)
            for s in range(8):
                p.add(SH, b0 + s * 0.5 + 0.5, 0.18, 0.3)
            for s, m in enumerate(mel[bar % 4]):
                if m:
                    p.add(piano(m + 12, 0.9 * p.sb, 0.8), b0 + s, 0.4, 0.05)
    return p.bitir(drive=1.05)


KUTUPHANE = {
    "trap": ("Trap beat", "Sert, modern (140 BPM)", _trap),
    "lofi": ("Lo-fi", "Sakin, sıcak, vlog (80 BPM)", _lofi),
    "epik": ("Epik", "Sinematik, güçlü (92 BPM)", _epik),
    "gerilim": ("Gerilim", "Gizem, merak, korku (100 BPM)", _gerilim),
    "eglenceli": ("Eğlenceli", "Neşeli, vlog, komik (118 BPM)", _eglenceli),
    "house": ("House", "Dans, enerjik (124 BPM)", _house),
    "duygusal": ("Duygusal", "Piyano, hüzünlü (72 BPM)", _duygusal),
}
ESANLAM = {"trap": ("trap", "rap", "hiphop", "hip hop", "sert"), "lofi": ("lofi", "lo-fi", "lo fi", "sakin", "chill", "rahat"),
           "epik": ("epik", "epic", "sinematik", "film muzigi", "guclu"), "gerilim": ("gerilim", "korku", "gizem", "gerginlik", "suspense"),
           "eglenceli": ("eglenceli", "nese", "komik", "mutlu", "vlog muzigi"), "house": ("house", "dans", "edm", "parti", "enerjik"),
           "duygusal": ("duygusal", "huzunlu", "piyano", "romantik", "duygu")}


def _write(path, x):
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(x.T, -1, 1) * 32767).astype("<i2")
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    tmp.replace(path)


def path(key):
    """Kütüphane parçasının dosyası (yoksa üretir)."""
    if key not in KUTUPHANE:
        raise KeyError(key)
    p = DIR / f"{key}.wav"
    if not p.exists():
        _write(p, KUTUPHANE[key][2]())
    return p


def resolve(dosya):
    """muzik.dosya değerini gerçek dosya yoluna çevirir (yoksa None)."""
    if not dosya:
        return None
    if dosya.startswith(PREFIX):
        try:
            return path(dosya[len(PREFIX):])
        except (KeyError, OSError):
            return None
    p = Path(dosya)
    p = p if p.is_absolute() else DATA / p
    return p if p.exists() else None


def name(dosya):
    if dosya.startswith(PREFIX) and dosya[len(PREFIX):] in KUTUPHANE:
        return "🎼 " + KUTUPHANE[dosya[len(PREFIX):]][0]
    return Path(dosya).name


def catalog():
    return [{"anahtar": PREFIX + k, "ad": v[0], "aciklama": v[1]} for k, v in KUTUPHANE.items()]


def find(t):
    """Normalleştirilmiş metinde geçen kütüphane stili."""
    for k, words in ESANLAM.items():
        if any(w in t for w in words):
            return k
    return None

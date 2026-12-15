"""Ses efekti kütüphanesi.

Efektler internetten indirilmez: ilk kullanımda kodla (numpy ile sentezlenerek) üretilir ve önbelleğe yazılır.
Böylece lisans derdi yoktur ve uygulama boyutu büyümez. Kullanıcı kendi efektlerini de
"5_Ses_Efektleri" klasörüne koyabilir.
"""
import math
import wave
from pathlib import Path

import numpy as np

from .config import CACHE, FOLDERS, DATA

SR = 44100
SURUM = 1                                   # sentez değişirse önbelleği tazelemek için artır
DIR = CACHE / "sesefekt" / f"v{SURUM}"
_rng = np.random.default_rng(7)


# ------------------------------------------------------------------ yardımcılar
def _t(d):
    return np.arange(int(SR * d)) / SR


def _noise(d, seed=None):
    r = np.random.default_rng(seed) if seed is not None else _rng
    return r.uniform(-1, 1, int(SR * d))


def _sweep(f, t):
    """Zamanla değişen frekans dizisinden faz biriktirerek sinüs."""
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def _biquad_bp(x, fc, q=1.0, block=64):
    """Merkez frekansı zamanla değişebilen band geçiren süzgeç (fc dizi ya da sayı)."""
    fc = np.broadcast_to(np.asarray(fc, float), x.shape)
    y = np.zeros_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for s in range(0, len(x), block):
        f = min(max(float(fc[s]), 20.0), SR * 0.45)
        w = 2 * math.pi * f / SR
        al = math.sin(w) / (2 * q)
        a0 = 1 + al
        b0, b2 = al / a0, -al / a0
        a1, a2 = -2 * math.cos(w) / a0, (1 - al) / a0
        for i in range(s, min(s + block, len(x))):
            xi = x[i]
            yi = b0 * xi + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1, y2, y1 = x1, xi, y1, yi
            y[i] = yi
    return y


def _lowpass(x, fc):
    """Tek kutuplu alçak geçiren."""
    a = math.exp(-2 * math.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc = (1 - a) * v + a * acc
        y[i] = acc
    return y


def _fft_band(x, lo, hi):
    """Sabit bant süzgeci (hızlı)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, len(x))


def _env(n, a=0.005, d=0.2, shape=1.0):
    """Hızlı yükselen, üstel sönen zarf."""
    t = np.arange(n) / SR
    att = np.clip(t / max(a, 1e-4), 0, 1)
    return att * np.exp(-np.maximum(0, t - a) / max(d, 1e-4)) ** shape


def _bump(n, peak=0.5, width=1.0):
    """0'dan yükselip peak oranında tepe yapıp sönen yumuşak zarf."""
    x = np.linspace(0, 1, n)
    up = np.clip(x / peak, 0, 1)
    down = np.clip((1 - x) / (1 - peak), 0, 1)
    return (np.minimum(up, down) ** (1.6 / width))


def _place(dst, src, at):
    i = int(at * SR)
    j = min(len(dst), i + len(src))
    if j > i:
        dst[i:j] += src[: j - i]


def _tone(freqs, d, decay, amps=None):
    t = _t(d)
    amps = amps or [1.0] * len(freqs)
    s = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t / (decay / (1 + k * 0.6)))
            for k, (f, a) in enumerate(zip(freqs, amps)))
    return s * np.clip(t / 0.003, 0, 1)


# ------------------------------------------------------------------ efektler (mono ya da (n,2) stereo)
def whoosh(d=0.9, lo=300, hi=2600, seed=1):
    n = int(SR * d)
    x = _noise(d, seed)
    env = _bump(n, 0.58)
    fc = lo + (hi - lo) * env
    y = _biquad_bp(x, fc, q=1.4) * env * 3.2
    pan = np.linspace(-0.8, 0.8, n)
    return np.stack([y * np.sqrt((1 - pan) / 2), y * np.sqrt((1 + pan) / 2)], 1)


def swoosh():
    return whoosh(0.42, 900, 5200, seed=2)


def riser(d=2.2):
    t = _t(d)
    n = len(t)
    env = (t / d) ** 2.2
    noise = _biquad_bp(_noise(d, 3), 200 + 6000 * (t / d) ** 2, q=2.0) * 2.5
    tone = _sweep(220 * 2 ** (2.5 * t / d), t) * 0.35 + _sweep(330 * 2 ** (2.5 * t / d), t) * 0.2
    y = (noise + tone) * env
    y[-int(SR * 0.01):] *= np.linspace(1, 0, int(SR * 0.01))
    return y[:n]


def downer(d=1.3):
    t = _t(d)
    f = 900 * (80 / 900) ** (t / d)
    y = _sweep(f, t) * 0.7 + _lowpass(_noise(d, 4), 1800) * 0.6
    return y * _env(len(t), 0.01, 0.55)


def pop():
    d = 0.14
    t = _t(d)
    f = 280 + 900 * np.exp(-t / 0.012)
    y = _sweep(f, t) * _env(len(t), 0.001, 0.035)
    return y + _fft_band(_noise(d, 5), 2000, 8000) * _env(len(t), 0.0005, 0.004) * 0.6


def tik():
    d = 0.05
    t = _t(d)
    return (_fft_band(_noise(d, 6), 1500, 9000) * _env(len(t), 0.0003, 0.004) +
            np.sin(2 * np.pi * 2300 * t) * _env(len(t), 0.0005, 0.008) * 0.5)


def ding():
    return _tone([1320, 1320 * 2.76, 1320 * 5.4], 1.6, 0.55, [1, 0.45, 0.2])


def zil():
    return _tone([880, 880 * 2.0, 880 * 2.76, 880 * 4.07, 880 * 5.4], 2.6, 1.1, [1, 0.5, 0.6, 0.3, 0.2])


def boom(d=1.7):
    t = _t(d)
    f = 35 + 45 * np.exp(-t / 0.18)
    body = _sweep(f, t) * _env(len(t), 0.004, 0.6)
    hit = _lowpass(_noise(d, 8), 600) * _env(len(t), 0.001, 0.08) * 3
    return np.tanh((body + hit) * 1.8)


def vurus(d=0.9):
    t = _t(d)
    kick = _sweep(45 + 90 * np.exp(-t / 0.04), t) * _env(len(t), 0.001, 0.25)
    crack = _fft_band(_noise(d, 9), 800, 7000) * _env(len(t), 0.0005, 0.05) * 0.9
    tail = _fft_band(_noise(d, 10), 200, 3000) * _env(len(t), 0.01, 0.35) * 0.15
    return np.tanh((kick + crack + tail) * 1.5)


def kalp():
    d = 1.1
    y = np.zeros(int(SR * d))
    for at, g in ((0.0, 1.0), (0.28, 0.7)):
        tt = _t(0.25)
        th = _sweep(48 + 40 * np.exp(-tt / 0.03), tt) * _env(len(tt), 0.004, 0.07) * g
        _place(y, th, at)
    return np.tanh(y * 2)


def boing():
    d = 0.9
    t = _t(d)
    f = 260 + 140 * t / d + 120 * np.sin(2 * np.pi * 11 * t) * np.exp(-t / 0.3)
    return _sweep(f, t) * _env(len(t), 0.003, 0.35)


def yanlis():
    d = 0.75
    y = np.zeros(int(SR * d))
    for at in (0.0, 0.33):
        tt = _t(0.3)
        sq = np.sign(np.sin(2 * np.pi * 150 * tt)) * 0.4 + np.sign(np.sin(2 * np.pi * 156 * tt)) * 0.4
        _place(y, _lowpass(sq, 2500) * np.clip((0.3 - tt) / 0.02, 0, 1), at)
    return y


def dogru():
    d = 0.8
    y = np.zeros(int(SR * d))
    for k, f in enumerate((1047, 1319, 1568, 2093)):
        _place(y, _tone([f, f * 2], 0.5, 0.18, [1, 0.25]) * 0.6, k * 0.07)
    return y


def coin():
    d = 0.55
    y = np.zeros(int(SR * d))
    t1 = _t(0.08)
    _place(y, np.sign(np.sin(2 * np.pi * 988 * t1)) * 0.35, 0)
    t2 = _t(0.47)
    _place(y, np.sign(np.sin(2 * np.pi * 1319 * t2)) * 0.35 * np.exp(-t2 / 0.15), 0.08)
    return _lowpass(y, 6000)


def lazer():
    d = 0.45
    t = _t(d)
    f = 2200 * (180 / 2200) ** (t / d)
    s = _sweep(f, t)
    return (np.sign(s) * 0.3 + s * 0.5) * _env(len(t), 0.002, 0.2)


def bloop():
    d = 0.28
    t = _t(d)
    f = 300 + 1100 * (t / d) ** 0.6
    return _sweep(f, t) * _env(len(t), 0.002, 0.07)


def kamera():
    d = 0.4
    y = np.zeros(int(SR * d))
    for at, g in ((0.0, 1.0), (0.11, 0.75)):
        b = _fft_band(_noise(0.06, int(at * 100) + 11), 2500, 9000) * _env(int(SR * 0.06), 0.0004, 0.008) * g
        _place(y, b, at)
        _place(y, _tone([1800], 0.05, 0.01) * 0.3 * g, at)
    return y


def daktilo():
    d = 1.4
    y = np.zeros(int(SR * d))
    r = np.random.default_rng(12)
    at = 0.0
    while at < d - 0.1:
        b = _fft_band(_noise(0.04, int(at * 1000)), 1200, 7000) * _env(int(SR * 0.04), 0.0003, 0.006)
        _place(y, b * r.uniform(0.6, 1.0), at)
        _place(y, _tone([r.uniform(180, 260)], 0.04, 0.012) * 0.4, at)
        at += r.uniform(0.08, 0.17)
    return y


def bip(d=3.0):
    t = _t(d)
    return np.sin(2 * np.pi * 1000 * t) * 0.55 * np.clip(t / 0.004, 0, 1)


def glitch():
    d = 0.7
    y = np.zeros(int(SR * d))
    r = np.random.default_rng(14)
    at = 0.0
    while at < d:
        L = r.uniform(0.02, 0.07)
        tt = _t(L)
        kind = r.integers(3)
        if kind == 0:
            s = np.sign(np.sin(2 * np.pi * r.uniform(80, 1500) * tt))
        elif kind == 1:
            s = _noise(L, int(at * 1000))
        else:
            s = np.round(np.sin(2 * np.pi * r.uniform(200, 900) * tt) * 3) / 3
        _place(y, s * r.uniform(0.2, 0.6), at)
        at += L + (r.uniform(0, 0.03) if r.random() < 0.3 else 0)
    return y


def alkis():
    d = 2.8
    y = np.zeros(int(SR * d))
    r = np.random.default_rng(15)
    env_total = _bump(len(y), 0.25, 0.7)
    for _ in range(260):
        at = r.uniform(0, d - 0.03)
        c = _fft_band(_noise(0.02, int(at * 10000)), 900, r.uniform(2500, 5000)) * _env(int(SR * 0.02), 0.0005, 0.004)
        _place(y, c * r.uniform(0.3, 1.0), at)
    return y * env_total


def cizik():
    d = 0.65
    t = _t(d)
    motion = np.sin(2 * np.pi * 3.2 * t) * np.exp(-t / 0.6)
    fc = 700 + 1800 * np.abs(motion)
    y = _biquad_bp(_noise(d, 16), fc, q=3.0) * 3
    saw = ((t * (180 + 300 * motion)) % 1 - 0.5) * 0.25
    return (y + saw) * _env(len(t), 0.004, 0.3)


def bildirim():
    d = 0.7
    y = np.zeros(int(SR * d))
    _place(y, _tone([1568, 3136], 0.4, 0.14, [1, 0.2]) * 0.7, 0)
    _place(y, _tone([2093, 4186], 0.5, 0.18, [1, 0.2]) * 0.7, 0.12)
    return y


def davul():
    d = 0.6
    y = np.zeros(int(SR * d))
    t = _t(0.3)
    _place(y, _sweep(50 + 110 * np.exp(-t / 0.03), t) * _env(len(t), 0.001, 0.12), 0)
    sn = _fft_band(_noise(0.25, 17), 900, 8000) * _env(int(SR * 0.25), 0.001, 0.06) * 0.7
    _place(y, sn + _tone([190], 0.25, 0.05) * 0.4, 0.3)
    return np.tanh(y * 1.4)


# ------------------------------------------------------------------ 3.6 ek efektler
def sihir(d=1.6):
    """Parıltı / büyü: rastgele yüksek çanlar + yumuşak hava."""
    n = int(d * SR)
    y = np.zeros(n)
    rng = np.random.default_rng(31)
    for i in range(22):
        at = (i / 22) ** 1.3 * d * 0.75
        f = 1800 + rng.uniform(0, 2600) + i * 60
        _place(y, 0.22 * _tone([f, f * 2.01], 0.5, 0.12), at)
    air = _fft_band(_noise(d, 32), 4000, 12000) * _bump(n, 0.35, 0.8) * 0.12
    return y + air


def braam(d=2.6):
    """Sinema 'BRAAM': kalın detune bas + pirinç."""
    t = _t(d)
    x = np.zeros_like(t)
    for f in (55, 55.6, 82.4, 110, 110.8, 164.8):
        for k in range(1, 14):
            x += np.sin(2 * np.pi * f * k * t + k) / k * (0.85 ** k)
    env = np.clip(t / 0.04, 0, 1) * np.exp(-t / 1.2)
    return np.tanh(1.8 * x * env) * 0.9


def kapi():
    """Kapı çalma: üç tok vuruş."""
    y = np.zeros(int(0.9 * SR))
    for i, at in enumerate((0.0, 0.22, 0.44)):
        t = _t(0.16)
        hit = (np.sin(2 * np.pi * 180 * t) * 0.8 + _fft_band(_noise(0.16, 40 + i), 200, 1800) * 0.6) * np.exp(-t / 0.035)
        _place(y, hit, at)
    return y


def zafer():
    """Zafer / tebrik fanfarı: yükselen arpej + akor."""
    notes = [523.3, 659.3, 784.0]
    y = np.zeros(int(1.6 * SR))
    for i, f in enumerate(notes):
        _place(y, 0.35 * _tone([f, f * 2, f * 3], 0.25, 0.15, [1, 0.4, 0.2]), i * 0.11)
    for f in notes + [1046.5]:
        _place(y, 0.28 * _tone([f, f * 2, f * 3], 1.2, 0.6, [1, 0.5, 0.25]), 0.36)
    return y


def kus():
    """Kuş cıvıltısı."""
    y = np.zeros(int(1.2 * SR))
    rng = np.random.default_rng(41)
    for i in range(5):
        d = rng.uniform(0.06, 0.12)
        t = _t(d)
        f = 3200 + 1400 * np.sin(np.pi * t / d) + rng.uniform(-300, 300)
        _place(y, 0.5 * _sweep(f, t) * np.sin(np.pi * t / d) ** 2, 0.05 + i * 0.17 + rng.uniform(0, 0.05))
    return y


def saat():
    """Saat tıkırtısı (tik-tak, 2 saniye)."""
    y = np.zeros(int(2.0 * SR))
    for i in range(4):
        t = _t(0.03)
        f = 3500 if i % 2 == 0 else 2600
        _place(y, _fft_band(_noise(0.03, 50 + i), f - 800, f + 1500) * np.exp(-t / 0.006), i * 0.5)
    return y


def ates(d=3.0):
    """Ateş çıtırtısı."""
    t = _t(d)
    y = _lowpass(_noise(d, 60), 600) * 0.35 * (0.7 + 0.3 * np.sin(2 * np.pi * 0.6 * t))
    rng = np.random.default_rng(61)
    for _ in range(int(d * 14)):
        dd = rng.uniform(0.005, 0.02)
        c = _fft_band(_noise(dd, int(rng.integers(1e6))), 1500, 9000) * np.exp(-_t(dd) / (dd / 4))
        _place(y, c * rng.uniform(0.3, 1.0), rng.uniform(0, d - 0.03))
    return y * np.clip(t / 0.3, 0, 1) * np.clip((d - t) / 0.4, 0, 1)


def yagmur(d=4.0):
    """Yağmur ambiyansı."""
    t = _t(d)
    y = _fft_band(_noise(d, 70), 400, 7000) * 0.35
    rng = np.random.default_rng(71)
    for _ in range(int(d * 40)):
        _place(y, 0.25 * _fft_band(_noise(0.012, int(rng.integers(1e6))), 2000, 8000) * np.exp(-_t(0.012) / 0.003),
               rng.uniform(0, d - 0.02))
    return y * np.clip(t / 0.5, 0, 1) * np.clip((d - t) / 0.5, 0, 1)


def telefon():
    """Telefon zili (iki çalış)."""
    y = np.zeros(int(2.4 * SR))
    for at in (0.0, 1.2):
        t = _t(0.8)
        ring = (np.sin(2 * np.pi * 1000 * t) + np.sin(2 * np.pi * 1250 * t)) * (np.sin(2 * np.pi * 20 * t) > 0)
        _place(y, 0.4 * ring * np.clip(t / 0.01, 0, 1) * np.clip((0.8 - t) / 0.02, 0, 1), at)
    return y


def robot():
    """Robot / bilgisayar bip-bop."""
    y = np.zeros(int(1.0 * SR))
    for i, f in enumerate((880, 660, 1320, 990, 1760, 740)):
        t = _t(0.1)
        sq = np.sign(np.sin(2 * np.pi * f * t))
        _place(y, 0.3 * _lowpass(sq, 5000) * np.clip((0.1 - t) / 0.01, 0, 1), i * 0.14)
    return y


def sus():
    """'Şşşt' sesi."""
    d = 1.1
    return _fft_band(_noise(d, 80), 2500, 9000) * _bump(int(d * SR), 0.3, 1.0) * 0.8


def tokat():
    """Tokat / şaplak."""
    t = _t(0.25)
    crack = _fft_band(_noise(0.25, 90), 800, 9000) * np.exp(-t / 0.018)
    body = np.sin(2 * np.pi * 140 * t) * np.exp(-t / 0.04) * 0.5
    return np.tanh(2.0 * (crack + body))


def cam():
    """Cam kırılması."""
    d = 1.4
    y = _fft_band(_noise(d, 100), 2500, 12000) * _env(int(d * SR), 0.002, 0.08) * 0.9
    rng = np.random.default_rng(101)
    for _ in range(30):
        f = rng.uniform(2500, 7000)
        _place(y, 0.12 * _tone([f, f * 1.7], 0.4, rng.uniform(0.05, 0.2)), rng.uniform(0.02, 0.9))
    return y


def dramatik():
    """'Dun dun duuun' dramatik vurgu."""
    y = np.zeros(int(2.8 * SR))

    def hit(f, d):
        t = _t(d)
        x = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 9)) + 0.5 * np.sin(2 * np.pi * f / 2 * t)
        return np.tanh(1.5 * x) * np.clip(t / 0.01, 0, 1) * np.exp(-t / (d * 0.5))
    _place(y, 0.6 * hit(146.8, 0.35), 0.0)
    _place(y, 0.6 * hit(155.6, 0.35), 0.42)
    _place(y, 0.7 * hit(130.8, 2.0), 0.84)
    return y


def seviye():
    """Seviye atlama / level up."""
    y = np.zeros(int(0.9 * SR))
    for i, f in enumerate((523.3, 659.3, 784.0, 1046.5, 1318.5)):
        t = _t(0.12)
        sq = _lowpass(np.sign(np.sin(2 * np.pi * f * t)), 6000)
        _place(y, 0.3 * sq * np.exp(-t / 0.08), i * 0.08)
    _place(y, 0.25 * _tone([2093, 2637], 0.5, 0.2), 0.42)
    return y


def nefes():
    """Şaşırma nefesi / 'hıh!'."""
    d = 0.5
    return _fft_band(_noise(d, 110), 600, 4500) * _bump(int(d * SR), 0.25, 0.7) * 0.7


def kalabalik(d=3.0):
    """Kalabalık 'vaay' / tezahürat."""
    rng = np.random.default_rng(120)
    t = _t(d)
    y = np.zeros_like(t)
    for _ in range(18):
        f0 = rng.uniform(140, 320)
        f = f0 * (1 + 0.25 * np.sin(np.pi * t / d)) * (1 + 0.01 * np.sin(2 * np.pi * rng.uniform(4, 7) * t))
        ph = 2 * np.pi * np.cumsum(f) / SR
        y += sum(np.sin(k * ph) / k for k in range(1, 6)) * rng.uniform(0.3, 1.0)
    y = _lowpass(y, 2500) / 18 + _fft_band(_noise(d, 121), 300, 3000) * 0.1
    return y * _bump(len(t), 0.45, 1.0)


# anahtar: (görünen ad, kategori, üretici, açıklama)
# ------------------------------------------------------------------ 3.6.8: yeni efektler
def _stereo(y, width=0.3, delay_ms=9):
    d = int(SR * delay_ms / 1000)
    r = np.concatenate([np.zeros(d), y[:-d]]) if d else y
    return np.stack([y * (1 - width / 2) + r * width / 2, r * (1 - width / 2) + y * width / 2], 1)


def bass_drop(d=2.4):
    """Yukarıdan düşen ağır 808 bas (drop)."""
    t = _t(d)
    f = 30 + 170 * np.exp(-t * 2.2)
    y = np.tanh(2.4 * _sweep(f, t)) * np.exp(-t / 1.2)
    n = int(SR * 0.3)
    y[:n] += _lowpass(_noise(0.3, 41), 400)[:n] * 0.6 * np.exp(-t[:n] / 0.05)
    return y


def sub_drop(d=1.8):
    t = _t(d)
    f = 120 * (28 / 120) ** (t / d)
    return np.tanh(1.6 * _sweep(f, t)) * _env(len(t), 0.005, 0.9)


def impact(d=2.8):
    """Sinematik darbe: bas + metal tını + kuyruk."""
    t = _t(d)
    low = np.tanh(2 * _sweep(40 + 90 * np.exp(-t * 9), t)) * np.exp(-t / 0.9)
    metal = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t / dd) for f, a, dd in
                ((173, 0.35, 0.8), (311, 0.25, 0.6), (467, 0.2, 0.5), (1210, 0.1, 0.3)))
    crack = _fft_band(_noise(d, 42), 800, 9000) * np.exp(-t / 0.05) * 0.9
    tail = _fft_band(_noise(d, 43), 100, 3000) * np.exp(-t / 1.1) * 0.15
    return _stereo(low + metal * 0.6 + crack + tail, 0.5, 13)


def hit_tail():
    """Kısa sinematik vuruş + yankı (bölüm başı)."""
    y = impact(1.6)
    out = np.zeros((int(SR * 3.0), 2))
    for k, g in enumerate((1.0, 0.45, 0.22, 0.1)):
        _place(out[:, 0], y[:, 0] * g, k * 0.32)
        _place(out[:, 1], y[:, 1] * g, k * 0.32 + 0.016)
    return out


def ters_zil(d=2.0):
    """Ters çevrilmiş zil (reverse cymbal) — geçiş öncesi emme sesi."""
    t = _t(d)
    n = _fft_band(_noise(d, 44), 2500, 15000) * np.exp(-t / 0.7)
    return _stereo(n[::-1] * 1.2, 0.6, 11)


def whoosh_bas():
    return whoosh(1.1, 90, 900, seed=45)


def whoosh_ince():
    return whoosh(0.6, 2000, 9000, seed=46)


def gecis_vuruslu():
    """Whoosh + sonunda darbe (transition hit)."""
    w = whoosh(0.7, 400, 4000, seed=47)
    out = np.zeros((int(SR * 1.6), 2))
    out[:len(w)] += w
    h = impact(0.9)
    out[int(SR * 0.62):int(SR * 0.62) + len(h)] += h[: len(out) - int(SR * 0.62)] * 0.8
    return out


def riser_uzun():
    return riser(4.0)


def riser_synth(d=3.0):
    """Yükselen synth tonu + gürültü (EDM riser)."""
    t = _t(d)
    f = 110 * 2 ** (3.0 * (t / d) ** 1.5)
    tone = sum(np.sin(2 * np.pi * np.cumsum(f * k) / SR) / k for k in (1, 2, 3, 5))
    wob = 1 + 0.3 * np.sin(2 * np.pi * (4 + 12 * t / d) * t)
    noise = _fft_band(_noise(d, 48), 3000, 14000) * (t / d) ** 2
    y = (tone * 0.35 * wob + noise * 0.8) * (t / d) ** 1.5
    return _stereo(y, 0.4, 7)


def glitch_kisa():
    y = glitch()
    return y[: int(len(y) * 0.45)] if len(y) > 10 else y


def glitch_dijital(d=0.9):
    t = _t(d)
    r = np.random.default_rng(49)
    y = np.zeros_like(t)
    i = 0
    while i < len(t):
        n = int(r.integers(int(SR * 0.012), int(SR * 0.07)))
        f = float(r.choice([180, 440, 880, 1760, 3520]))
        seg = np.sign(np.sin(2 * np.pi * f * t[:n])) * (0.6 if r.random() < 0.7 else 0)
        y[i:i + n] = seg[: len(y) - i]
        i += n
    y = np.round(y * 4) / 4
    return y * 0.7


def balon_pop():
    t = _t(0.12)
    y = _sweep(900 * np.exp(-t * 30) + 250, t) * np.exp(-t / 0.025)
    return y + _fft_band(_noise(0.12, 50), 1500, 8000) * np.exp(-t / 0.008) * 0.6


def klik():
    """Fare tıklaması."""
    t = _t(0.05)
    y = np.sin(2 * np.pi * 4200 * t) * np.exp(-t / 0.0025) + _fft_band(_noise(0.05, 51), 2000, 12000) * np.exp(-t / 0.003) * 0.5
    out = np.zeros(int(SR * 0.12))
    _place(out, y, 0)
    _place(out, y * 0.6, 0.065)
    return out


def kamera_seri():
    k = kamera()
    k = k if k.ndim == 1 else k.mean(1)
    out = np.zeros(int(SR * 1.2))
    for j in range(5):
        _place(out, k * (1 - 0.08 * j), j * 0.18)
    return out


def zap():
    t = _t(0.35)
    f = 2400 * np.exp(-t * 14) + 120
    return np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * np.exp(-t / 0.12) * 0.5


def blip():
    t = _t(0.16)
    y = np.sin(2 * np.pi * 1320 * t) * (t < 0.07) + np.sin(2 * np.pi * 1980 * t) * (t >= 0.07)
    return y * _env(len(t), 0.002, 0.08) * 0.8


def guc_yukari():
    t = _t(0.8)
    f = 220 * 2 ** (2.6 * t / 0.8)
    y = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.35 + np.sin(2 * np.pi * np.cumsum(f * 2) / SR) * 0.3
    return y * np.clip((0.8 - t) / 0.08, 0, 1)


def guc_asagi():
    return guc_yukari()[::-1].copy()


def synth_stab():
    t = _t(0.5)
    y = sum(np.sin(2 * np.pi * f * t + k) for k, f in enumerate((261.6, 311.1, 392.0, 523.3)))
    y = np.tanh(1.5 * y) * _env(len(t), 0.003, 0.18)
    return _stereo(y * 0.6, 0.5, 15)


def veri():
    """Bilgisayar veri sesi (bip dizisi)."""
    r = np.random.default_rng(52)
    out = np.zeros(int(SR * 1.2))
    for j in range(14):
        f = float(r.choice([880, 1175, 1568, 2093, 2637]))
        _place(out, np.sin(2 * np.pi * f * _t(0.045)) * _env(int(SR * 0.045), 0.001, 0.03) * 0.6, j * 0.08)
    return out


def ruzgar(d=5.0):
    t = _t(d)
    n = _noise(d, 53)
    fc = 500 + 350 * np.sin(2 * np.pi * 0.23 * t) + 200 * np.sin(2 * np.pi * 0.57 * t)
    y = _biquad_bp(n, fc, q=0.9) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.31 * t)) * 1.8
    return _stereo(y, 0.7, 23)


def sehir(d=6.0):
    t = _t(d)
    rumble = _fft_band(_noise(d, 54), 40, 400) * 0.8
    hiss = _fft_band(_noise(d, 55), 800, 4000) * 0.12
    y = rumble + hiss
    for at, f in ((1.2, 420), (3.9, 380)):                   # uzak korna
        k = _t(0.5)
        _place(y, (np.sign(np.sin(2 * np.pi * f * k)) * 0.08 + np.sin(2 * np.pi * f * 1.26 * k) * 0.08) * _bump(len(k), 0.2), at)
    return _stereo(y, 0.8, 19)


def orman(d=6.0):
    y = _fft_band(_noise(d, 56), 300, 2500) * 0.12
    b = kus()
    b = b if b.ndim == 1 else b.mean(1)
    for at in (0.4, 2.1, 3.3, 4.8):
        _place(y, b * 0.6, at)
    return _stereo(y, 0.8, 21)


def dalga(d=7.0):
    t = _t(d)
    n = _fft_band(_noise(d, 57), 150, 6000)
    env = 0.25 + 0.75 * (0.5 - 0.5 * np.cos(2 * np.pi * t / 3.5)) ** 2
    return _stereo(n * env, 0.9, 27)


def ugultu(d=6.0):
    """Oda tonu / ofis uğultusu."""
    t = _t(d)
    y = 0.15 * np.sin(2 * np.pi * 60 * t) + 0.08 * np.sin(2 * np.pi * 120 * t) + _fft_band(_noise(d, 58), 100, 1200) * 0.3
    return y


def gerilim_drone(d=5.0):
    t = _t(d)
    y = sum(np.sin(2 * np.pi * f * t + 0.3 * np.sin(2 * np.pi * 0.2 * k * t)) * a
            for k, (f, a) in enumerate(((55, 0.6), (58.3, 0.4), (110, 0.25), (164.8, 0.12))))
    y *= np.clip(t / 1.2, 0, 1) * np.clip((d - t) / 0.8, 0, 1)
    return _stereo(np.tanh(1.3 * y), 0.6, 17)


def gong():
    t = _t(4.0)
    y = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t / dd) for f, a, dd in
            ((110, 0.6, 2.4), (171, 0.4, 2.0), (262, 0.3, 1.6), (397, 0.25, 1.2), (583, 0.15, 0.8)))
    return _stereo(y * np.clip(t / 0.01, 0, 1), 0.5, 11)


def sok():
    """Ani gerilim vuruşu (jump scare / shock)."""
    t = _t(1.4)
    y = np.tanh(3 * _sweep(60 + 40 * np.exp(-t * 5), t)) * np.exp(-t / 0.5)
    y += _fft_band(_noise(1.4, 59), 300, 7000) * np.exp(-t / 0.2) * 0.8
    y += np.sin(2 * np.pi * 1480 * t) * np.exp(-t / 0.4) * 0.15
    return y


EFEKTLER = {
    "whoosh": ("Whoosh", "Geçiş", whoosh, "rüzgar gibi geçiş sesi"),
    "swoosh": ("Swoosh (hızlı)", "Geçiş", swoosh, "kısa, keskin geçiş"),
    "riser": ("Yükselen gerilim", "Geçiş", riser, "doruk öncesi yükselen ses"),
    "downer": ("Düşen ses", "Geçiş", downer, "aşağı inen ton"),
    "glitch": ("Glitch", "Geçiş", glitch, "dijital bozulma"),
    "cizik": ("Plak cızırtısı", "Komik", cizik, "plak durdurma / scratch"),
    "pop": ("Pop", "Vurgu", pop, "yazı ya da nesne belirince"),
    "tik": ("Tık", "Vurgu", tik, "kısa tıklama"),
    "ding": ("Ding", "Vurgu", ding, "parlak çan sesi"),
    "zil": ("Zil", "Vurgu", zil, "uzun çan"),
    "bildirim": ("Bildirim", "Vurgu", bildirim, "telefon bildirimi"),
    "boom": ("Boom (bas)", "Darbe", boom, "derin bas patlaması"),
    "vurus": ("Darbe", "Darbe", vurus, "sinematik vuruş"),
    "davul": ("Davul", "Darbe", davul, "kick + trampet"),
    "kalp": ("Kalp atışı", "Darbe", kalp, "gerilim anları için"),
    "boing": ("Boing", "Komik", boing, "zıplama"),
    "yanlis": ("Yanlış (buzzer)", "Komik", yanlis, "hata / yanlış cevap"),
    "dogru": ("Doğru", "Komik", dogru, "başarı melodisi"),
    "coin": ("Jeton", "Komik", coin, "oyun jeton sesi"),
    "lazer": ("Lazer", "Komik", lazer, "bilim kurgu lazeri"),
    "bloop": ("Damla", "Komik", bloop, "su damlası / blup"),
    "alkis": ("Alkış", "Diğer", alkis, "kalabalık alkışı"),
    "kamera": ("Kamera deklanşörü", "Diğer", kamera, "fotoğraf çekme"),
    "daktilo": ("Daktilo", "Diğer", daktilo, "yazı yazılırken"),
    "bip": ("Sansür bip", "Diğer", bip, "küfür / gizli kelime"),
    "sihir": ("Sihir / parıltı", "Vurgu", sihir, "büyü, parıltı, yıldız"),
    "braam": ("Sinema braam", "Darbe", braam, "fragman, epik vuruş"),
    "dramatik": ("Dramatik dun-dun", "Vurgu", dramatik, "şok, gerilim anı"),
    "zafer": ("Zafer fanfarı", "Vurgu", zafer, "kazandın, tebrikler"),
    "seviye": ("Seviye atlama", "Komik", seviye, "level up, oyun"),
    "robot": ("Robot bip-bop", "Komik", robot, "bilgisayar, robot"),
    "tokat": ("Tokat", "Komik", tokat, "şaplak, vurma"),
    "nefes": ("Şaşırma nefesi", "Komik", nefes, "hıh!, şok"),
    "sus": ("Şşşt", "Komik", sus, "sus işareti"),
    "kalabalik": ("Kalabalık tezahürat", "Diğer", kalabalik, "vaay, seyirci"),
    "kapi": ("Kapı çalma", "Diğer", kapi, "tık tık tık"),
    "telefon": ("Telefon zili", "Diğer", telefon, "arama geliyor"),
    "saat": ("Saat tik-tak", "Diğer", saat, "zaman, bekleme"),
    "cam": ("Cam kırılması", "Darbe", cam, "kırılma, şangır"),
    "kus": ("Kuş cıvıltısı", "Ortam", kus, "sabah, doğa"),
    "ates": ("Ateş çıtırtısı", "Ortam", ates, "kamp ateşi, şömine"),
    "yagmur": ("Yağmur", "Ortam", yagmur, "yağmur ambiyansı"),
    "bass_drop": ("Bass drop", "Sinematik", bass_drop, "düşen ağır bas (drop anı)"),
    "sub_drop": ("Sub drop", "Sinematik", sub_drop, "derin, inen alt bas"),
    "impact": ("Sinematik impact", "Sinematik", impact, "film vuruşu + metal tını"),
    "hit_tail": ("Vuruş + yankı", "Sinematik", hit_tail, "bölüm başı, yankılı darbe"),
    "gong": ("Gong", "Sinematik", gong, "büyük açılış"),
    "gerilim_drone": ("Gerilim drone", "Sinematik", gerilim_drone, "uğuldayan gerilim altlığı"),
    "sok": ("Şok vuruşu", "Sinematik", sok, "ani korku / şok anı"),
    "ters_zil": ("Ters zil (reverse)", "Geçiş", ters_zil, "geçişten önce emme sesi"),
    "whoosh_bas": ("Kalın whoosh", "Geçiş", whoosh_bas, "ağır, yavaş geçiş"),
    "whoosh_ince": ("İnce whoosh", "Geçiş", whoosh_ince, "hafif, hızlı geçiş"),
    "gecis_vuruslu": ("Geçiş + vuruş", "Geçiş", gecis_vuruslu, "whoosh sonunda darbe"),
    "riser_uzun": ("Uzun riser", "Geçiş", riser_uzun, "4 sn yükselen gerilim"),
    "riser_synth": ("Synth riser", "Geçiş", riser_synth, "EDM tarzı yükselen ton"),
    "glitch_kisa": ("Kısa glitch", "Geçiş", glitch_kisa, "çok kısa dijital bozulma"),
    "glitch_dijital": ("Dijital glitch", "Elektronik", glitch_dijital, "8-bit bozulma, hata"),
    "balon_pop": ("Balon pop", "Vurgu", balon_pop, "yuvarlak, yumuşak pop"),
    "klik": ("Fare tıklaması", "Vurgu", klik, "tık-tık, ekran kaydı"),
    "kamera_seri": ("Seri deklanşör", "Diğer", kamera_seri, "ard arda fotoğraf"),
    "zap": ("Zap", "Elektronik", zap, "elektrik, ışın"),
    "blip": ("Blip", "Elektronik", blip, "arayüz / menü sesi"),
    "guc_yukari": ("Güç yükselişi", "Elektronik", guc_yukari, "power up"),
    "guc_asagi": ("Güç düşüşü", "Elektronik", guc_asagi, "power down"),
    "synth_stab": ("Synth vuruşu", "Elektronik", synth_stab, "akor vuruşu, vurgu"),
    "veri": ("Veri sesi", "Elektronik", veri, "bilgisayar, hacker, veri akışı"),
    "ruzgar": ("Rüzgar", "Ortam", ruzgar, "esinti, açık hava"),
    "sehir": ("Şehir", "Ortam", sehir, "trafik, uzak korna"),
    "orman": ("Orman", "Ortam", orman, "doğa, kuşlar"),
    "dalga": ("Deniz dalgası", "Ortam", dalga, "sahil, dalga"),
    "ugultu": ("Oda uğultusu", "Ortam", ugultu, "ofis, oda tonu"),
}
# Türkçe komutlarda geçen kelimeler -> efekt
ESANLAM = {
    "whoosh": ("whoosh", "vuuu", "vuu", "ruzgar efekti", "gecis sesi", "gecis efekti sesi", "vuş", "vus sesi"),
    "swoosh": ("swoosh", "swoş", "hizli gecis sesi"),
    "riser": ("riser", "yukselen", "gerilim sesi", "gerilim efekti"),
    "downer": ("dusen ses", "downer", "inen ses"),
    "glitch": ("glitch sesi", "bozulma sesi", "glitch ses"),
    "cizik": ("cizirti", "scratch", "plak", "cizik"),
    "pop": ("pop", "pat sesi", "balon"),
    "tik": ("tik", "klik", "tiklama"),
    "ding": ("ding",),
    "zil": ("zil", "can sesi", "çan"),
    "bildirim": ("bildirim", "mesaj sesi", "notification"),
    "boom": ("boom", "bum", "patlama", "bas sesi"),
    "bass_drop": ("bass drop", "bas drop", "drop sesi", "bassdrop"),
    "sub_drop": ("sub drop", "subdrop"),
    "impact": ("sinematik impact", "cinematic impact", "sinematik vurus", "film vurusu"),
    "hit_tail": ("yankili vurus", "hit tail"),
    "gong": ("gong",),
    "gerilim_drone": ("drone", "gerilim altligi"),
    "sok": ("sok vurusu", "jump scare", "korku sesi"),
    "ters_zil": ("ters zil", "reverse cymbal", "reverse", "emme sesi"),
    "whoosh_bas": ("kalin whoosh",), "whoosh_ince": ("ince whoosh",),
    "gecis_vuruslu": ("transition", "gecis vurusu", "transition hit"),
    "riser_uzun": ("uzun riser",), "riser_synth": ("synth riser", "edm riser"),
    "glitch_kisa": ("kisa glitch",), "glitch_dijital": ("dijital glitch", "8 bit glitch"),
    "balon_pop": ("balon pop",), "klik": ("fare tiklamasi", "mouse click", "click sesi", "klik sesi"),
    "kamera_seri": ("seri deklansor", "seri cekim sesi"),
    "zap": ("zap", "elektrik sesi"), "blip": ("blip", "menu sesi"),
    "guc_yukari": ("power up", "guc yukselisi"), "guc_asagi": ("power down", "guc dususu"),
    "synth_stab": ("synth stab", "synth vurusu"), "veri": ("veri sesi", "hacker sesi", "data sesi"),
    "ruzgar": ("ruzgar sesi",), "sehir": ("sehir sesi", "trafik sesi"), "orman": ("orman sesi", "doga sesi"),
    "dalga": ("dalga sesi", "deniz sesi"), "ugultu": ("ugultu", "oda tonu"),
    "vurus": ("darbe", "vurus", "impact", "carpma"),
    "davul": ("davul", "trampet", "drum"),
    "kalp": ("kalp", "kalp atisi"),
    "boing": ("boing", "ziplama", "yay sesi"),
    "yanlis": ("yanlis", "buzzer", "hata sesi", "dit"),
    "dogru": ("dogru sesi", "basari", "dogru cevap", "tebrik"),
    "coin": ("coin", "jeton", "para sesi", "altin sesi"),
    "lazer": ("lazer", "laser", "piu"),
    "bloop": ("damla", "bloop", "blup", "su sesi"),
    "alkis": ("alkis", "alkislar", "applause"),
    "kamera": ("kamera", "deklansor", "fotograf sesi", "cek sesi", "shutter"),
    "daktilo": ("daktilo", "klavye sesi", "yazi sesi"),
    "bip": ("bip", "sansur", "beep", "dut"),
    "sihir": ("sihir", "buyu", "parilti", "pirilti", "magic", "sparkle", "yildiz sesi"),
    "braam": ("braam", "fragman sesi", "trailer", "inception", "sinema sesi", "epik vurus"),
    "dramatik": ("dramatik", "dun dun", "sok sesi", "gerilim sesi", "drama"),
    "zafer": ("zafer", "fanfar", "tebrik", "kazanma sesi", "basari sesi"),
    "seviye": ("seviye", "level up", "levelup", "oyun sesi"),
    "robot": ("robot", "bilgisayar sesi", "bip bop"),
    "tokat": ("tokat", "saplak", "slap"),
    "nefes": ("nefes", "sasirma", "hih", "gasp"),
    "sus": ("sus", "sst", "ssst", "sss"),
    "kalabalik": ("kalabalik", "tezahurat", "seyirci", "vaay", "wow sesi"),
    "kapi": ("kapi", "kapi calma", "knock"),
    "telefon": ("telefon", "telefon zili", "arama sesi", "ring"),
    "saat": ("saat", "tik tak", "tiktak", "zaman sesi"),
    "cam": ("cam", "cam kirilmasi", "kirilma", "sangir"),
    "kus": ("kus", "cicvilti", "civilti", "kus sesi"),
    "ates": ("ates", "citirti", "somine", "kamp atesi"),
    "yagmur": ("yagmur", "rain"),
}
SFX_DIR_KEY = "sfx"


def _write_wav(path, y):
    y = np.asarray(y, np.float64)
    if y.ndim == 1:
        y = np.stack([y, y], 1)
    peak = float(np.abs(y).max()) or 1.0
    y = y / peak * 0.89
    fade = min(len(y), int(SR * 0.004))
    y[-fade:] *= np.linspace(1, 0, fade)[:, None]
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    tmp.replace(path)


def builtin_path(key):
    """Yerleşik efektin wav dosyası (yoksa üretilir)."""
    if key not in EFEKTLER:
        raise KeyError(key)
    p = DIR / f"{key}.wav"
    if not p.exists():
        _write_wav(p, EFEKTLER[key][2]())
    return p


def length(key):
    p = builtin_path(key)
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def user_files():
    from .config import AUDIO_EXT, _media_in
    return _media_in(FOLDERS[SFX_DIR_KEY], AUDIO_EXT) if SFX_DIR_KEY in FOLDERS else []


def resolve(ad):
    """Durumdaki efekt adını dosya yoluna çevirir: yerleşik anahtar ya da veri klasörüne göre yol."""
    if ad in EFEKTLER:
        return builtin_path(ad)
    p = (DATA / ad)
    try:
        p = p.resolve()
    except (OSError, ValueError):
        return None
    return p if p.is_file() and DATA.resolve() in p.parents else None


def display(ad):
    return EFEKTLER[ad][0] if ad in EFEKTLER else Path(ad).stem


_LEN = {}


def catalog():
    """Efekt listesi; daha önce üretilmiş olanların süresi de (zaman çizelgesinde gerçek uzunluk görünsün)."""
    out = []
    for k, v in EFEKTLER.items():
        e = {"anahtar": k, "ad": v[0], "kategori": v[1], "aciklama": v[3]}
        p = DIR / f"{k}.wav"
        if k not in _LEN and p.exists():
            try:
                with wave.open(str(p)) as w:
                    _LEN[k] = round(w.getnframes() / w.getframerate(), 2)
            except (OSError, wave.Error, EOFError):
                pass
        if k in _LEN:
            e["sure"] = _LEN[k]
        out.append(e)
    return out


# Günlük dilde başka anlamı olan efektler: yalnızca komutta "ses/efekt" geçerse eklenir.
SESLI_GEREKIR = {"sihir", "dramatik", "zafer", "seviye", "robot", "nefes", "sus", "kalabalik", "kapi", "telefon",
                 "saat", "cam", "kus", "ates", "yagmur", "gong", "sok", "zap", "veri", "ruzgar", "sehir", "orman", "dalga"}

_KISA_SERBEST = {"pop", "tik", "zil", "ding", "boom", "bip", "coin", "davul", "kalp", "dut"}


def find(text_norm):
    """Normalize edilmiş Türkçe metinde geçen efektleri sırasıyla döndürür."""
    hits = []
    for k, words in ESANLAM.items():
        for w in words:
            i = text_norm.find(w)
            if i >= 0 and (i == 0 or not text_norm[i - 1].isalnum()):
                j = i + len(w)
                # kısa kelimeler ("sus", "cam", "kus", "saat") başka kelimelerin parçası olmasın
                if len(w) <= 4 and j < len(text_norm) and text_norm[j].isalnum() and k not in _KISA_SERBEST:
                    continue
                hits.append((i, j, k))
                break
    # "ters zil" içindeki "zil" gibi daha uzun bir eşleşmenin içinde kalanları at
    keep = [h for h in hits if not any(o is not h and o[0] <= h[0] and h[1] <= o[1] and (o[1] - o[0]) > (h[1] - h[0]) for o in hits)]
    return [k for _, _, k in sorted(keep)]


def generate_all():
    for k in EFEKTLER:
        builtin_path(k)

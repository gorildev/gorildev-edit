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


# anahtar: (görünen ad, kategori, üretici, açıklama)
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
    "boom": ("boom", "bum", "patlama", "bass drop", "bas sesi"),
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


def catalog():
    out = [{"anahtar": k, "ad": v[0], "kategori": v[1], "aciklama": v[3]} for k, v in EFEKTLER.items()]
    return out


def find(text_norm):
    """Normalize edilmiş Türkçe metinde geçen efektleri sırasıyla döndürür."""
    hits = []
    for k, words in ESANLAM.items():
        for w in words:
            i = text_norm.find(w)
            if i >= 0 and (i == 0 or not text_norm[i - 1].isalnum()):
                hits.append((i, k))
                break
    return [k for _, k in sorted(hits)]


def generate_all():
    for k in EFEKTLER:
        builtin_path(k)

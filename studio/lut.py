"""Renk: LUT (.cube) desteği, yerleşik LUT'lar ve klipler arası renk eşitleme."""
import numpy as np

from . import media
from .config import CACHE, DATA, FOLDERS

PREFIX = "yerlesik:"
DIR = CACHE / "lut" / "v1"
N = 25


def _sm(x):
    return x * x * (3 - 2 * x)


def _luma(r, g, b):
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _teal_orange(r, g, b):
    y = _luma(r, g, b)
    t = _sm(np.clip(y, 0, 1))
    r2 = r + 0.10 * t - 0.06 * (1 - t)
    g2 = g + 0.02 * t + 0.02 * (1 - t)
    b2 = b - 0.10 * t + 0.10 * (1 - t)
    return _contrast(_sat(r2, g2, b2, 1.1), 1.08)


def _film(r, g, b):
    r2, g2, b2 = _sat(r, g, b, 0.85)
    r2, g2, b2 = [0.05 + 0.9 * _sm(np.clip(c, 0, 1)) for c in (r2, g2, b2)]
    return r2 + 0.02, g2 + 0.01, b2 - 0.02


def _mat(r, g, b):
    r2, g2, b2 = _sat(r, g, b, 0.7)
    return [0.10 + 0.82 * c for c in (r2, g2, b2)]


def _altin(r, g, b):
    y = _luma(r, g, b)
    return _sat(r * 1.06 + 0.03, g * 1.0 + 0.015 * y, b * 0.86, 1.12)


def _gece(r, g, b):
    r2, g2, b2 = _sat(r, g, b, 0.8)
    return _contrast((r2 * 0.88, g2 * 0.96 + 0.01, b2 * 1.1 + 0.03), 1.1)


def _sb(r, g, b):
    y = _luma(r, g, b)
    y = _sm(np.clip((y - 0.5) * 1.25 + 0.5, 0, 1))
    return y, y, y


def _canli(r, g, b):
    return _contrast(_sat(r, g, b, 1.35), 1.06)


def _sat(r, g, b, k):
    y = _luma(r, g, b)
    return y + (r - y) * k, y + (g - y) * k, y + (b - y) * k


def _contrast(rgb, k):
    return tuple((c - 0.5) * k + 0.5 for c in rgb)


YERLESIK = {
    "teal_orange": ("🎬 Teal & Orange", _teal_orange),
    "film": ("🎞 Film", _film),
    "mat": ("🌫 Soluk mat", _mat),
    "altin": ("🌅 Altın saat", _altin),
    "gece": ("🌃 Soğuk gece", _gece),
    "canli": ("🌈 Canlı", _canli),
    "sb": ("◑ Kontrastlı S/B", _sb),
}


def _write_cube(key):
    DIR.mkdir(parents=True, exist_ok=True)
    p = DIR / f"{key}.cube"
    if p.exists():
        return p
    v = np.linspace(0, 1, N)
    b, g, r = np.meshgrid(v, v, v, indexing="ij")             # .cube: kırmızı en hızlı değişir
    R, G, B = YERLESIK[key][1](r, g, b)
    rows = np.stack([np.clip(R, 0, 1), np.clip(G, 0, 1), np.clip(B, 0, 1)], axis=-1).reshape(-1, 3)
    txt = f'TITLE "{key}"\nLUT_3D_SIZE {N}\n' + "\n".join(f"{x:.5f} {y:.5f} {z:.5f}" for x, y, z in rows) + "\n"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(txt, encoding="ascii")
    tmp.replace(p)
    return p


def resolve(val):
    """Durumdaki LUT değeri → dosya yolu (yoksa None)."""
    if not val:
        return None
    if val.startswith(PREFIX):
        key = val[len(PREFIX):]
        return _write_cube(key) if key in YERLESIK else None
    p = DATA / val
    return p if p.is_file() and p.suffix.lower() == ".cube" else None


def name(val):
    if val.startswith(PREFIX):
        return YERLESIK.get(val[len(PREFIX):], (val,))[0]
    return "🎨 " + val.split("/")[-1].rsplit(".", 1)[0]


def catalog():
    out = [{"anahtar": PREFIX + k, "ad": v[0]} for k, v in YERLESIK.items()]
    d = FOLDERS.get("lut")
    if d and d.exists():
        for f in sorted(d.glob("*")):
            if f.suffix.lower() == ".cube" and f.is_file():
                out.append({"anahtar": str(f.relative_to(DATA)).replace("\\", "/"), "ad": "🎨 " + f.stem, "kullanici": True})
    return out


def find(t):
    words = {"teal_orange": ("teal", "turuncu mavi", "hollywood"), "film": ("film lut", "film gorunumu", "filmik"),
             "mat": ("soluk mat", "mat gorunum", "mat renk"), "altin": ("altin saat", "golden hour", "altin"),
             "gece": ("soguk gece", "gece gorunumu"), "canli": ("canli lut",), "sb": ("kontrastli siyah beyaz", "lut siyah")}
    for k, ws in words.items():
        if any(w in t for w in ws):
            return PREFIX + k
    return None


# ------------------------------------------------------------------ renk eşitleme
_stats = {}


def _clip_stats(path, segs):
    key = (str(path), tuple(map(tuple, segs)))
    if key in _stats:
        return _stats[key]
    fr = media.read_frames(path, fps=1.0, w=32, h=32).astype(np.float32)
    sel = [f for i, f in enumerate(fr) if any(s <= i + 0.5 < e for s, e in segs)] or list(fr)
    if not sel:
        return None
    a = np.stack(sel).reshape(-1, 3)
    st = (a.mean(axis=0), a.std(axis=0) + 1e-3)
    _stats[key] = st
    return st


def match_filter(ref, cur):
    """Klibin renk ortalamasını / dağılımını ilk klibe benzetir (lutrgb)."""
    if not ref or not cur:
        return None
    (mr, sr), (mc, sc) = ref, cur
    parts = []
    for ch, i in (("r", 0), ("g", 1), ("b", 2)):
        k = float(np.clip(sr[i] / sc[i], 0.7, 1.45))
        o = float(np.clip(mr[i] - mc[i] * k, -60, 60))
        k, o = 1 + (k - 1) * 0.8, o * 0.8                   # tam eşleme yerine %80: doğal kalsın
        if abs(k - 1) < 0.02 and abs(o) < 2:
            parts.append(f"{ch}=val")
        else:
            parts.append(f"{ch}='clip(val*{k:.3f}{o:+.1f},0,255)'")
    if all(p.endswith("=val") for p in parts):
        return None
    return "lutrgb=" + ":".join(parts)


def match_filters(clips, paths, segs_list):
    """Her klip için renk eşitleme filtresi (ilk klip referans)."""
    out = [None] * len(clips)
    try:
        ref = _clip_stats(paths[0], segs_list[0])
    except Exception:
        return out
    for i in range(1, len(clips)):
        try:
            out[i] = match_filter(ref, _clip_stats(paths[i], segs_list[i]))
        except Exception:
            out[i] = None
    return out

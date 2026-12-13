"""Akıllı kadraj: yatay videoyu dikeye (ya da tersine) çevirirken kadraj ilgi çeken bölgeyi takip eder.

Kareler küçültülüp okunur; hareket, kenar ayrıntısı ve renk doygunluğu ağırlıklı bir "ilgi haritası" çıkarılır,
her karenin ilgi merkezi bulunur. Merkez yolu yumuşatılır (titremesin, kameraman gibi yavaşça kaysın) ve FFmpeg
crop filtresinin zamanla değişen x / y ifadesine dönüştürülür.
"""
import numpy as np

from . import media
from .config import CACHE

FPS = 4.0


def _analyze(path):
    """Her örnek kare için ilgi merkezi (cx, cy), 0-1 aralığında. Önbelleğe alınır."""
    ck = CACHE / f"kadraj_{media._cache_key(path, 'v1')}.npz"
    if ck.exists():
        try:
            d = np.load(ck)
            return d["cx"], d["cy"]
        except Exception:
            pass
    info = media.probe(path)
    w, h = info.get("width") or 16, info.get("height") or 9
    if w >= h:
        sw, sh = 96, max(8, int(round(96 * h / w / 2)) * 2)
    else:
        sw, sh = max(8, int(round(96 * w / h / 2)) * 2), 96
    try:
        fr = media.read_frames(path, fps=FPS, w=sw, h=sh).astype(np.float32)
    except Exception:
        fr = np.zeros((0, sh, sw, 3), np.float32)
    n = len(fr)
    if n == 0:
        cx = cy = np.array([0.5])
    else:
        gray = fr.mean(axis=3)
        mot = np.abs(np.diff(gray, axis=0, prepend=gray[:1]))
        edge = np.abs(np.diff(gray, axis=2, prepend=gray[:, :, :1])) + np.abs(np.diff(gray, axis=1, prepend=gray[:, :1, :]))
        sat = fr.max(axis=3) - fr.min(axis=3)

        def nz(a):
            return a / (a.reshape(n, -1).mean(axis=1)[:, None, None] + 1e-6)
        wgt = 2.0 * nz(mot) + 0.8 * nz(edge) + 0.4 * nz(sat)
        yy, xx = np.mgrid[0:sh, 0:sw]
        prior = np.exp(-(((xx / max(1, sw - 1) - 0.5) / 0.5) ** 2 + ((yy / max(1, sh - 1) - 0.45) / 0.55) ** 2))
        wgt = (wgt * prior[None]) ** 2                       # belirgin bölgeleri öne çıkar
        colp, rowp = wgt.sum(axis=1), wgt.sum(axis=2)
        xs, ys = (np.arange(sw) + 0.5) / sw, (np.arange(sh) + 0.5) / sh
        cx = (colp * xs).sum(1) / (colp.sum(1) + 1e-9)
        cy = (rowp * ys).sum(1) / (rowp.sum(1) + 1e-9)
        cx[colp.sum(1) < 1e-6] = 0.5
        cy[rowp.sum(1) < 1e-6] = 0.5
    try:
        np.savez(ck, cx=cx, cy=cy)
    except Exception:
        pass
    return cx, cy


def _smooth(v, dt):
    """Medyan + ölü bölge + iki yönlü yumuşatma: kadraj küçük oynamalarda durur, büyük kaymada yavaşça gider."""
    v = np.asarray(v, float)
    if len(v) < 3:
        return v
    k = 2
    med = np.array([np.median(v[max(0, i - k):i + k + 1]) for i in range(len(v))])
    dead = 0.05
    pos, out = med[0], []
    rate = min(1.0, 0.9 * dt)                                 # ~1 sn'de hedefe yaklaş
    for x in med:
        d = x - pos
        if abs(d) > dead:
            pos += (d - np.sign(d) * dead) * rate
        out.append(pos)
    out = np.array(out)
    a = min(1.0, 0.8 * dt)
    for rng in (range(1, len(out)), range(len(out) - 2, -1, -1)):
        for i in rng:
            j = i - 1 if rng.step == 1 else i + 1
            out[i] = out[j] + a * (out[i] - out[j])
    return out


def crop_filter(path, segs, src_w, src_h, out_w, out_h):
    """Tutulan parçalar birleştirildikten sonraki klip için zamanla kayan crop filtresi (ya da None).

    segs: tutulan kaynak aralıkları; t = 0 ilk parçanın başı (parçalar arka arkaya).
    """
    if not src_w or not src_h:
        return None
    ra, rb = src_w / src_h, out_w / out_h
    if abs(ra - rb) / rb < 0.03:
        return None
    axis = "x" if ra > rb else "y"
    if axis == "x":
        cw, ch = max(2, int(src_h * rb) // 2 * 2), src_h // 2 * 2
        span = src_w - cw
    else:
        cw, ch = src_w // 2 * 2, max(2, int(src_w / rb) // 2 * 2)
        span = src_h - ch
    if span < 4:
        return None
    cx, cy = _analyze(path)
    track = cx if axis == "x" else cy
    L = sum(e - s for s, e in segs)
    dt = max(0.5, L / 300)
    offs = np.arange(0, L + dt, dt)
    vals = []
    for o in offs:                                            # klip ofseti → kaynak zamanı → ilgi merkezi
        rem, src = o, segs[-1][1]
        for s, e in segs:
            if rem <= e - s:
                src = s + rem
                break
            rem -= e - s
        vals.append(track[min(len(track) - 1, max(0, int(round(src * FPS))))])
    sm = _smooth(vals, dt)
    full = cw if axis == "x" else ch
    size = src_w if axis == "x" else src_h
    pos = [max(0.0, min(span, c * size - full / 2)) for c in sm]
    terms = [f"{pos[0]:.1f}"]
    for i in range(1, len(pos)):
        d = pos[i] - pos[i - 1]
        if abs(d) >= 0.5:
            terms.append(f"{d:+.1f}*clip((t-{offs[i - 1]:.2f})/{dt:.2f},0,1)")
    expr = "".join(terms)
    expr = f"trunc(max(0,min({span},{expr}))/2)*2"
    if axis == "x":
        return f"crop=w={cw}:h={ch}:x='{expr}':y=0"
    return f"crop=w={cw}:h={ch}:x=0:y='{expr}'"

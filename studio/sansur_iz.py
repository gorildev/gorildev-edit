"""Sansür kutusu takibi: kutu, ilk konumundaki nesneyi (elde tutulan ürün, yüz, plaka...) video boyunca izler.

Sonuç videosunun yazısız, efektsiz küçük gri bir kopyası çıkarılır (önbelleğe alınır); kutunun altındaki görüntü
şablon eşleme ile kare kare aranır. Yeni bağımlılık yok: yalnızca ffmpeg + numpy.
"""
import copy
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np

from . import media
from .config import CACHE

VER = 1


def _proxy_state(st):
    """Görüntünün geometrisini değiştirmeyen her şeyi çıkarır (yazı, efekt, renk, ses...)."""
    from . import editor
    s = copy.deepcopy({k: v for k, v in st.items() if not k.startswith("_")})
    for k in ("yazilar", "cikartmalar", "efektler", "sansurler", "katmanlar", "sesefektler", "ses_anahtar"):
        s[k] = []
    s["altyazi"]["aktif"] = False
    s["ilerleme"]["aktif"] = False
    s["logo"]["dosya"] = ""
    s["muzik"]["dosya"] = ""
    s["gecis_sesi"] = ""
    s["solma"] = {"giris": 0, "cikis": 0}
    s["renk"] = copy.deepcopy(editor.DEFAULT["renk"])
    s["renk_esitle"] = False
    s["ses"]["sessiz"] = True
    s["cikis"]["kalite"] = "taslak"
    return s


def frames(st, infos, log=print):
    """Takip için küçük gri kareler. Dönüş: (kareler [n, h, w] uint8, fps)."""
    from . import editor
    s = _proxy_state(st)
    sig = [s, [(i.get("duration"), i.get("width"), i.get("height")) for i in infos], VER]
    key = hashlib.sha1(json.dumps(sig, sort_keys=True, default=str).encode()).hexdigest()[:16]
    total = editor.output_duration(s, [i["duration"] for i in infos])
    fps, ph = (8, 240) if total <= 240 else (5, 200) if total <= 900 else (3, 160)
    f = CACHE / f"iz_{key}.npz"
    if f.exists():
        try:
            d = np.load(f)
            return d["k"], float(d["fps"])
        except Exception:
            f.unlink(missing_ok=True)
    tmp = tempfile.mkdtemp(prefix="iz_", dir=CACHE)
    try:
        args, graph, total, W, H, _, _, extra = editor.build_args(s, infos, True, tmp)
        pw = max(16, int(round(W * ph / H / 2)) * 2)
        graph += f";[vout]fps={fps},scale={pw}:{ph}:flags=area,format=gray[viz];[aout]anullsink"
        gfile = Path(tmp) / "graph.txt"
        gfile.write_text(graph, encoding="utf-8")
        raw = media.run(args + extra + [media.filter_script_option(), gfile, "-map", "[viz]", "-t", f"{total:.3f}",
                                        "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_stdout=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n = len(raw) // (pw * ph)
    k = np.frombuffer(raw[:n * pw * ph], np.uint8).reshape(n, ph, pw)
    try:
        for old in sorted(CACHE.glob("iz_*.npz"), key=lambda p: p.stat().st_mtime)[:-6]:
            old.unlink(missing_ok=True)
        np.savez_compressed(f, k=k, fps=fps)
    except OSError:
        pass
    return k, float(fps)


def _match(img, tpl, cx, cy, r, prev):
    """tpl'yi img içinde (cx, cy) çevresinde ±r pikselde arar. Dönüş: (x, y, fark)."""
    th, tw = tpl.shape
    H, W = img.shape
    x0, x1 = max(0, cx - r), min(W - tw, cx + r)
    y0, y1 = max(0, cy - r), min(H - th, cy + r)
    if x1 < x0 or y1 < y0:
        return cx, cy, 1e9
    reg = img[y0:y1 + th, x0:x1 + tw].astype(np.float32)
    win = np.lib.stride_tricks.sliding_window_view(reg, (th, tw))
    t = tpl - tpl.mean()
    wm = win.mean(axis=(2, 3), keepdims=True)
    d = ((win - wm - t) ** 2).mean(axis=(2, 3))
    yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
    d = d + 0.15 * ((xx - prev[0]) ** 2 + (yy - prev[1]) ** 2)      # büyük sıçramaları cezalandır
    iy, ix = np.unravel_index(int(np.argmin(d)), d.shape)
    return x0 + ix, y0 + iy, float(d[iy, ix])


def track(k, fps, box):
    """box: {bas, son, x, y, w, h, an (konumun doğru olduğu an)}. Dönüş: [[t, x, y], ...] (0–1, sol üst köşe)."""
    n, H, W = k.shape
    if n == 0:
        return []
    sc = 1
    while (box["w"] * W / sc) * (box["h"] * H / sc) > 1400 and sc < 4:
        sc *= 2
    img = k[:, ::sc, ::sc] if sc > 1 else k
    h, w = img.shape[1:]
    bw, bh = max(6, int(round(box["w"] * w))), max(6, int(round(box["h"] * h)))
    bw, bh = min(bw, w), min(bh, h)
    ia = max(0, int(round(box["bas"] * fps)))
    ib = min(n - 1, int(round(box["son"] * fps)))
    an = box.get("an", box["bas"])
    i0 = min(max(int(round(an * fps)), ia), ib)
    x0 = int(round(min(max(0, box["x"] * w), w - bw)))
    y0 = int(round(min(max(0, box["y"] * h), h - bh)))
    pos = {i0: (x0, y0)}
    r = int(max(4, 0.45 * max(bw, bh)))
    ref = img[i0, y0:y0 + bh, x0:x0 + bw].astype(np.float32)
    for order in (range(i0 + 1, ib + 1), range(i0 - 1, ia - 1, -1)):
        x, y = x0, y0
        tpl = ref.copy()
        for i in order:
            nx, ny, _ = _match(img[i], tpl, x, y, r, (x, y))
            x, y = nx, ny
            pos[i] = (x, y)
            cur = img[i, y:y + bh, x:x + bw].astype(np.float32)
            tpl = 0.8 * tpl + 0.1 * cur + 0.1 * ref                       # görünüm değişse de ilk hali unutma
    idx = sorted(pos)
    xs = np.array([pos[i][0] for i in idx], np.float32)
    ys = np.array([pos[i][1] for i in idx], np.float32)
    if len(idx) >= 5:                                                     # titremeyi azalt
        ker = np.ones(5, np.float32) / 5
        xs = np.convolve(np.pad(xs, 2, mode="edge"), ker, "valid")
        ys = np.convolve(np.pad(ys, 2, mode="edge"), ker, "valid")
    return [[round(i / fps, 3), round(float(px) / w, 4), round(float(py) / h, 4)] for i, px, py in zip(idx, xs, ys)]


def tracks(st, infos, log=print):
    """Takip açık her sansür kutusu için yol. Dönüş: {sıra: [[t, x, y], ...]}."""
    want = [i for i, x in enumerate(st["sansurler"]) if x.get("takip")]
    if not want:
        return {}
    k, fps = frames(st, infos, log)
    return {i: track(k, fps, st["sansurler"][i]) for i in want}


def expr(path, key, size, total_px, a, b, step=0.25):
    """Yol → ffmpeg ifadesi (piksel, çift sayıya yuvarlanmış), [a, b] dışında uçtaki değerde kalır."""
    pts = [(t, v) for t, *xy in path for v in [xy[0] if key == "x" else xy[1]]]
    if not pts:
        return "0"
    keep, last = [pts[0]], pts[0][0]
    for t, v in pts[1:]:
        if t - last >= step - 1e-6:
            keep.append((t, v))
            last = t
    if keep[-1] != pts[-1]:
        keep.append(pts[-1])
    span = max(0, total_px - size)
    terms = [f"{keep[0][1] * total_px:.1f}"]
    for (t0, v0), (t1, v1) in zip(keep, keep[1:]):
        dv = (v1 - v0) * total_px
        if abs(dv) < 0.5:
            continue
        terms.append(f"{dv:+.1f}*clip((t-{t0:.3f})/{max(0.01, t1 - t0):.3f},0,1)")
    return f"trunc(max(0,min({span},{''.join(terms)}))/2)*2"

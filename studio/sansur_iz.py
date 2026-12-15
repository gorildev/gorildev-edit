"""Sansür kutusu takibi: kutu, nesneyi (elde tutulan ürün, yüz, plaka...) video boyunca izler.

Sonuç videosunun yazısız, efektsiz küçük gri bir kopyası çıkarılır (önbelleğe alınır). Kutunun altındaki görüntü
ağırlıklı normalize çapraz ilişki (NCC) ile kare kare aranır:
  * kutunun ortası ve hareket eden pikseller daha önemlidir (büyük kutularda sabit arka plana yapışmaz),
  * hız tahmini + uyarlanan arama yarıçapı (hızlı hareket), üç ölçek (nesne yaklaşıp uzaklaşınca),
  * nesne kaybolursa (el arkasına geçti, kadrajdan çıktı) tüm karede yeniden aranır,
  * şablon yalnızca eşleşme güvenilirken güncellenir (kayma birikmez).
Komutla eklenen ve henüz kullanıcının yerleştirmediği kutular ("oto") önce nesnenin üstüne yerleştirilir:
Claude anahtarı varsa kareye bakılarak, yoksa karedeki hareketten tahminle.
Yeni bağımlılık yok: yalnızca ffmpeg + numpy.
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

VER = 2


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
    s["renk"] = copy.deepcopy(editor.DEFAULT["renk"])
    s["renk_esitle"] = False
    s["ses"]["sessiz"] = True
    s["cikis"] = {"kalite": "taslak", "fps": 0, "bitrate": 0, "ses_kbps": 192}
    s["solma"] = {"giris": 0, "cikis": 0, "ses_giris": 0, "ses_cikis": 0}
    return editor.normalize(s)


def _plan(total):
    """(fps, yükseklik): kısa videolarda daha sık kare = hızlı harekette daha sağlam takip."""
    if total <= 90:
        return 12, 240
    if total <= 240:
        return 8, 240
    if total <= 900:
        return 5, 200
    return 3, 160


def _frames_key(st, infos):
    s = _proxy_state(st)
    sig = [s, [(i.get("duration"), i.get("width"), i.get("height")) for i in infos], VER]
    return s, hashlib.sha1(json.dumps(sig, sort_keys=True, default=str).encode()).hexdigest()[:16]


def frames(st, infos, log=print):
    """Takip için küçük gri kareler. Dönüş: (kareler [n, h, w] uint8, fps)."""
    from . import editor
    s, key = _frames_key(st, infos)
    total = editor.output_duration(s, [i["duration"] for i in infos])
    fps, ph = _plan(total)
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


def frame_jpg(st, infos, t, out):
    """Sonuç görüntüsünün t anındaki renkli karesi (yazısız) → out (jpg)."""
    from . import editor
    s = _proxy_state(st)
    tmp = tempfile.mkdtemp(prefix="izk_", dir=CACHE)
    try:
        args, graph, total, W, H, _, _, extra = editor.build_args(s, infos, True, tmp)
        t = max(0.0, min(float(t), total - 0.05))
        graph += f";[vout]trim=start={t:.3f},setpts=PTS-STARTPTS,scale=-2:720[vj];[aout]anullsink"
        gfile = Path(tmp) / "graph.txt"
        gfile.write_text(graph, encoding="utf-8")
        media.run(args + extra + [media.filter_script_option(), gfile, "-map", "[vj]", "-frames:v", "1", "-q:v", "3",
                                  "-y", str(out)])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


# ------------------------------------------------------------------ eşleme
def _resize(a, nh, nw):
    """Çift doğrusal yeniden boyutlandırma (küçük diziler için)."""
    h, w = a.shape
    if (nh, nw) == (h, w):
        return a
    ys = np.linspace(0, h - 1, nh)
    xs = np.linspace(0, w - 1, nw)
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    y1, x1 = np.minimum(y0 + 1, h - 1), np.minimum(x0 + 1, w - 1)
    fy, fx = (ys - y0)[:, None], (xs - x0)[None, :]
    a = a.astype(np.float32)
    top = a[y0][:, x0] * (1 - fx) + a[y0][:, x1] * fx
    bot = a[y1][:, x0] * (1 - fx) + a[y1][:, x1] * fx
    return top * (1 - fy) + bot * fy


def _ncc_map(reg, tpl, wts):
    """reg içinde tpl'nin ağırlıklı NCC haritası (-1..1)."""
    th, tw = tpl.shape
    if reg.shape[0] < th or reg.shape[1] < tw:
        return None
    win = np.lib.stride_tricks.sliding_window_view(reg, (th, tw))
    wn = wts / wts.sum()
    t0 = tpl - (wn * tpl).sum()
    tn = np.sqrt((wn * t0 * t0).sum())
    if tn < 2.0:                                       # dokusuz şablon: güvenilmez
        return None
    num = np.einsum("ijkl,kl->ij", win, wn * t0, optimize=True)
    m1 = np.einsum("ijkl,kl->ij", win, wn, optimize=True)
    m2 = np.einsum("ijkl,kl->ij", win * win, wn, optimize=True)
    sd = np.sqrt(np.maximum(m2 - m1 * m1, 1.0))
    return num / (sd * tn)


def _search(img, tpl, wts, cx, cy, r, prior=0.12):
    """Merkez (cx, cy) çevresinde ±r ara. Dönüş: (merkez x, merkez y, skor) ya da None."""
    th, tw = tpl.shape
    H, W = img.shape
    x0 = int(max(0, round(cx - tw / 2 - r)))
    y0 = int(max(0, round(cy - th / 2 - r)))
    x1 = int(min(W - tw, round(cx - tw / 2 + r)))
    y1 = int(min(H - th, round(cy - th / 2 + r)))
    if x1 < x0 or y1 < y0:
        return None
    m = _ncc_map(img[y0:y1 + th, x0:x1 + tw], tpl, wts)
    if m is None:
        return None
    yy, xx = np.mgrid[0:m.shape[0], 0:m.shape[1]]
    ccx, ccy = x0 + xx + tw / 2, y0 + yy + th / 2
    score = m - prior * (((ccx - cx) ** 2 + (ccy - cy) ** 2) / max(1.0, r * r))
    iy, ix = np.unravel_index(int(np.argmax(score)), score.shape)
    # alt piksel inceltme (parabol)
    fx = fy = 0.0
    if 0 < ix < m.shape[1] - 1:
        a, b, c = score[iy, ix - 1], score[iy, ix], score[iy, ix + 1]
        den = a - 2 * b + c
        fx = 0.5 * (a - c) / den if den < 0 else 0.0
    if 0 < iy < m.shape[0] - 1:
        a, b, c = score[iy - 1, ix], score[iy, ix], score[iy + 1, ix]
        den = a - 2 * b + c
        fy = 0.5 * (a - c) / den if den < 0 else 0.0
    return float(ccx[iy, ix] + fx), float(ccy[iy, ix] + fy), float(m[iy, ix])


def _global(img, tpl, wts):
    """Tüm karede kaba arama (yarı çözünürlük). Dönüş: (cx, cy, skor) ya da None."""
    th, tw = tpl.shape
    if th < 8 or tw < 8:
        im2, t2, w2, f = img, tpl, wts, 1
    else:
        im2 = img[::2, ::2]
        t2 = _resize(tpl, th // 2, tw // 2)
        w2 = _resize(wts, th // 2, tw // 2)
        f = 2
    m = _ncc_map(im2, t2, w2)
    if m is None:
        return None
    iy, ix = np.unravel_index(int(np.argmax(m)), m.shape)
    cx, cy = ix * f + tw / 2, iy * f + th / 2
    fine = _search(img, tpl, wts, cx, cy, 3 * f, prior=0.0)
    return fine if fine else (cx, cy, float(m[iy, ix]))


def _weights(img, i0, x, y, bw, bh, fps):
    """Kutu içi ağırlıklar: ortaya yakın + arka plandan ayrışan (hareket eden nesneye ait) pikseller önemli.
    Arka plan = kutu bölgesinin ±2 sn boyunca zamansal medyanı; o andaki kare medyandan farklıysa orası nesnedir."""
    gy = np.exp(-0.5 * ((np.arange(bh) - (bh - 1) / 2) / (0.4 * bh)) ** 2)
    gx = np.exp(-0.5 * ((np.arange(bw) - (bw - 1) / 2) / (0.4 * bw)) ** 2)
    g = np.outer(gy, gx).astype(np.float32)
    n = img.shape[0]
    a, b = max(0, i0 - int(2 * fps)), min(n, i0 + int(2 * fps) + 1)
    if b - a >= 5:
        stack = img[a:b:max(1, (b - a) // 25), y:y + bh, x:x + bw].astype(np.float32)
        med = np.median(stack, axis=0)
        fg = np.clip((np.abs(img[i0, y:y + bh, x:x + bw].astype(np.float32) - med) - 6) / 18, 0, 1)
        # biraz yay: nesnenin kenarları da dahil olsun
        fg = np.maximum.reduce([fg, np.roll(fg, 1, 0), np.roll(fg, -1, 0), np.roll(fg, 1, 1), np.roll(fg, -1, 1)])
        if 0.06 < (fg * g).sum() / g.sum() < 0.92:     # gerçekten bir ön plan nesnesi seçildiyse
            g = g * (0.06 + 0.94 * fg)
    return g + 1e-3


def track(k, fps, box):
    """box: {bas, son, x, y, w, h, an (konumun doğru olduğu an)}. Dönüş: [[t, x, y], ...] (0–1, sol üst köşe)."""
    n, H, W = k.shape
    if n == 0:
        return []
    sc = 1
    while (box["w"] * W / sc) * (box["h"] * H / sc) > 1600 and sc < 4:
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
    ref = img[i0, y0:y0 + bh, x0:x0 + bw].astype(np.float32)
    wts = _weights(img, i0, x0, y0, bw, bh, fps)
    c0 = (x0 + bw / 2, y0 + bh / 2)
    pos = {i0: c0}
    base_r = max(4.0, 0.5 * max(bw, bh)) * float(box.get("hassas", 1.0))   # hassasiyet: hızlı nesneler için geniş arama
    for order in (range(i0 + 1, ib + 1), range(i0 - 1, ia - 1, -1)):
        cx, cy = c0
        vx = vy = 0.0
        s = 1.0
        tpl = ref.copy()
        lost = 0
        for i in order:
            if i % 6 == 0:
                media.check_cancel()                      # "Tüm işlemleri durdur" hesaplamayı da kessin
            fr = img[i].astype(np.float32)
            px, py = cx + vx, cy + vy
            r = base_r + 1.5 * float(np.hypot(vx, vy)) + 2 * lost
            best = None
            scales = {max(0.6, s * 0.93), s, min(1.7, s * 1.07)} if (i % 3 == 0 or lost) else {s}
            for ss in sorted(scales):
                th, tw = max(6, int(round(bh * ss))), max(6, int(round(bw * ss)))
                if th >= h or tw >= w:
                    continue
                res = _search(fr, _resize(tpl, th, tw), _resize(wts, th, tw), px, py, r)
                if res and (best is None or res[2] > best[0][2] + (0.01 if ss != s else 0)):
                    best = (res, ss)
            ok = best is not None and best[0][2] >= 0.45
            if not ok and lost >= 1:
                g = _global(fr, _resize(ref, max(6, int(round(bh * s))), max(6, int(round(bw * s)))),
                            _resize(wts, max(6, int(round(bh * s))), max(6, int(round(bw * s)))))
                if g and g[2] >= 0.62:
                    best, ok = (g, s), True
                    vx = vy = 0.0
            if ok:
                (nx, ny, sc_), s = best[0], best[1]
                if lost == 0:
                    vx, vy = 0.6 * vx + 0.4 * (nx - cx), 0.6 * vy + 0.4 * (ny - cy)
                cx, cy = nx, ny
                lost = 0
                if sc_ > 0.72:                         # güvenilir eşleşme: şablonu yavaşça güncelle
                    th, tw = max(6, int(round(bh * s))), max(6, int(round(bw * s)))
                    ax, ay = int(round(cx - tw / 2)), int(round(cy - th / 2))
                    if 0 <= ax and 0 <= ay and ax + tw <= w and ay + th <= h:
                        cur = _resize(fr[ay:ay + th, ax:ax + tw], bh, bw)
                        tpl = 0.82 * tpl + 0.12 * cur + 0.06 * ref
            else:
                lost += 1
                vx, vy = 0.6 * vx, 0.6 * vy
                cx, cy = px, py
            cx = min(max(cx, bw / 2), w - bw / 2)
            cy = min(max(cy, bh / 2), h - bh / 2)
            pos[i] = (cx, cy)
    idx = sorted(pos)
    xs = np.array([pos[i][0] for i in idx], np.float32)
    ys = np.array([pos[i][1] for i in idx], np.float32)
    if len(idx) >= 3:                                  # titremeyi azalt (hızlı harekette gecikme yapmayacak kadar)
        ker = np.array([1, 2, 1], np.float32) / 4
        xs = np.convolve(np.pad(xs, 1, mode="edge"), ker, "valid")
        ys = np.convolve(np.pad(ys, 1, mode="edge"), ker, "valid")
    return [[round(i / fps, 3), round(float(min(max(0.0, (px - bw / 2) / w), 1 - bw / w)), 4),
             round(float(min(max(0.0, (py - bh / 2) / h), 1 - bh / h)), 4)] for i, px, py in zip(idx, xs, ys)]


# ------------------------------------------------------------------ otomatik yerleştirme
def motion_spots(k, fps, t, count, avoid=()):
    """t anı çevresinde en çok hareket olan count bölge. Dönüş: [{x, y, w, h}] (0–1) — hareket yoksa []."""
    n, H, W = k.shape
    if n < 3:
        return []
    i0 = min(n - 1, max(0, int(round(t * fps))))
    e = None
    for span in (0.35, 0.8, 1.5):                     # önce dar pencere (iz bırakmasın), hareket azsa genişlet
        d = max(1, int(round(span * fps)))
        a, b = max(0, i0 - d), min(n, i0 + d + 1)
        if b - a < 3:
            continue
        st = k[a:b].astype(np.float32)
        e = np.abs(np.diff(st, axis=0)).mean(axis=0)
        e = np.maximum(0, e - np.median(e) - 1.5)
        if e.max() > 6:
            break
    if e is None:
        return []
    rad = max(2, int(0.06 * H))
    c = np.cumsum(np.cumsum(np.pad(e, ((rad + 1, rad), (rad + 1, rad))), 0), 1)
    s = (c[2 * rad + 1:, 2 * rad + 1:] - c[:-2 * rad - 1, 2 * rad + 1:] - c[2 * rad + 1:, :-2 * rad - 1]
         + c[:-2 * rad - 1, :-2 * rad - 1]) / (2 * rad + 1) ** 2
    for b in avoid:                                    # başka kutunun zaten kapladığı nesne
        mx, my = 0.5 * b["w"], 0.5 * b["h"]
        s[max(0, int((b["y"] - my) * H)):int((b["y"] + b["h"] + my) * H) + 1,
          max(0, int((b["x"] - mx) * W)):int((b["x"] + b["w"] + mx) * W) + 1] = 0
    if s.max() < 1.0:
        return []
    out, sup = [], s.copy()
    for _ in range(count):
        iy, ix = np.unravel_index(int(np.argmax(sup)), sup.shape)
        pk = sup[iy, ix]
        if pk < 0.35 * s.max() or pk <= 0:
            break
        # bölgenin kabaca boyu: tepe değerin yarısından büyük alan
        y0, y1 = max(0, iy - int(0.3 * H)), min(H, iy + int(0.3 * H))
        x0, x1 = max(0, ix - int(0.3 * W)), min(W, ix + int(0.3 * W))
        m = s[y0:y1, x0:x1] > 0.5 * pk
        ys, xs = np.nonzero(m)
        bw = (xs.max() - xs.min() + 1) / W if len(xs) else 0.2
        bh = (ys.max() - ys.min() + 1) / H if len(ys) else 0.2
        bw, bh = min(0.45, max(0.15, bw * 1.25)), min(0.45, max(0.15, bh * 1.25))
        out.append({"x": round(float(min(max(0, ix / W - bw / 2), 1 - bw)), 4),
                    "y": round(float(min(max(0, iy / H - bh / 2), 1 - bh)), 4), "w": round(float(bw), 4), "h": round(float(bh), 4)})
        sup[max(0, iy - int(0.22 * H)):iy + int(0.22 * H), max(0, ix - int(0.22 * W)):ix + int(0.22 * W)] = 0
    return out


def place(st, infos, idx, k, fps, log=print):
    """Komutla eklenen ("oto") kutuları nesnenin üstüne koyar. Dönüş: 'ai' / 'hareket' / ''."""
    if not idx:
        return ""
    boxes = [st["sansurler"][i] for i in idx]
    t = boxes[0].get("an", boxes[0]["bas"])
    from . import ai
    media.check_cancel()
    if ai.available():
        try:
            tmp = Path(tempfile.mkdtemp(prefix="izai_", dir=CACHE))
            try:
                jpg = frame_jpg(st, infos, t, tmp / "kare.jpg")
                found = ai.locate_objects(jpg, [b.get("ad") or "sansürlenecek nesne" for b in boxes])
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            hit = 0
            for b, f in zip(boxes, found):
                if f and f.get("bulundu"):
                    w, h = min(0.9, max(0.04, f["w"] * 1.12)), min(0.9, max(0.04, f["h"] * 1.12))
                    cx, cy = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
                    b.update(x=round(min(max(0, cx - w / 2), 1 - w), 4), y=round(min(max(0, cy - h / 2), 1 - h), 4),
                             w=round(w, 4), h=round(h, 4), oto=False)
                    hit += 1
            if hit == len(boxes):
                return "ai"
            log(f"Yapay zeka {len(boxes) - hit} nesneyi karede bulamadı, hareketten tahmin ediliyor.")
        except Exception as e:
            log(f"Yapay zeka nesneyi bulamadı ({str(e)[:160]}), hareketten tahmin ediliyor.")
    rest = [b for b in boxes if b.get("oto")]
    spots = motion_spots(k, fps, t, len(rest), [b for b in st["sansurler"] if b.get("takip") and not b.get("oto")])
    spots.sort(key=lambda s: s["x"])
    for b, s in zip(sorted(rest, key=lambda b: b["x"]), spots):
        b.update(**s, oto=False)
    for b in rest:
        b["oto"] = False                             # bulunamadıysa da yerinde kalsın, tekrar denenmesin
    return "hareket" if spots else ""


def tracks(st, infos, log=print):
    """Takip açık her sansür kutusu için yol. "oto" kutular önce yerleştirilir (st yerinde güncellenir).
    Dönüş: {sıra: [[t, x, y], ...]}."""
    want = [i for i, x in enumerate(st["sansurler"]) if x.get("takip")]
    if not want:
        return {}
    _, fkey = _frames_key(st, infos)
    memo = _memo_load()

    def bkey(b):
        return fkey + json.dumps([b[k] for k in ("bas", "son", "x", "y", "w", "h")] + [b.get("an", b["bas"])])
    if all(not st["sansurler"][i].get("oto") and bkey(st["sansurler"][i]) in memo for i in want):
        return {i: memo[bkey(st["sansurler"][i])] for i in want}      # canlı önizlemede zaten hesaplandı
    k, fps = frames(st, infos, log)
    oto = [i for i in want if st["sansurler"][i].get("oto")]
    if oto:
        st["_yerlesim"] = place(st, infos, oto, k, fps, log)
    out = {}
    for i in want:
        media.check_cancel()
        b = st["sansurler"][i]
        out[i] = memo.get(bkey(b)) or track(k, fps, b)
        memo[bkey(b)] = out[i]
    _memo_save(memo)
    return out


_MEMO = CACHE / "iz_yollar.json"


def _memo_load():
    try:
        return json.loads(_MEMO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _memo_save(memo):
    try:
        items = list(memo.items())[-60:]                      # en son 60 kutu yeter
        _MEMO.write_text(json.dumps(dict(items)), encoding="utf-8")
    except OSError:
        pass


def _simplify(pts, tol):
    """Douglas-Peucker: doğrusal ara noktaları at (tol piksel içinde)."""
    if len(pts) <= 2:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (t0, v0), (t1, v1) = pts[a], pts[b]
        best, bi = -1.0, -1
        for k in range(a + 1, b):
            t, v = pts[k]
            d = abs(v - (v0 + (v1 - v0) * (t - t0) / max(1e-9, t1 - t0)))
            if d > best:
                best, bi = d, k
        if best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def _balanced_sum(terms):
    """a+b+c+... yerine ((a+b)+(c+d))...: FFmpeg 7+ ifade derinliğini ~100 ile sınırlıyor; düz toplam uzun
    videolarda "Failed to configure input pad" hatası verir. Dengeli ağaçta derinlik log2(n)."""
    while len(terms) > 1:
        terms = [f"({terms[i]}+{terms[i + 1]})" if i + 1 < len(terms) else terms[i] for i in range(0, len(terms), 2)]
    return terms[0]


def expr(path, key, size, total_px, a, b, step=0.25):
    """Yol → ffmpeg ifadesi (piksel, çift sayıya yuvarlanmış), [a, b] dışında uçtaki değerde kalır."""
    pts = [(t, v * total_px) for t, *xy in path for v in [xy[0] if key == "x" else xy[1]]]
    if not pts:
        return "0"
    keep, last = [pts[0]], pts[0][0]
    for t, v in pts[1:]:
        if t - last >= step - 1e-6:
            keep.append((t, v))
            last = t
    if keep[-1] != pts[-1]:
        keep.append(pts[-1])
    keep = _simplify(keep, 1.5)
    span = max(0, total_px - size)
    terms = [f"{keep[0][1]:.1f}"]
    for (t0, v0), (t1, v1) in zip(keep, keep[1:]):
        dv = v1 - v0
        if abs(dv) < 0.5:
            continue
        terms.append(f"{dv:.1f}*clip((t-{t0:.3f})/{max(0.01, t1 - t0):.3f},0,1)")
    return f"trunc(max(0,min({span},{_balanced_sum(terms)}))/2)*2"


def center_expr(path, key, total_px, step=0.125):
    """Merkez yolu [[t, cx, cy]] (0-1) → piksel ifadesi (sınırsız; yazı / emoji / logo konumu için)."""
    pts = [(t, (cx if key == "x" else cy) * total_px) for t, cx, cy in path]
    if not pts:
        return "0"
    keep, last = [pts[0]], pts[0][0]
    for t, v in pts[1:]:
        if t - last >= step - 1e-6:
            keep.append((t, v))
            last = t
    if keep[-1] != pts[-1]:
        keep.append(pts[-1])
    keep = _simplify(keep, 1.5)
    terms = [f"{keep[0][1]:.1f}"]
    for (t0, v0), (t1, v1) in zip(keep, keep[1:]):
        dv = v1 - v0
        if abs(dv) < 0.5:
            continue
        terms.append(f"{dv:.1f}*clip((t-{t0:.3f})/{max(0.01, t1 - t0):.3f},0,1)")
    return _balanced_sum(terms)


def _corrected(path, box, fixes):
    """Kutunun sol üst yolu → merkez yolu; elle düzeltmeler ([[t, cx, cy]]) aradaki kaymayı yumuşakça giderir."""
    w, h = box["w"], box["h"]
    cen = [[t, x + w / 2, y + h / 2] for t, x, y in path]
    if not cen or not fixes:
        return cen
    ts = np.array([p[0] for p in cen])
    xs, ys = np.array([p[1] for p in cen]), np.array([p[2] for p in cen])
    anchors = [(box["an"], 0.0, 0.0)]
    for t, cx, cy in fixes:
        anchors.append((t, cx - float(np.interp(t, ts, xs)), cy - float(np.interp(t, ts, ys))))
    anchors.sort()
    at = np.array([a[0] for a in anchors])
    dx = np.interp(ts, at, [a[1] for a in anchors])
    dy = np.interp(ts, at, [a[2] for a in anchors])
    return [[round(float(t), 3), round(float(np.clip(x + a, 0, 1)), 4), round(float(np.clip(y + b, 0, 1)), 4)]
            for t, x, y, a, b in zip(ts, xs, ys, dx, dy)]


OVERLAY_KINDS = (("yazi", "yazilar"), ("cikartma", "cikartmalar"), ("katman", "katmanlar"))


def overlay_boxes(st, total):
    """Nesneye yapışık öğelerin takip kutuları: {"yazi:0": kutu, ...}."""
    out = {}
    for kind, field in OVERLAY_KINDS:
        for i, it in enumerate(st.get(field) or []):
            z = it.get("iz")
            if not z:
                continue
            b = it["bas"]
            e = it["son"] if it.get("son", 0) > b else total
            if z.get("dur", 0) > b:                       # takip burada durur, öğe son konumunda kalır
                e = min(e, z["dur"])
            out[f"{kind}:{i}"] = {"bas": b, "son": min(e, total), "x": z["x"], "y": z["y"], "w": z["w"], "h": z["h"],
                                  "an": min(max(z["an"], b), e), "hassas": z.get("hassas", 1.0)}
    return out


def overlay_tracks(st, infos, log=print):
    """Yazı / emoji / logo takibi. Dönüş: {"yazi:0": [[t, cx, cy], ...]} (merkez, 0-1)."""
    from . import editor
    total = editor.output_duration(st, [i["duration"] for i in infos])
    boxes = overlay_boxes(st, total)
    if not boxes:
        return {}
    _, fkey = _frames_key(st, infos)
    memo = _memo_load()

    def bkey(b):
        return fkey + json.dumps([round(b[k], 4) for k in ("bas", "son", "x", "y", "w", "h", "an", "hassas")])
    k = fps = None
    out = {}
    for key, b in boxes.items():
        media.check_cancel()
        path = memo.get(bkey(b))
        if path is None:
            if k is None:
                k, fps = frames(st, infos, log)
            path = track(k, fps, b)
            memo[bkey(b)] = path
        kind, i = key.split(":")
        field = dict(OVERLAY_KINDS)[kind]
        out[key] = _corrected(path, b, st[field][int(i)].get("iz_duz") or [])
    _memo_save(memo)
    return out

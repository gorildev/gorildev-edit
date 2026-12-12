"""Kapak (thumbnail) yapıcı: videodaki en iyi kareyi seçer, üstüne büyük başlık yazar."""
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

from . import editor, media
from .config import CACHE, FOLDERS

BOYUT = {"9:16": (1080, 1920), "16:9": (1280, 720), "1:1": (1080, 1080), "4:5": (1080, 1350)}


def _frames(st, n=18):
    """Kliplerin tutulan kısımlarından eşit aralıklı aday kareler: [(yol, kaynak zamanı)]."""
    infos = editor.clip_infos(st)
    cands = []
    for c, inf in zip(st["klipler"], infos):
        if inf.get("yok") or not inf.get("has_video"):
            continue
        for a, b in editor.keep_segments(c, inf["duration"]):
            cands.append((editor.clip_path(c), a, b))
    if not cands:
        return []
    total = sum(b - a for _, a, b in cands)
    out = []
    for k in range(n):
        t = total * (k + 0.5) / n
        for p, a, b in cands:
            if t <= b - a:
                out.append((p, a + t))
                break
            t -= b - a
    return out


def _grab(path, t, dst):
    subprocess.run([media.ffmpeg_bin(), "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                    "-vf", "scale='min(1280,iw)':-2", str(dst)], capture_output=True, timeout=60)
    return dst.exists()


def _score(img):
    """Net, renkli, iyi pozlanmış ve yüz/ana konu içeren (merkezde ayrıntılı) kareler yüksek puan alır."""
    a = np.asarray(img.convert("RGB").resize((320, int(320 * img.height / img.width))), dtype=np.float32)
    g = a.mean(axis=2)
    lap = np.abs(4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:])
    sharp = float(lap.mean())
    h, w = lap.shape
    center = float(lap[h // 4:3 * h // 4, w // 4:3 * w // 4].mean())
    rg, yb = a[..., 0] - a[..., 1], 0.5 * (a[..., 0] + a[..., 1]) - a[..., 2]
    color = float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2))
    bright = float(g.mean())
    expo = 1.0 - min(1.0, abs(bright - 120) / 120)
    return sharp * 0.6 + center * 0.6 + color * 0.35 + expo * 25


def _fit(img, W, H):
    from PIL import Image
    s = max(W / img.width, H / img.height)
    img = img.resize((max(W, int(img.width * s + 0.5)), max(H, int(img.height * s + 0.5))), Image.LANCZOS)
    x, y = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((x, y, x + W, y + H))


def _wrap(d, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def make(st, baslik="", renk="sari", konum="alt", cikartma=None, oran=None):
    """Kapak resmini Çıktılar klasörüne kaydeder. Dönüş: (yol, seçilen kare zamanı)."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    from .captions import _color, _upper_tr
    from . import cikartma as stk

    st = editor.normalize(st)
    oran = oran or (st["format"]["oran"] if st["format"]["oran"] in BOYUT else "9:16")
    W, H = BOYUT[oran]
    cands = _frames(st)
    if not cands:
        raise RuntimeError("Kapak için videoda kare bulunamadı.")
    best, best_s, best_t = None, -1.0, 0.0
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        for k, (p, t) in enumerate(cands):
            f = Path(tmp) / f"k{k}.jpg"
            if not _grab(p, t, f):
                continue
            im = Image.open(f)
            im.load()
            sc = _score(im)
            if sc > best_s:
                best, best_s, best_t = im, sc, t
    if best is None:
        raise RuntimeError("Kapak için kare alınamadı.")
    img = _fit(best.convert("RGB"), W, H)
    img = ImageEnhance.Contrast(img).enhance(1.12)
    img = ImageEnhance.Color(img).enhance(1.25)
    img = ImageEnhance.Sharpness(img).enhance(1.3)
    img = img.convert("RGBA")
    baslik = (baslik or "").strip()
    if baslik:
        txt = _upper_tr(baslik)
        grad = Image.new("L", (1, H))
        for y in range(H):                                    # metnin okunması için koyu geçiş
            fy = y / H
            v = (fy - 0.45) / 0.55 if konum == "alt" else (0.55 - fy) / 0.55 if konum == "ust" else 0.25
            grad.putpixel((0, y), int(200 * max(0.0, min(1.0, v))))
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        shade.putalpha(grad.resize((W, H)))
        img.alpha_composite(shade)
        d = ImageDraw.Draw(img)
        fpath = editor._font()
        size = int(min(W, H) * 0.16)
        while True:
            font = ImageFont.truetype(str(fpath), size) if fpath else ImageFont.load_default()
            lines = _wrap(d, txt, font, W * 0.88)
            if (len(lines) <= 3 and all(d.textlength(l, font=font) <= W * 0.9 for l in lines)) or size < 30:
                break
            size = int(size * 0.9)
        lh = size * 1.08
        block = lh * len(lines)
        y0 = {"alt": H * 0.93 - block, "ust": H * 0.07, "orta": (H - block) / 2}.get(konum, H * 0.93 - block)
        col = _color(renk, (255, 221, 0))
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for i, line in enumerate(lines):
            gd.text((W / 2, y0 + i * lh + lh / 2), line, font=font, anchor="mm", fill=(0, 0, 0, 255),
                    stroke_width=max(4, size // 7), stroke_fill=(0, 0, 0, 255))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(size * 0.12)))
        for i, line in enumerate(lines):
            c = col if i == len(lines) - 1 or len(lines) == 1 else (255, 255, 255)
            d.text((W / 2, y0 + i * lh + lh / 2), line, font=font, anchor="mm", fill=c + (255,),
                   stroke_width=max(4, size // 10), stroke_fill=(0, 0, 0, 255))
    if cikartma and cikartma in stk.CIKARTMALAR:
        s = stk.image(cikartma, int(min(W, H) * 0.3))
        img.alpha_composite(s, (int(W * 0.95 - s.width), int(H * 0.05)))
    stem = editor._safe_stem(Path(st["klipler"][0]["yol"]).stem)
    out = FOLDERS["cikti"] / f"{stem}_kapak_{time.strftime('%Y%m%d_%H%M%S')}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=92)
    return out, best_t

"""Otomatik altyazı: konuşmayı yazıya döker (faster-whisper) ve CapCut tarzı altyazı katmanı çizer."""
import json
import math
import os
import re
from pathlib import Path

from . import media
from .config import CACHE, load_settings

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

MODEL_SIZES = {"tiny": "~75 MB", "base": "~145 MB", "small": "~480 MB", "medium": "~1.5 GB"}
_model, _model_name = None, None


def model_name():
    n = load_settings().get("whisper_model", "small")
    return n if n in MODEL_SIZES else "small"


def _get_model(log):
    global _model, _model_name
    name = model_name()
    if _model is None or _model_name != name:
        try:
            try:
                from faster_whisper import WhisperModel
            except ImportError:
                from . import addons
                if not addons.available("altyazi"):
                    raise
                log(f"Altyazı motoru ilk kullanım için indiriliyor (~{addons.size_mb('altyazi')} MB)...")
                addons.ensure("altyazi", log)
                from faster_whisper import WhisperModel
        except ImportError as e:
            raise RuntimeError("Altyazı motoru yüklenemedi. Kurulu değilse: pip install faster-whisper. "
                               "Windows'ta sorun sürerse Microsoft Visual C++ Redistributable (x64) kurun. "
                               f"Ayrıntı: {e}")
        root = CACHE / "whisper"
        if not any(root.glob(f"**/*{name}*")):
            log(f"Altyazı modeli ilk kullanım için indiriliyor ({name}, {MODEL_SIZES[name]})...")
        _model = WhisperModel(name, device="cpu", compute_type="int8", download_root=str(root))
        _model_name = name
    return _model


def transcribe(path, lang="tr", log=print):
    """Videonun tamamındaki kelimeleri zamanlarıyla döndürür: [{"w", "s", "e"}]. Önbelleğe alınır."""
    path = Path(path)
    info = media.probe(path)
    if not info["has_audio"]:
        return []
    ck = CACHE / f"words_{media._cache_key(path, model_name() + lang)}.json"
    if ck.exists():
        return json.loads(ck.read_text(encoding="utf-8"))
    model = _get_model(log)
    log(f"Konuşma yazıya dökülüyor: {path.name}")
    audio = media.read_audio(path, sr=16000)
    if audio is None:
        return []
    segs, _ = model.transcribe(audio, language=None if lang == "otomatik" else lang,
                               word_timestamps=True, vad_filter=True)
    words = []
    for s in segs:
        media.check_cancel()                              # durdurulunca yazıya dökme de dursun
        for w in (s.words or []):
            t = w.word.strip()
            if t:
                words.append({"w": t, "s": round(float(w.start), 3), "e": round(float(w.end), 3)})
    ck.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return words


def build(plan, style, log=print):
    """Plan zaman çizelgesine göre altyazı parçaları üretir."""
    cfg = style["altyazi"]
    cache = {}
    out = []
    for c in plan["klipler"]:
        if c["yol"] not in cache:
            cache[c["yol"]] = transcribe(c["yol"], cfg["dil"], log)
        a = c["baslangic"]
        b = a + c["sure"] * c["hiz"]
        end_slot = c["cikis_bas"] + c["sure"]
        for w in cache[c["yol"]]:
            if w["s"] >= a - 0.05 and w["s"] < b - 0.05:
                s = c["cikis_bas"] + max(0.0, w["s"] - a) / c["hiz"]
                e = min(end_slot, c["cikis_bas"] + (w["e"] - a) / c["hiz"])
                out.append({"w": w["w"], "bas": round(s, 3), "son": round(max(e, s + 0.12), 3)})
    out.sort(key=lambda x: x["bas"])
    for i in range(len(out) - 1):  # üst üste binmeyi önle
        out[i]["son"] = min(out[i]["son"], out[i + 1]["bas"])
    return chunk(out, cfg["mod"])


def chunk(words, mode):
    maxw = {"kelime": 1, "grup": 3, "cumle": 7, "birikerek": 5}.get(mode, 3)
    chunks, cur = [], []
    for i, w in enumerate(words):
        gap = w["bas"] - cur[-1]["son"] if cur else 0
        if cur and (len(cur) >= maxw or gap > 0.6 or re.search(r"[.!?…]$", cur[-1]["w"])
                    or (mode == "cumle" and sum(len(x["w"]) for x in cur) > 34)):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    res = []
    for i, ws in enumerate(chunks):
        nxt = chunks[i + 1][0]["bas"] if i + 1 < len(chunks) else ws[-1]["son"] + 0.4
        son = min(nxt, ws[-1]["son"] + 0.35)
        res.append({"bas": ws[0]["bas"], "son": round(son, 3), "metin": " ".join(x["w"] for x in ws),
                    "kelimeler": ws})
    return res


def retext(ch, text):
    """Kullanıcı altyazı metnini düzeltince kelime zamanlarını yeniden dağıt."""
    parts = text.split()
    ch["metin"] = " ".join(parts)
    if not parts:
        ch["kelimeler"] = []
        return ch
    d = (ch["son"] - ch["bas"]) / len(parts)
    ch["kelimeler"] = [{"w": p, "bas": round(ch["bas"] + i * d, 3), "son": round(ch["bas"] + (i + 1) * d, 3)}
                       for i, p in enumerate(parts)]
    return ch


# ------------------------------------------------------------------ çizim
COLORS = {"white": (255, 255, 255), "beyaz": (255, 255, 255), "yellow": (255, 221, 0), "sari": (255, 221, 0),
          "cyan": (0, 230, 255), "green": (60, 255, 110), "yesil": (60, 255, 110), "red": (255, 60, 70),
          "kirmizi": (255, 60, 70), "orange": (255, 150, 30), "turuncu": (255, 150, 30), "pink": (255, 90, 200),
          "pembe": (255, 90, 200), "black": (0, 0, 0), "siyah": (0, 0, 0), "mor": (170, 100, 255)}


def _color(name, default=(255, 255, 255)):
    n = str(name).strip().lower()
    if re.fullmatch(r"#?[0-9a-f]{6}", n):
        n = n.lstrip("#")
        return tuple(int(n[i:i + 2], 16) for i in (0, 2, 4))
    return COLORS.get(n, default)


def _upper_tr(t):
    return t.replace("i", "İ").replace("ı", "I").upper()


def render_overlay(chunks, style, W, H, fps, total, tmpdir, font_path):
    """Altyazıları saydam PNG dizisi olarak çizer. Dönüş: (ffconcat dosyası, y konumu)."""
    from PIL import Image, ImageDraw, ImageFont

    cfg = style["altyazi"]
    size = max(14, int(cfg["boyut"] * W / 1080))
    stil = cfg.get("stil", "klasik")
    if stil == "minimal":
        size = max(12, int(size * 0.72))
    if stil == "hormozi":
        size = int(size * 1.12)
    emoji_on = bool(cfg.get("emoji"))
    band_h = _even(size * (5.2 if emoji_on else 3.6))
    center = {"alt": 0.74, "orta": 0.5, "ust": 0.2}[cfg["konum"]]
    y0 = max(0, min(H - band_h, _even(H * center - band_h / 2)))
    base_c, hi_c = _color(cfg["renk"]), _color(cfg["vurgu"], (255, 221, 0))
    if cfg.get("stil") == "neon" and cfg["vurgu"] in ("sari", "yellow"):
        hi_c = (255, 60, 200)                                  # neon için sarı yerine pembe parıltı
    if stil == "hormozi" and cfg["vurgu"] in ("sari", "yellow"):
        hi_c = (91, 255, 106)
    if stil == "mrbeast":
        base_c = (255, 221, 0) if cfg["renk"] in ("beyaz", "white") else base_c

    fonts = {}

    def font(sz):
        if sz not in fonts:
            fonts[sz] = ImageFont.truetype(font_path, sz) if font_path else ImageFont.load_default()
        return fonts[sz]

    tmp = Path(tmpdir)
    counter = [0]

    def save(img):
        counter[0] += 1
        name = f"cap_{counter[0]:05d}.png"
        img.save(tmp / name, compress_level=1)
        return name

    blank = save(Image.new("RGBA", (W, band_h), (0, 0, 0, 0)))

    emo_cache = {}

    def emoji_img(key, px):
        from . import cikartma
        if (key, px) not in emo_cache:
            emo_cache[(key, px)] = cikartma.image(key, px)
        return emo_cache[(key, px)]

    def draw(words, active, scale, emo=None, emo_scale=1.0, said=-1):
        """said: bu sıradaki kelimeye kadar söylenenler (karaoke)."""
        from PIL import ImageFilter
        img = Image.new("RGBA", (W, band_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        f = font(size)
        texts = [_upper_tr(w["w"]) if cfg["buyuk_harf"] else w["w"] for w in words]
        space = d.textlength(" ", font=f) * (1.8 if stil == "kutu" else 1.0)
        widths = [d.textlength(t, font=f) for t in texts]
        lines, cur, cw = [], [], 0.0
        for i, wd in enumerate(widths):
            if cur and cw + space + wd > W * 0.88:
                lines.append(cur)
                cur, cw = [], 0.0
            cw += (space if cur else 0) + wd
            cur.append(i)
        if cur:
            lines.append(cur)
        lines = lines[-2:]
        lh = size * (1.32 if stil == "kutu" else 1.18)
        top = band_h / 2 - lh * len(lines) / 2 + (size * 0.7 if emoji_on else 0)
        stroke = max(2, size // 11)
        glow = Image.new("RGBA", (W, band_h), (0, 0, 0, 0)) if stil == "neon" else None
        gd = ImageDraw.Draw(glow) if glow else None
        for li, line in enumerate(lines):
            lw = sum(widths[i] for i in line) + space * (len(line) - 1)
            x = (W - lw) / 2
            yc = top + li * lh + lh / 2
            for i in line:
                is_act = i == active
                sz = int(size * scale) if is_act else size
                ff = font(sz)
                col = hi_c if (is_act and len(words) > 1) else base_c
                cx = x + widths[i] / 2
                if stil == "karaoke":
                    kc = hi_c if i <= said or is_act else base_c
                    d.text((cx + size * 0.04, yc + size * 0.06), texts[i], font=ff, anchor="mm", fill=(0, 0, 0, 140),
                           stroke_width=stroke, stroke_fill=(0, 0, 0, 140))
                    d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=kc + (255,), stroke_width=stroke,
                           stroke_fill=(0, 0, 0, 255))
                elif stil == "hormozi":
                    hs = int(sz * (1.12 if is_act else 1.0))
                    d.text((cx, yc), texts[i], font=font(hs), anchor="mm", fill=(col if is_act else base_c) + (255,),
                           stroke_width=int(stroke * 1.6), stroke_fill=(0, 0, 0, 255))
                elif stil == "mrbeast":
                    d.text((cx + size * 0.06, yc + size * 0.09), texts[i], font=ff, anchor="mm", fill=(0, 0, 0, 200),
                           stroke_width=int(stroke * 2.2), stroke_fill=(0, 0, 0, 200))
                    d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=(hi_c if is_act and len(words) > 1 and hi_c != base_c
                                                                           else base_c) + (255,),
                           stroke_width=int(stroke * 2.2), stroke_fill=(0, 0, 0, 255))
                elif stil == "beyaz_kutu":
                    bw = d.textlength(texts[i], font=ff)
                    pad = size * 0.22
                    d.rounded_rectangle([cx - bw / 2 - pad, yc - sz * 0.66, cx + bw / 2 + pad, yc + sz * 0.66],
                                        radius=size * 0.18, fill=(255, 255, 255, 255))
                    d.text((cx, yc), texts[i], font=ff, anchor="mm",
                           fill=((hi_c if hi_c != (255, 255, 255) else (225, 48, 108)) if is_act and len(words) > 1
                                 else (15, 15, 20)) + (255,))
                elif stil == "golge":
                    o = max(3, size // 9)
                    d.text((cx + o, yc + o), texts[i], font=ff, anchor="mm", fill=(0, 0, 0, 230))
                    d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=col + (255,), stroke_width=max(1, stroke // 3),
                           stroke_fill=(0, 0, 0, 255))
                elif stil == "minimal":
                    d.text((cx + 1, yc + 2), texts[i], font=ff, anchor="mm", fill=(0, 0, 0, 120))
                    d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=base_c + (255,))
                elif stil == "kutu":
                    if is_act:
                        bw = d.textlength(texts[i], font=ff)
                        pad = size * 0.16
                        d.rounded_rectangle([cx - bw / 2 - pad, yc - sz * 0.62, cx + bw / 2 + pad, yc + sz * 0.62],
                                            radius=size * 0.22, fill=hi_c + (255,))
                        d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=(15, 15, 20, 255))
                    else:
                        d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=base_c + (255,),
                               stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
                elif stil == "neon":
                    gc = hi_c if base_c == (255, 255, 255) else base_c
                    tc = tuple(int(255 * 0.45 + v * 0.55) for v in hi_c) if is_act and len(words) > 1 else (255, 255, 255)
                    gd.text((cx, yc), texts[i], font=ff, anchor="mm", fill=gc + (255,), stroke_width=stroke * (3 if is_act else 2),
                            stroke_fill=gc + (255,))
                    d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=tc + (255,),
                           stroke_width=max(1, stroke // 2), stroke_fill=gc + (255,))
                elif stil == "sade":
                    d.text((cx + size * 0.03, yc + size * 0.05), texts[i], font=ff, anchor="mm", fill=(0, 0, 0, 170))
                    d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=col + (255,))
                else:
                    d.text((cx + size * 0.04, yc + size * 0.07), texts[i], font=ff, anchor="mm",
                           fill=(0, 0, 0, 150), stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
                    d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=col + (255,),
                           stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
                x += widths[i] + space
        if glow is not None:
            glow = glow.filter(ImageFilter.GaussianBlur(size * 0.18))
            glow.alpha_composite(glow)
            glow.alpha_composite(img)
            img = glow
        if emo:
            px = max(8, int(size * 1.25 * emo_scale))
            e = emoji_img(emo, px)
            img.alpha_composite(e, (int(W / 2 - e.width / 2), int(max(0, top - size * 0.15 - e.height))))
        return img

    def xform(img, kind, p):
        """Giriş / çıkış animasyonu: p 0 → 1 (1 = tam görünür)."""
        if kind == "yok" or p >= 0.999:
            return img
        p = max(0.0, p)
        ease = 1 - (1 - p) ** 3
        alpha, sc, dx, dy = 1.0, 1.0, 0.0, 0.0
        if kind == "solarak":
            alpha = p
        elif kind == "pop":
            sc, alpha = 0.4 + 0.75 * ease if p < 0.8 else 1.15 - 0.15 * (p - 0.8) / 0.2, min(1, p * 2.5)
        elif kind == "zipla":
            dy, alpha = -size * 0.9 * math.sin(p * math.pi) * (1 - p) * 1.6 + size * 0.6 * (1 - ease), min(1, p * 2)
        elif kind == "zoom":
            sc, alpha = 1.6 - 0.6 * ease, min(1, p * 1.6)
        elif kind == "kay_yukari":
            dy, alpha = size * 1.4 * (1 - ease), min(1, p * 1.8)
        elif kind == "kay_asagi":
            dy, alpha = -size * 1.4 * (1 - ease), min(1, p * 1.8)
        elif kind == "kay_sol":
            dx, alpha = -W * 0.35 * (1 - ease), min(1, p * 1.8)
        elif kind == "kay_sag":
            dx, alpha = W * 0.35 * (1 - ease), min(1, p * 1.8)
        out = Image.new("RGBA", img.size, (0, 0, 0, 0))
        src = img
        if abs(sc - 1) > 0.01:
            w2, h2 = max(1, int(img.width * sc)), max(1, int(img.height * sc))
            src = img.resize((w2, h2), Image.BILINEAR)
        ox = int((img.width - src.width) / 2 + dx)
        oy = int((img.height - src.height) / 2 + dy)
        out.alpha_composite(src.crop((max(0, -ox), max(0, -oy), src.width, src.height)), (max(0, ox), max(0, oy)))
        if alpha < 0.999:
            a = out.getchannel("A").point(lambda v: int(v * max(0.0, alpha)))
            out.putalpha(a)
        return out

    seq = []  # (dosya, süre)
    t = 0.0
    fdur = 1.0 / fps
    pops = [1.22, 1.1, 1.03]
    a_in, a_out = cfg.get("giris", "pop"), cfg.get("cikis", "yok")
    A = max(fdur * 2, float(cfg.get("anim_sure", 0.2)))

    def emit(img, s, e, ch):
        """Görüntüyü [s, e) boyunca göster; satırın başında / sonunda giriş-çıkış animasyonu karelerini üret."""
        nonlocal t
        ai, ao = ch.get("giris", a_in), ch.get("cikis", a_out)       # satıra özel animasyon varsa o
        while s < e - 1e-6:
            pin = (s - ch["bas"]) / A if ai != "yok" else 1.0
            pout = (ch["son"] - s) / A if ao != "yok" else 1.0
            if pin < 1 or pout < 1:
                fr = xform(img, ai, pin) if pin < 1 else img
                if pout < 1:
                    fr = xform(fr, ao, pout)
                d_ = min(fdur, e - s)
                seq.append((save(fr), d_))
                s += d_
                continue
            nxt = min(e, ch["son"] - A) if ao != "yok" else e      # çıkış animasyonuna kadar sabit görüntü
            if nxt <= s + 1e-6:
                nxt = min(e, s + fdur)
            seq.append((save(img), nxt - s))
            s = nxt
        t = e

    for ch in chunks:
        ws = ch["kelimeler"]
        if not ws or ch["bas"] >= total:
            continue
        if ch["bas"] > t + 0.001:
            seq.append((blank, ch["bas"] - t))
            t = ch["bas"]
        mode = cfg["mod"]
        emo = None
        if emoji_on:
            from . import cikartma
            emo = next((e for e in (cikartma.emoji_for(w["w"]) for w in ws) if e), None)
        events = ([(ch["bas"], ch["son"], None)] if mode == "cumle" else
                  [(max(w["bas"], ch["bas"]) if i else ch["bas"],
                    ws[i + 1]["bas"] if i + 1 < len(ws) else ch["son"], i) for i, w in enumerate(ws)])
        for (s, e, idx) in events:
            s, e = max(s, t), min(e, total)
            if e - s < 0.01:
                continue
            if mode == "kelime":
                show, act = [ws[idx]], 0
            elif mode == "birikerek":
                show, act = ws[:idx + 1], idx
            else:
                show, act = ws, idx
            said = act if stil == "karaoke" else -1
            pop_frames = pops if (mode != "cumle" and stil not in ("minimal",)) else []
            first = s == ch["bas"]
            if first and ch.get("giris", a_in) != "yok":
                pop_frames = []                       # satırın kendi giriş animasyonu var
            for k, sc in enumerate(pop_frames):
                if e - s > fdur * 1.5:
                    es = (0.4, 0.8, 1.1)[k] if first else 1.0
                    seq.append((save(draw(show, act, sc, emo, es, said) if mode != "cumle"
                                     else draw(show, None, 1.0, emo, es)), fdur))
                    s += fdur
            emit(draw(show, act if mode != "cumle" else None, 1.0, emo, 1.0, said), s, e, ch)
    if total > t:
        seq.append((blank, total - t))
    lst = tmp / "altyazi.ffconcat"
    lines = ["ffconcat version 1.0"]
    for name, dur in seq:
        lines += [f"file '{name}'", f"duration {max(dur, 0.001):.4f}"]
    lines.append(f"file '{seq[-1][0] if seq else blank}'")
    lst.write_text("\n".join(lines), encoding="utf-8")
    return lst, y0


def _even(x):
    return int(x) // 2 * 2

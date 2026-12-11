"""Otomatik altyazı: konuşmayı yazıya döker (faster-whisper) ve CapCut tarzı altyazı katmanı çizer."""
import json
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
    maxw = {"kelime": 1, "grup": 3, "cumle": 7}[mode]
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
    band_h = _even(size * 3.6)
    center = {"alt": 0.74, "orta": 0.5, "ust": 0.2}[cfg["konum"]]
    y0 = max(0, min(H - band_h, _even(H * center - band_h / 2)))
    base_c, hi_c = _color(cfg["renk"]), _color(cfg["vurgu"], (255, 221, 0))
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

    def draw(words, active, scale):
        img = Image.new("RGBA", (W, band_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        f = font(size)
        texts = [_upper_tr(w["w"]) if cfg["buyuk_harf"] else w["w"] for w in words]
        space = d.textlength(" ", font=f)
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
        lh = size * 1.18
        top = band_h / 2 - lh * len(lines) / 2
        stroke = max(2, size // 11)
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
                d.text((cx + size * 0.04, yc + size * 0.07), texts[i], font=ff, anchor="mm",
                       fill=(0, 0, 0, 150), stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
                d.text((cx, yc), texts[i], font=ff, anchor="mm", fill=col + (255,),
                       stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
                x += widths[i] + space
        return save(img)

    seq = []  # (dosya, süre)
    t = 0.0
    fdur = 1.0 / fps
    pops = [1.22, 1.1, 1.03]
    for ch in chunks:
        ws = ch["kelimeler"]
        if not ws or ch["bas"] >= total:
            continue
        if ch["bas"] > t + 0.001:
            seq.append((blank, ch["bas"] - t))
            t = ch["bas"]
        mode = cfg["mod"]
        events = ([(ch["bas"], ch["son"], None)] if mode == "cumle" else
                  [(max(w["bas"], ch["bas"]) if i else ch["bas"],
                    ws[i + 1]["bas"] if i + 1 < len(ws) else ch["son"], i) for i, w in enumerate(ws)])
        for (s, e, idx) in events:
            s, e = max(s, t), min(e, total)
            if e - s < 0.01:
                continue
            show = [ws[idx]] if mode == "kelime" else ws
            act = 0 if mode == "kelime" else idx
            pop_frames = pops if (mode != "cumle" or s == ch["bas"]) else []
            for sc in pop_frames:
                if e - s > fdur * 1.5:
                    seq.append((draw(show, act, sc) if mode != "cumle" else draw(show, None, 1.0), fdur))
                    s += fdur
            seq.append((draw(show, act, 1.0), e - s))
            t = e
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

"""Çıkartmalar (sticker): emoji fontuna ihtiyaç duymadan Pillow ile çizilen renkli şekiller.

Her çıkartma istenen boyutta saydam PNG olarak üretilir ve önbelleğe yazılır.
Altyazıdaki otomatik emojiler de buradan çizilir.
"""
import re
import hashlib
import math
from pathlib import Path

from .config import CACHE

SURUM = 1
DIR = CACHE / "cikartma" / f"v{SURUM}"
SS = 3                                       # kenar yumuşatma için büyük çizip küçültme

YELLOW, YEL_D = (255, 204, 51), (232, 150, 20)
RED, WHITE, BLACK = (236, 38, 64), (255, 255, 255), (25, 20, 30)
GREEN, BLUE, GOLD = (46, 204, 113), (40, 130, 255), (255, 196, 30)


def _font(sz):
    from PIL import ImageFont
    from .renderer import _find_font
    f = _find_font()
    try:
        return ImageFont.truetype(str(f), int(sz)) if f else ImageFont.load_default()
    except OSError:
        return ImageFont.load_default()


def _star_pts(cx, cy, r1, r2, n=5, rot=-90):
    pts = []
    for i in range(n * 2):
        r = r1 if i % 2 == 0 else r2
        a = math.radians(rot + i * 180 / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _heart_pts(cx, cy, s, n=120):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * s / 34, cy - y * s / 34 - s * 0.04))
    return pts


def _face(d, S, ring=True):
    m = S * 0.04
    d.ellipse([m, m, S - m, S - m], fill=YEL_D)
    d.ellipse([m * 1.6, m * 1.6, S - m * 2.2, S - m * 2.2], fill=YELLOW)
    d.ellipse([S * 0.22, S * 0.12, S * 0.45, S * 0.26], fill=(255, 230, 130))     # parlaklık


def _text_center(d, S, txt, sz, fill, stroke=0, stroke_fill=BLACK, cy=None):
    f = _font(sz)
    d.text((S / 2, cy if cy is not None else S / 2), txt, font=f, anchor="mm", fill=fill,
           stroke_width=int(stroke), stroke_fill=stroke_fill)


# ------------------------------------------------------------------ çizimler (S x S tuval, RGBA)
def _kalp(d, S, metin):
    d.polygon(_heart_pts(S / 2, S / 2, S * 0.98), fill=WHITE)
    d.polygon(_heart_pts(S / 2, S / 2, S * 0.86), fill=RED)
    d.ellipse([S * 0.24, S * 0.22, S * 0.38, S * 0.34], fill=(255, 140, 160))


def _yildiz(d, S, metin):
    d.polygon(_star_pts(S / 2, S * 0.53, S * 0.5, S * 0.22), fill=YEL_D)
    d.polygon(_star_pts(S / 2, S * 0.53, S * 0.43, S * 0.19), fill=GOLD)
    d.polygon(_star_pts(S * 0.5, S * 0.45, S * 0.14, S * 0.06), fill=(255, 240, 160))


def _ates(d, S, metin):
    def flame(cx, base, w, h, col):
        pts = []
        for i in range(61):
            t = i / 60 * math.pi * 2
            x = math.sin(t) * w * (0.55 + 0.45 * math.cos(t / 2) ** 2)
            y = -h * (0.5 - 0.5 * math.cos(t)) ** 0.9 * (1 if abs(math.sin(t)) < 0.98 else 1)
            pts.append((cx + x * (1 - 0.6 * (-y / h) ** 2), base + y * 0.98 + (w * 0.35 * math.cos(t) if y > -h * 0.3 else 0)))
        d.polygon(pts, fill=col)
    flame(S / 2, S * 0.96, S * 0.44, S * 0.92, (235, 60, 30))
    flame(S / 2, S * 0.96, S * 0.32, S * 0.66, (255, 140, 20))
    flame(S / 2, S * 0.96, S * 0.18, S * 0.38, (255, 220, 70))


def _ok(d, S, metin):
    def arrow(o, col):
        w = S * 0.24 + o
        pts = [(S / 2 - w / 2, S * 0.04 - o), (S / 2 + w / 2, S * 0.04 - o), (S / 2 + w / 2, S * 0.5),
               (S * 0.92 + o, S * 0.5), (S / 2, S * 0.97 + o), (S * 0.08 - o, S * 0.5), (S / 2 - w / 2, S * 0.5)]
        d.polygon(pts, fill=col)
    arrow(S * 0.04, WHITE)
    arrow(0, RED)


def _circle_icon(d, S, col, ring=WHITE):
    m = S * 0.03
    d.ellipse([m, m, S - m, S - m], fill=ring)
    d.ellipse([m * 3, m * 3, S - m * 3, S - m * 3], fill=col)


def _onay(d, S, metin):
    _circle_icon(d, S, GREEN)
    d.line([(S * 0.27, S * 0.52), (S * 0.44, S * 0.69), (S * 0.75, S * 0.34)], fill=WHITE, width=int(S * 0.1),
           joint="curve")


def _carpi(d, S, metin):
    _circle_icon(d, S, RED)
    w = int(S * 0.1)
    d.line([(S * 0.31, S * 0.31), (S * 0.69, S * 0.69)], fill=WHITE, width=w)
    d.line([(S * 0.69, S * 0.31), (S * 0.31, S * 0.69)], fill=WHITE, width=w)


def _unlem(d, S, metin):
    d.polygon([(S / 2, S * 0.04), (S * 0.98, S * 0.92), (S * 0.02, S * 0.92)], fill=BLACK)
    d.polygon([(S / 2, S * 0.13), (S * 0.89, S * 0.87), (S * 0.11, S * 0.87)], fill=GOLD)
    _text_center(d, S, "!", S * 0.55, BLACK, cy=S * 0.6)


def _soru(d, S, metin):
    _circle_icon(d, S, BLUE)
    _text_center(d, S, "?", S * 0.62, WHITE, cy=S * 0.52)


def _gulen(d, S, metin):
    _face(d, S)
    w = int(S * 0.05)
    for cx in (0.33, 0.67):                                # kapalı gülen gözler ^ ^
        d.line([(S * (cx - 0.1), S * 0.42), (S * cx, S * 0.33), (S * (cx + 0.1), S * 0.42)], fill=BLACK, width=w,
               joint="curve")
    d.chord([S * 0.2, S * 0.38, S * 0.8, S * 0.86], 0, 180, fill=(90, 20, 30))
    d.chord([S * 0.2, S * 0.38, S * 0.8, S * 0.86], 0, 180, outline=BLACK, width=int(S * 0.02))
    d.rectangle([S * 0.24, S * 0.62, S * 0.76, S * 0.67], fill=WHITE)
    d.ellipse([S * 0.38, S * 0.72, S * 0.62, S * 0.86], fill=(240, 90, 110))
    for sx in (1, -1):                                     # gözyaşları
        cx = S * (0.5 + sx * 0.42)
        d.ellipse([cx - S * 0.09, S * 0.4, cx + S * 0.09, S * 0.6], fill=(80, 180, 255))
        d.polygon([(cx - S * 0.085, S * 0.47), (cx + S * 0.085, S * 0.47), (cx + sx * S * 0.02, S * 0.33)],
                  fill=(80, 180, 255))


def _sasirmis(d, S, metin):
    _face(d, S)
    for cx in (0.34, 0.66):
        d.ellipse([S * (cx - 0.1), S * 0.26, S * (cx + 0.1), S * 0.48], fill=WHITE, outline=BLACK, width=int(S * 0.015))
        d.ellipse([S * (cx - 0.05), S * 0.33, S * (cx + 0.05), S * 0.45], fill=BLACK)
    d.ellipse([S * 0.38, S * 0.58, S * 0.62, S * 0.84], fill=(90, 20, 30), outline=BLACK, width=int(S * 0.02))


def _kalp_goz(d, S, metin):
    _face(d, S)
    for cx in (0.33, 0.67):
        d.polygon(_heart_pts(S * cx, S * 0.4, S * 0.26), fill=RED)
    d.chord([S * 0.25, S * 0.45, S * 0.75, S * 0.82], 0, 180, fill=(90, 20, 30))
    d.rectangle([S * 0.28, S * 0.635, S * 0.72, S * 0.68], fill=WHITE)


def _havali(d, S, metin):
    _face(d, S)
    d.rounded_rectangle([S * 0.14, S * 0.3, S * 0.47, S * 0.5], radius=S * 0.07, fill=BLACK)
    d.rounded_rectangle([S * 0.53, S * 0.3, S * 0.86, S * 0.5], radius=S * 0.07, fill=BLACK)
    d.rectangle([S * 0.44, S * 0.32, S * 0.56, S * 0.36], fill=BLACK)
    d.line([(S * 0.18, S * 0.35), (S * 0.3, S * 0.35)], fill=(120, 120, 140), width=int(S * 0.025))
    d.arc([S * 0.3, S * 0.48, S * 0.74, S * 0.76], 20, 150, fill=BLACK, width=int(S * 0.045))


def _uzgun(d, S, metin):
    _face(d, S)
    w = int(S * 0.04)
    for cx, s in ((0.34, 1), (0.66, -1)):
        d.line([(S * (cx - 0.1 * s), S * 0.33), (S * (cx + 0.08 * s), S * 0.26)], fill=BLACK, width=w)
        d.ellipse([S * (cx - 0.05), S * 0.38, S * (cx + 0.05), S * 0.5], fill=BLACK)
    d.arc([S * 0.3, S * 0.62, S * 0.7, S * 0.9], 200, 340, fill=BLACK, width=int(S * 0.045))
    d.ellipse([S * 0.25, S * 0.5, S * 0.35, S * 0.66], fill=(80, 180, 255))


def _yuz(d, S, metin):
    _text_center(d, S, "100", S * 0.52, RED, cy=S * 0.42)
    for y in (0.72, 0.84):
        d.line([(S * 0.12, S * y), (S * 0.88, S * (y - 0.04))], fill=RED, width=int(S * 0.06))


def _patlama(d, S, metin, col=GOLD, edge=RED, txt="WOW!"):
    d.polygon(_star_pts(S / 2, S / 2, S * 0.5, S * 0.36, n=12, rot=-75), fill=edge)
    d.polygon(_star_pts(S / 2, S / 2, S * 0.44, S * 0.31, n=12, rot=-75), fill=col)
    t = (metin or txt)[:10]
    _text_center(d, S, t, S * min(0.26, 1.15 / max(3, len(t))), WHITE if col == RED else RED, stroke=S * 0.02,
                 stroke_fill=WHITE if col != RED else (120, 10, 20))


def _yeni(d, S, metin):
    _patlama(d, S, metin, col=RED, edge=WHITE, txt="YENİ")


def _konusma(d, S, metin):
    d.polygon([(S * 0.2, S * 0.66), (S * 0.12, S * 0.95), (S * 0.42, S * 0.7)], fill=BLACK)
    d.rounded_rectangle([S * 0.02, S * 0.08, S * 0.98, S * 0.74], radius=S * 0.2, fill=BLACK)
    d.polygon([(S * 0.22, S * 0.64), (S * 0.15, S * 0.88), (S * 0.4, S * 0.66)], fill=WHITE)
    d.rounded_rectangle([S * 0.05, S * 0.11, S * 0.95, S * 0.71], radius=S * 0.18, fill=WHITE)
    t = (metin or "Merhaba!")[:24]
    _text_center(d, S, t, S * min(0.16, 1.6 / max(4, len(t))), BLACK, cy=S * 0.41)


def _daire(d, S, metin):
    w = int(S * 0.055)
    d.ellipse([w, w * 2, S - w, S - w * 2], outline=RED, width=w)


def _para(d, S, metin):
    _circle_icon(d, S, GOLD, ring=YEL_D)
    d.ellipse([S * 0.16, S * 0.16, S * 0.84, S * 0.84], outline=(255, 235, 150), width=int(S * 0.025))
    _text_center(d, S, "₺", S * 0.5, YEL_D, stroke=S * 0.012, stroke_fill=(150, 90, 0), cy=S * 0.5)


def _nota(d, S, metin):
    col = (140, 80, 255)
    d.ellipse([S * 0.08, S * 0.66, S * 0.38, S * 0.9], fill=col)
    d.ellipse([S * 0.56, S * 0.56, S * 0.86, S * 0.8], fill=col)
    d.rectangle([S * 0.31, S * 0.18, S * 0.37, S * 0.78], fill=col)
    d.rectangle([S * 0.79, S * 0.08, S * 0.85, S * 0.68], fill=col)
    d.polygon([(S * 0.31, S * 0.18), (S * 0.85, S * 0.08), (S * 0.85, S * 0.22), (S * 0.31, S * 0.32)], fill=col)


def _simsek(d, S, metin):
    def bolt(o, col):
        d.polygon([(S * 0.58 + o, S * 0.02 - o), (S * 0.18 - o, S * 0.56), (S * 0.46, S * 0.56), (S * 0.36 - o, S * 0.98 + o),
                   (S * 0.84 + o, S * 0.4), (S * 0.55, S * 0.4)], fill=col)
    bolt(S * 0.03, (230, 120, 0))
    bolt(0, (255, 215, 40))


def _begen(d, S, metin):
    _circle_icon(d, S, BLUE)
    d.rounded_rectangle([S * 0.24, S * 0.46, S * 0.36, S * 0.76], radius=S * 0.02, fill=WHITE)
    d.rounded_rectangle([S * 0.39, S * 0.44, S * 0.74, S * 0.76], radius=S * 0.07, fill=WHITE)
    d.polygon([(S * 0.39, S * 0.48), (S * 0.5, S * 0.22), (S * 0.6, S * 0.24), (S * 0.56, S * 0.46)], fill=WHITE)
    for y in (0.53, 0.61, 0.69):
        d.line([(S * 0.6, S * y), (S * 0.74, S * y)], fill=BLUE, width=int(S * 0.018))


def _bell(d, x, y, s, col):
    d.pieslice([x - s * 0.5, y - s * 0.55, x + s * 0.5, y + s * 0.45], 180, 360, fill=col)
    d.rectangle([x - s * 0.5, y - s * 0.06, x + s * 0.5, y + s * 0.3], fill=col)
    d.polygon([(x - s * 0.62, y + s * 0.38), (x + s * 0.62, y + s * 0.38), (x + s * 0.5, y + s * 0.22), (x - s * 0.5, y + s * 0.22)],
              fill=col)
    d.ellipse([x - s * 0.13, y + s * 0.38, x + s * 0.13, y + s * 0.6], fill=col)


def _abone(d, S, metin, done=False):
    h = S * 0.34
    top = (S - h) / 2
    d.rounded_rectangle([S * 0.01, top, S * 0.99, top + h], radius=h / 2, fill=(110, 110, 120) if done else (230, 20, 40))
    _bell(d, S * 0.16, top + h * 0.47, h * 0.46, WHITE)
    t = "ABONE OLUNDU" if done else "ABONE OL"
    sz = h * 0.42
    while sz > 6 and d.textlength(t, font=_font(sz)) > S * 0.64:
        sz *= 0.93
    d.text((S * 0.62, top + h / 2), t, font=_font(sz), anchor="mm", fill=WHITE)


def _abone_oldu(d, S, metin):
    _abone(d, S, metin, True)


CIKARTMALAR = {
    "kalp": ("❤ Kalp", _kalp), "yildiz": ("⭐ Yıldız", _yildiz), "ates": ("🔥 Ateş", _ates), "simsek": ("⚡ Şimşek", _simsek),
    "gulen": ("😂 Gülen", _gulen), "sasirmis": ("😮 Şaşkın", _sasirmis), "kalp_goz": ("😍 Aşık", _kalp_goz),
    "havali": ("😎 Havalı", _havali), "uzgun": ("😢 Üzgün", _uzgun), "begen": ("👍 Beğen", _begen),
    "onay": ("✅ Onay", _onay), "carpi": ("❌ Çarpı", _carpi), "unlem": ("⚠ Dikkat", _unlem), "soru": ("❓ Soru", _soru),
    "ok": ("⬇ Ok", _ok), "daire": ("⭕ Daire", _daire), "yuz": ("💯 100", _yuz), "para": ("💰 Para", _para),
    "nota": ("🎵 Nota", _nota), "wow": ("💥 WOW", _patlama), "yeni": ("🆕 Yeni", _yeni),
    "konusma": ("💬 Konuşma balonu", _konusma), "abone": ("🔔 Abone ol", _abone), "abone_oldu": ("Abone olundu", _abone_oldu),
}
METINLI = {"konusma", "wow", "yeni"}
ESANLAM = {
    "kalp": ("kalp", "ask", "sevgi"), "yildiz": ("yildiz",), "ates": ("ates", "alev", "yangin"), "simsek": ("simsek",),
    "gulen": ("gulen", "kahkaha", "komik surat", "gulme"), "sasirmis": ("sasir", "saskin", "sok surat"),
    "kalp_goz": ("asik", "kalp goz"), "havali": ("havali", "gozluklu", "cool"), "uzgun": ("uzgun", "aglayan"),
    "begen": ("begen", "like", "bas parmak"), "onay": ("onay", "tik isareti", "dogru isareti"),
    "carpi": ("carpi", "yanlis isareti"), "unlem": ("unlem", "dikkat isareti", "uyari"), "soru": ("soru isareti",),
    "ok": ("ok isareti", "ok koy", "ok ekle", "aşagi ok", "asagi ok", "oku "), "daire": ("daire", "yuvarlak", "cember"),
    "yuz": ("100", "yuz puan"), "para": ("para", "jeton", "altin"), "nota": ("nota",), "wow": ("wow", "patlama yazisi"),
    "yeni": ("yeni etiketi", "yeni rozeti"), "konusma": ("konusma balonu", "balon"), "abone": ("abone",),
}
# altyazıda otomatik emoji: kelime kökü -> çıkartma
EMOJI_KOK = {
    "gul": "gulen", "komik": "gulen", "haha": "gulen", "kahkaha": "gulen", "sev": "kalp", "ask": "kalp", "kalp": "kalp",
    "ates": "ates", "harika": "ates", "super": "ates", "muhtesem": "ates", "efsane": "ates", "para": "para",
    "zengin": "para", "lira": "para", "dolar": "para", "vay": "sasirmis", "inanilmaz": "sasirmis", "sok": "sasirmis",
    "wow": "sasirmis", "uzgun": "uzgun", "agla": "uzgun", "maalesef": "uzgun", "evet": "onay", "dogru": "onay",
    "tamam": "onay", "hayir": "carpi", "yanlis": "carpi", "dikkat": "unlem", "sakin": "unlem", "neden": "soru",
    "nasil": "soru", "niye": "soru", "muzik": "nota", "sarki": "nota", "yildiz": "yildiz", "enes": None,
    "hizli": "simsek", "guc": "simsek", "enerji": "simsek", "havali": "havali", "begen": "begen", "abone": "begen",
    "yuzde": "yuz", "mukemmel": "yuz", "guzel": "kalp_goz", "tatli": "kalp_goz", "bayil": "kalp_goz",
}


def _norm(t):
    from .local_ai import _norm as n
    return n(t)


def emoji_for(word):
    w = _norm(word).strip(".,!?;:'\"")
    if len(w) < 3:
        return None
    for k, v in EMOJI_KOK.items():
        if v and w.startswith(k):
            return v
    return None


def image(ad, px, metin=""):
    """Çıkartmanın PIL görüntüsü (genişlik px)."""
    from PIL import Image, ImageDraw
    fn = CIKARTMALAR[ad][1]
    S = int(px) * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    fn(ImageDraw.Draw(img), S, metin)
    if ad in ("abone", "abone_oldu"):
        bb = img.getbbox() or (0, 0, S, S)
        img = img.crop((0, bb[1] - SS * 2, S, bb[3] + SS * 2))
    out = img.resize((max(1, img.width // SS), max(1, img.height // SS)), Image.LANCZOS)
    return out


def png(ad, px, metin=""):
    """Önbellekteki PNG yolu (yoksa üretir)."""
    if ad not in CIKARTMALAR:
        raise KeyError(ad)
    px = int(max(16, min(1600, px)))
    h = hashlib.md5(f"{ad}|{px}|{metin}".encode()).hexdigest()[:10]
    p = DIR / f"{ad}_{px}_{h}.png"
    if not p.exists():
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp.png")
        image(ad, px, metin).save(tmp)
        tmp.replace(p)
    return p


def catalog():
    return [{"anahtar": k, "ad": v[0], "metinli": k in METINLI} for k, v in CIKARTMALAR.items() if k != "abone_oldu"]


# yazılmış emoji karakteri -> çıkartma ("ekrana 🔥 koy")
EMOJI_KARAKTER = {
    "❤": "kalp", "♥": "kalp", "💖": "kalp", "💕": "kalp", "⭐": "yildiz", "🌟": "yildiz", "✨": "yildiz", "🔥": "ates",
    "⚡": "simsek", "😂": "gulen", "🤣": "gulen", "😀": "gulen", "😃": "gulen", "😄": "gulen", "😁": "gulen", "😆": "gulen",
    "😮": "sasirmis", "😲": "sasirmis", "😱": "sasirmis", "😯": "sasirmis", "🤯": "sasirmis", "😍": "kalp_goz",
    "🥰": "kalp_goz", "😻": "kalp_goz", "😎": "havali", "😢": "uzgun", "😭": "uzgun", "😞": "uzgun", "☹": "uzgun",
    "👍": "begen", "✅": "onay", "✔": "onay", "❌": "carpi", "✖": "carpi", "⚠": "unlem", "❗": "unlem", "‼": "unlem",
    "❓": "soru", "❔": "soru", "⬇": "ok", "👇": "ok", "⭕": "daire", "💯": "yuz", "💰": "para", "💵": "para", "🤑": "para",
    "🎵": "nota", "🎶": "nota", "💥": "wow", "🆕": "yeni", "💬": "konusma", "🗨": "konusma", "🔔": "abone",
}


def emoji_kelime(raw):
    """Komuttaki emoji karakterlerini çıkartma adlarına çevirir: "ekrana 🔥 koy" -> "ekrana ateş emojisi koy".
    Tırnak içindeki yazılara ve yazı komutlarına dokunmaz (yazının içindeki emoji yazı olarak kalır)."""
    if not any(ch in raw for ch in EMOJI_KARAKTER) or re.search(r"[\"'“”‘’«»]", raw) or re.search(r"(?i)yaz[ıi]|metin|ba[şs]l[ıi]k", raw):
        return raw
    out = raw
    for ch, k in EMOJI_KARAKTER.items():
        if ch in out:
            out = out.replace(ch, f" {CIKARTMALAR[k][0].split(' ', 1)[1].lower()} emojisi ")
    return re.sub(r"\s+", " ", out.replace("\ufe0f", "")).replace("emojisi emoji", "emojisi").strip()


def find(t):
    for k, words in ESANLAM.items():
        if any(w in t for w in words):
            return k
    return None

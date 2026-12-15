"""Uygulama simgesi: 🦍 goril emojisi (Noto Color Emoji, Apache 2.0 lisanslı).

Üretir: studio/goril.ico (kurulum + masaüstü kısayolu + pencere), web/goril.png (arayüz logosu, sekme simgesi).
Kullanım: python3 tools/make_icon.py [icon.ico]   (yol verilirse ayrıca oraya da .ico yazar)
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"


def gorilla(size):
    f = ImageFont.truetype(FONT, 109)                 # renkli emoji yazı tipi yalnızca 109 px boyutunda çizer
    tile = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(tile).text((80, 80), "\U0001F98D", font=f, embedded_color=True, anchor="mm")
    tile = tile.crop(tile.getbbox())
    w, h = tile.size
    k = size * 0.96 / max(w, h)
    tile = tile.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(tile, ((size - tile.width) // 2, (size - tile.height) // 2), tile)
    return out


if __name__ == "__main__":
    big = gorilla(256)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    big.save(ROOT / "studio" / "goril.ico", sizes=sizes)
    gorilla(128).save(ROOT / "web" / "goril.png", optimize=True)
    if len(sys.argv) > 1:
        big.save(sys.argv[1], sizes=sizes)
    print("goril simgesi hazır")

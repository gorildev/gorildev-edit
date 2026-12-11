"""Uygulama simgesi (icon.ico) üretir."""
import sys
from PIL import Image, ImageDraw

def make(size):
    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=s // 5, fill=(15, 17, 21, 255))
    c, r = s / 2, s * 0.32
    d.polygon([(c, c - r), (c + r, c), (c, c + r), (c - r, c)], fill=(32, 213, 196, 255))
    r2 = r * 0.45
    d.polygon([(c, c - r2), (c + r2, c), (c, c + r2), (c - r2, c)], fill=(124, 92, 255, 255))
    return img.resize((size, size), Image.LANCZOS)

out = sys.argv[1] if len(sys.argv) > 1 else "icon.ico"
make(256).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(out)

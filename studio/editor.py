"""Video Düzenle modu: bir ya da birden fazla videoyu komutlarla / elle düzenler.

Bir düzenleme projesi klip listesinden (her klibin kendi kırpma, hız, geçiş ayarı) ve tüm videoya
uygulanan ayarlardan (format, renk, ses, müzik, yazı, altyazı, solma) oluşur. Orijinal dosyalara
dokunulmaz. Her değişiklik geçmişe yazılır, böylece geri/ileri alınabilir.
"""
import copy
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import media
from .config import DATA, FOLDERS, WORK, CACHE

PROJ_DIR = DATA / "duzenlemeler"
PREVIEW_DIR = WORK / ".onizleme"

CLIP_DEFAULT = {
    "yol": "",                                 # veri klasörüne göre göreli yol
    "kes": {"bas": 0.0, "son": 0.0},           # kaynakta tutulacak aralık (son 0 = sonuna kadar)
    "silinenler": [],                          # kaynak zamanında çıkarılacak aralıklar
    "hiz": 1.0,
    "ters": False,
    "sessiz": False,
    "gecis": "kesme",                          # bu klibe girerken kullanılan geçiş
    "gecis_suresi": 0.5,
}
DEFAULT = {
    "klipler": [],
    "dondur": 0,                               # 0 / 90 / 180 / 270 (saat yönünde)
    "aynala": False,
    "dikey_cevir": False,
    "yakinlastir": 1.0,
    "sabitle": False,
    "format": {"oran": "orijinal", "dolgu": "bulanik"},
    "renk": {"filtre": "yok", "parlaklik": 0.0, "kontrast": 1.0, "doygunluk": 1.0, "sicaklik": 6500,
             "vinyet": False, "keskinlik": 0.0},
    "ses": {"seviye": 1.0, "sessiz": False, "gurultu_azalt": False},
    "muzik": {"dosya": "", "seviye": 0.5},
    "yazilar": [],                             # çıktı zamanında: [{"metin","bas","son","konum","boyut","renk"}]
    "solma": {"giris": 0.0, "cikis": 0.0},
    "altyazi": {"aktif": False, "mod": "grup", "konum": "alt", "boyut": 78, "renk": "beyaz", "vurgu": "sari",
                "buyuk_harf": True, "dil": "tr"},
}
CLIP_KEYS = ("kes", "silinenler", "hiz", "ters")      # eski tek videolu projelerde üst düzeyde dururdu
ORANLAR = ["orijinal", "9:16", "16:9", "1:1", "4:5"]
DOLGULAR = ["bulanik", "siyah", "kirp"]
FILTRELER = ["yok", "siyah_beyaz", "sepya", "sinematik", "sicak", "soguk", "vintage", "canli", "soluk", "dram"]
GECISLER = ["kesme", "fade", "flash", "zoom", "kaydirma", "karartma", "glitch"]
XFADE = {"fade": "fade", "flash": "fadewhite", "zoom": "zoomin", "kaydirma": "smoothleft",
         "karartma": "fadeblack", "glitch": "pixelize"}
GECIS_AD = {"kesme": "Kesme", "fade": "Fade", "flash": "Flash", "zoom": "Zoom", "kaydirma": "Kaydırma",
            "karartma": "Karartma", "glitch": "Glitch"}
KONUMLAR = ["ust", "orta", "alt"]
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}


# ------------------------------------------------------------------ durum
def _clamp(v, lo, hi, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def _ranges(rs):
    out = []
    for r in rs or []:
        try:
            a, b = sorted((float(r[0]), float(r[1])))
            if b - a > 0.05:
                out.append([round(a, 3), round(b, 3)])
        except (TypeError, ValueError, IndexError):
            pass
    merged = []
    for a, b in sorted(out):           # üst üste binen aralıkları birleştir
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def normalize_clip(c):
    d = copy.deepcopy(CLIP_DEFAULT)
    if isinstance(c, str):
        c = {"yol": c}
    for k, v in (c or {}).items():
        if k == "kes" and isinstance(v, dict):
            d["kes"].update({kk: vv for kk, vv in v.items() if kk in d["kes"]})
        elif k in d:
            d[k] = v
    d["yol"] = str(d["yol"] or "").replace("\\", "/")
    d["kes"]["bas"] = round(_clamp(d["kes"]["bas"], 0, 1e6, 0), 3)
    d["kes"]["son"] = round(_clamp(d["kes"]["son"], 0, 1e6, 0), 3)
    d["silinenler"] = _ranges(d["silinenler"])
    d["hiz"] = round(_clamp(d["hiz"], 0.25, 4, 1), 3)
    d["ters"], d["sessiz"] = bool(d["ters"]), bool(d["sessiz"])
    d["gecis"] = d["gecis"] if d["gecis"] in GECISLER else "kesme"
    d["gecis_suresi"] = round(_clamp(d["gecis_suresi"], 0.1, 2, 0.5), 2)
    return d


def normalize(st, kaynak=None):
    st = copy.deepcopy(st or {})
    if "klipler" not in st:                    # eski (tek videolu) proje biçimi
        clip = {k: st.pop(k) for k in CLIP_KEYS if k in st}
        st["klipler"] = [{"yol": kaynak, **clip}] if kaynak else []
    d = copy.deepcopy(DEFAULT)
    for k, v in st.items():
        if k in d and isinstance(d[k], dict) and isinstance(v, dict):
            d[k].update({kk: vv for kk, vv in v.items() if kk in d[k]})
        elif k in d:
            d[k] = v
    d["klipler"] = [c for c in (normalize_clip(c) for c in (d["klipler"] or [])[:60]) if c["yol"]]
    d["dondur"] = int(round(_clamp(d["dondur"], -720, 720, 0) / 90)) * 90 % 360
    d["yakinlastir"] = round(_clamp(d["yakinlastir"], 1, 3, 1), 3)
    for k in ("aynala", "dikey_cevir", "sabitle"):
        d[k] = bool(d[k])
    f = d["format"]
    f["oran"] = f["oran"] if f["oran"] in ORANLAR else "orijinal"
    f["dolgu"] = f["dolgu"] if f["dolgu"] in DOLGULAR else "bulanik"
    r = d["renk"]
    r["filtre"] = r["filtre"] if r["filtre"] in FILTRELER else "yok"
    r["parlaklik"] = round(_clamp(r["parlaklik"], -0.5, 0.5, 0), 3)
    r["kontrast"] = round(_clamp(r["kontrast"], 0.3, 2.5, 1), 3)
    r["doygunluk"] = round(_clamp(r["doygunluk"], 0, 3, 1), 3)
    r["sicaklik"] = int(_clamp(r["sicaklik"], 2000, 12000, 6500))
    r["keskinlik"] = round(_clamp(r["keskinlik"], 0, 2, 0), 2)
    r["vinyet"] = bool(r["vinyet"])
    s = d["ses"]
    s["seviye"] = round(_clamp(s["seviye"], 0, 4, 1), 2)
    s["sessiz"], s["gurultu_azalt"] = bool(s["sessiz"]), bool(s["gurultu_azalt"])
    m = d["muzik"]
    m["dosya"] = str(m["dosya"] or "")
    m["seviye"] = round(_clamp(m["seviye"], 0, 2, 0.5), 2)
    yz = []
    for y in d["yazilar"] or []:
        if not isinstance(y, dict) or not str(y.get("metin", "")).strip():
            continue
        yz.append({"metin": str(y["metin"])[:200], "bas": round(_clamp(y.get("bas"), 0, 1e6, 0), 2),
                   "son": round(_clamp(y.get("son"), 0, 1e6, 0), 2),
                   "konum": y.get("konum") if y.get("konum") in KONUMLAR else "orta",
                   "boyut": int(_clamp(y.get("boyut"), 20, 220, 80)), "renk": str(y.get("renk") or "beyaz")})
    d["yazilar"] = yz
    d["solma"]["giris"] = round(_clamp(d["solma"]["giris"], 0, 5, 0), 2)
    d["solma"]["cikis"] = round(_clamp(d["solma"]["cikis"], 0, 5, 0), 2)
    a = d["altyazi"]
    a["aktif"], a["buyuk_harf"] = bool(a["aktif"]), bool(a["buyuk_harf"])
    a["mod"] = a["mod"] if a["mod"] in ("kelime", "grup", "cumle") else "grup"
    a["konum"] = a["konum"] if a["konum"] in KONUMLAR else "alt"
    a["dil"] = a["dil"] if a["dil"] in ("tr", "en", "otomatik") else "tr"
    a["boyut"] = int(_clamp(a["boyut"], 30, 160, 78))
    return d


def json_schema():
    """Claude'un döndüreceği durum için JSON şeması."""
    num, boolean, string = {"type": "number"}, {"type": "boolean"}, {"type": "string"}

    def obj(props):
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    clip = obj({"yol": string, "kes": obj({"bas": num, "son": num}),
                "silinenler": {"type": "array", "items": {"type": "array", "items": num}},
                "hiz": num, "ters": boolean, "sessiz": boolean,
                "gecis": {"type": "string", "enum": GECISLER}, "gecis_suresi": num})
    return obj({
        "klipler": {"type": "array", "items": clip},
        "dondur": {"type": "integer", "enum": [0, 90, 180, 270]},
        "aynala": boolean, "dikey_cevir": boolean, "yakinlastir": num, "sabitle": boolean,
        "format": obj({"oran": {"type": "string", "enum": ORANLAR}, "dolgu": {"type": "string", "enum": DOLGULAR}}),
        "renk": obj({"filtre": {"type": "string", "enum": FILTRELER}, "parlaklik": num, "kontrast": num,
                     "doygunluk": num, "sicaklik": {"type": "integer"}, "vinyet": boolean, "keskinlik": num}),
        "ses": obj({"seviye": num, "sessiz": boolean, "gurultu_azalt": boolean}),
        "muzik": obj({"dosya": string, "seviye": num}),
        "yazilar": {"type": "array", "items": obj({"metin": string, "bas": num, "son": num,
                                                   "konum": {"type": "string", "enum": KONUMLAR},
                                                   "boyut": {"type": "integer"}, "renk": string})},
        "solma": obj({"giris": num, "cikis": num}),
        "altyazi": obj({"aktif": boolean, "mod": {"type": "string", "enum": ["kelime", "grup", "cumle"]},
                        "konum": {"type": "string", "enum": KONUMLAR}, "boyut": {"type": "integer"},
                        "renk": string, "vurgu": string, "buyuk_harf": boolean,
                        "dil": {"type": "string", "enum": ["tr", "en", "otomatik"]}}),
    })


# ------------------------------------------------------------------ proje dosyaları
def _pid(rel):
    return hashlib.md5(rel.encode("utf-8")).hexdigest()[:16]


def _path(rel):
    return PROJ_DIR / f"{_pid(rel)}.json"


def load(rel):
    p = _path(rel)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            d["durum"] = normalize(d.get("durum"), rel)
            for h in d.get("geri", []) + d.get("ileri", []):
                h["durum"] = normalize(h["durum"], rel)
            return d
        except Exception:
            pass
    return {"kaynak": rel, "durum": normalize({"klipler": [rel]}), "geri": [], "ileri": []}


def _write(d):
    PROJ_DIR.mkdir(parents=True, exist_ok=True)
    _path(d["kaynak"]).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def save(rel, new_state, label="Elle ayar"):
    d = load(rel)
    new_state = normalize(new_state, rel)
    if new_state == d["durum"]:
        return d
    now = time.time()
    g = d["geri"]
    # art arda gelen elle ayarları (kaydırıcı sürükleme) tek adımda birleştir
    if not (g and label == "Elle ayar" and g[-1]["etiket"] == label and now - g[-1]["zaman"] < 4):
        g.append({"durum": d["durum"], "etiket": label, "zaman": now})
    else:
        g[-1]["zaman"] = now
    d["geri"] = g[-60:]
    d["ileri"] = []
    d["durum"] = new_state
    _write(d)
    return d


def undo(rel, redo=False):
    d = load(rel)
    src, dst = (d["ileri"], d["geri"]) if redo else (d["geri"], d["ileri"])
    if not src:
        return d, None
    step = src.pop()
    dst.append({"durum": d["durum"], "etiket": step["etiket"], "zaman": time.time()})
    d["durum"] = normalize(step["durum"], rel)
    _write(d)
    return d, step["etiket"]


# ------------------------------------------------------------------ zaman hesapları
def clip_path(c):
    return DATA / c["yol"]


def clip_infos(st):
    """Her klibin kaynak bilgisi (süre, boyut...). Dosya yoksa süre 0."""
    out = []
    for c in st["klipler"]:
        p = clip_path(c)
        out.append(media.probe(p) if p.exists() else {"duration": 0.0, "width": 0, "height": 0, "fps": 30.0,
                                                      "has_audio": False, "has_video": False, "yok": True})
    return out


def keep_segments(c, duration):
    """Bir klipte tutulan kaynak aralıkları."""
    a = min(c["kes"]["bas"], max(0.0, duration - 0.1))
    b = c["kes"]["son"] if c["kes"]["son"] > a else duration
    b = min(b, duration) if duration else b
    segs = [[a, b]]
    for x, y in c["silinenler"]:
        nxt = []
        for s, e in segs:
            if y <= s or x >= e:
                nxt.append([s, e])
                continue
            if x > s:
                nxt.append([s, x])
            if y < e:
                nxt.append([y, e])
        segs = nxt
    return [[round(s, 3), round(e, 3)] for s, e in segs if e - s >= 0.05]


def clip_length(c, duration):
    return sum(e - s for s, e in keep_segments(c, duration)) / c["hiz"]


def layout(st, durs):
    """Kliplerin çıktıdaki yerleşimi: [{"bas", "uzunluk", "gecis", "gecis_suresi"}] ve toplam süre."""
    out, t = [], 0.0
    prevL = None
    for i, c in enumerate(st["klipler"]):
        L = clip_length(c, durs[i])
        td = 0.0
        if i and c["gecis"] != "kesme" and prevL:
            td = min(c["gecis_suresi"], 0.45 * min(prevL, L))
            if td < 0.05:
                td = 0.0
        start = max(0.0, t - td)
        out.append({"bas": round(start, 3), "uzunluk": round(L, 3), "gecis": c["gecis"] if td else "kesme",
                    "gecis_suresi": round(td, 3)})
        t = start + L
        prevL = L
    return out, round(t, 3)


def output_duration(st, durs):
    return layout(st, durs)[1]


def map_time(c, duration, t):
    """Klip kaynağındaki zamanı klibin kendi çıktısındaki zamana çevirir (çıkarıldıysa None)."""
    off = 0.0
    for s, e in keep_segments(c, duration):
        if s <= t < e:
            out = (off + t - s) / c["hiz"]
            return clip_length(c, duration) - out if c["ters"] else out
        off += e - s
    return None


# ------------------------------------------------------------------ özet
def _t(x):
    x = float(x)
    return f"{int(x // 60)}:{x % 60:04.1f}" if x >= 60 else f"{x:.1f} sn"


FILTRE_AD = {"siyah_beyaz": "Siyah-beyaz", "sepya": "Sepya", "sinematik": "Sinematik", "sicak": "Sıcak",
             "soguk": "Soğuk", "vintage": "Vintage", "canli": "Canlı", "soluk": "Soluk", "dram": "Dramatik"}


def summary(st):
    """Arayüzdeki 'Yapılanlar' listesi: [{"anahtar", "metin"}]. Anahtar o değişikliği geri almak için."""
    out = []
    many = len(st["klipler"]) > 1
    for i, c in enumerate(st["klipler"]):
        pre = f"{i + 1}. klip: " if many else ""
        k = c["kes"]
        if k["bas"] > 0 or k["son"] > 0:
            out.append({"anahtar": f"k{i}.kes", "metin": f"✂ {pre}Kırp {_t(k['bas'])} → {_t(k['son']) if k['son'] else 'son'}"})
        for j, (a, b) in enumerate(c["silinenler"]):
            out.append({"anahtar": f"k{i}.sil:{j}", "metin": f"🗑 {pre}Çıkarıldı {_t(a)} – {_t(b)}"})
        if c["hiz"] != 1:
            out.append({"anahtar": f"k{i}.hiz", "metin": f"⏩ {pre}Hız ×{c['hiz']:g}"})
        if c["ters"]:
            out.append({"anahtar": f"k{i}.ters", "metin": f"⏪ {pre}Tersten"})
        if c["sessiz"]:
            out.append({"anahtar": f"k{i}.sessiz", "metin": f"🔇 {pre}Sesi kapalı"})
        if i and c["gecis"] != "kesme":
            out.append({"anahtar": f"k{i}.gecis", "metin": f"✦ {i}→{i + 1} geçiş: {GECIS_AD[c['gecis']]} ({c['gecis_suresi']:g} sn)"})
    if st["dondur"]:
        out.append({"anahtar": "dondur", "metin": f"⟳ Döndür {st['dondur']}°"})
    if st["aynala"]:
        out.append({"anahtar": "aynala", "metin": "⇋ Aynala"})
    if st["dikey_cevir"]:
        out.append({"anahtar": "dikey_cevir", "metin": "⇅ Baş aşağı"})
    if st["yakinlastir"] > 1:
        out.append({"anahtar": "yakinlastir", "metin": f"🔍 Yakınlaştır ×{st['yakinlastir']:g}"})
    if st["sabitle"]:
        out.append({"anahtar": "sabitle", "metin": "🎯 Sabitleme"})
    if st["format"]["oran"] != "orijinal":
        dl = {"bulanik": "bulanık arka plan", "siyah": "siyah kenar", "kirp": "kırparak"}[st["format"]["dolgu"]]
        out.append({"anahtar": "format", "metin": f"▭ Format {st['format']['oran']} ({dl})"})
    r = st["renk"]
    if r["filtre"] != "yok":
        out.append({"anahtar": "renk.filtre", "metin": f"🎨 Filtre: {FILTRE_AD[r['filtre']]}"})
    adj = []
    if r["parlaklik"]:
        adj.append(f"parlaklık {r['parlaklik']:+.2f}")
    if r["kontrast"] != 1:
        adj.append(f"kontrast ×{r['kontrast']:g}")
    if r["doygunluk"] != 1:
        adj.append(f"doygunluk ×{r['doygunluk']:g}")
    if r["sicaklik"] != 6500:
        adj.append("sıcak ton" if r["sicaklik"] < 6500 else "soğuk ton")
    if r["keskinlik"]:
        adj.append("keskin")
    if r["vinyet"]:
        adj.append("vinyet")
    if adj:
        out.append({"anahtar": "renk.ayar", "metin": "🎨 " + ", ".join(adj)})
    s = st["ses"]
    if s["sessiz"]:
        out.append({"anahtar": "ses", "metin": "🔇 Orijinal ses kapalı"})
    elif s["seviye"] != 1:
        out.append({"anahtar": "ses", "metin": f"🔊 Ses %{round(s['seviye'] * 100)}"})
    if s["gurultu_azalt"]:
        out.append({"anahtar": "gurultu", "metin": "🎧 Gürültü azaltma"})
    if st["muzik"]["dosya"]:
        out.append({"anahtar": "muzik", "metin": f"🎵 Müzik: {Path(st['muzik']['dosya']).name} (%{round(st['muzik']['seviye'] * 100)})"})
    for i, y in enumerate(st["yazilar"]):
        zaman = f"{_t(y['bas'])}–{_t(y['son']) if y['son'] else 'son'}"
        out.append({"anahtar": f"yazi:{i}", "metin": f"🅣 \"{y['metin'][:24]}\" ({zaman})"})
    if st["solma"]["giris"] or st["solma"]["cikis"]:
        out.append({"anahtar": "solma", "metin": f"◐ Solma: giriş {st['solma']['giris']:g} sn, çıkış {st['solma']['cikis']:g} sn"})
    if st["altyazi"]["aktif"]:
        out.append({"anahtar": "altyazi", "metin": "💬 Otomatik altyazı"})
    return out


def reset_key(st, key):
    st = copy.deepcopy(st)
    D, C = DEFAULT, CLIP_DEFAULT
    m = re.match(r"k(\d+)\.(\w+)(?::(\d+))?$", key)
    if m:
        i, field, j = int(m[1]), m[2], m[3]
        if i >= len(st["klipler"]):
            return st
        c = st["klipler"][i]
        if field == "sil" and j is not None:
            c["silinenler"] = [r for n, r in enumerate(c["silinenler"]) if n != int(j)]
        elif field in C and field != "yol":
            c[field] = copy.deepcopy(C[field])
        return st
    if key.startswith("yazi:"):
        i = int(key[5:])
        st["yazilar"] = [y for j, y in enumerate(st["yazilar"]) if j != i]
    elif key == "renk.filtre":
        st["renk"]["filtre"] = "yok"
    elif key == "renk.ayar":
        st["renk"] = {**copy.deepcopy(D["renk"]), "filtre": st["renk"]["filtre"]}
    elif key == "ses":
        st["ses"].update({"seviye": 1.0, "sessiz": False})
    elif key == "gurultu":
        st["ses"]["gurultu_azalt"] = False
    elif key == "altyazi":
        st["altyazi"]["aktif"] = False
    elif key in D and key != "klipler":
        st[key] = copy.deepcopy(D[key])
    return st


# ------------------------------------------------------------------ render
def _even(x):
    return max(2, int(round(x)) // 2 * 2)


def _esc(path):
    p = str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    return f"'{p}'"


def _atempo(speed):
    parts, s = [], speed
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


def _color_hex(name):
    from .captions import _color
    r, g, b = _color(name)
    return f"0x{r:02X}{g:02X}{b:02X}"


def _color_filters(r):
    f = []
    p = r["filtre"]
    if p == "siyah_beyaz":
        f += ["hue=s=0", "eq=contrast=1.12"]
    elif p == "sepya":
        f += ["colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131"]
    elif p == "sinematik":
        f += ["eq=contrast=1.08:saturation=0.9", "colorbalance=rs=-0.06:bs=0.08:rh=0.07:bh=-0.05"]
    elif p == "sicak":
        f += ["colortemperature=temperature=4600", "eq=saturation=1.1"]
    elif p == "soguk":
        f += ["colortemperature=temperature=9500", "eq=saturation=0.95"]
    elif p == "vintage":
        f += ["curves=preset=vintage", "eq=saturation=0.85"]
    elif p == "canli":
        f += ["eq=saturation=1.45:contrast=1.08"]
    elif p == "soluk":
        f += ["curves=all='0/0.08 1/0.94'", "eq=saturation=0.7"]
    elif p == "dram":
        f += ["eq=contrast=1.3:saturation=0.75:brightness=-0.03"]
    if r["parlaklik"] or r["kontrast"] != 1 or r["doygunluk"] != 1:
        f.append(f"eq=brightness={r['parlaklik']:.3f}:contrast={r['kontrast']:.3f}:saturation={r['doygunluk']:.3f}")
    if r["sicaklik"] != 6500:
        f.append(f"colortemperature=temperature={r['sicaklik']}")
    if r["keskinlik"]:
        f.append(f"unsharp=5:5:{r['keskinlik']:.2f}")
    if r["vinyet"]:
        f.append("vignette=angle=PI/4.5")
    return f



def _run_progress(args, total, progress, lo, hi, label):
    cmd = [media.ffmpeg_bin(), "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats",
           *[str(a) for a in args]]
    errf = tempfile.TemporaryFile()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errf, creationflags=media._NOWIN)
    for line in p.stdout:
        m = re.match(rb"out_time_(?:us|ms)=(\d+)", line)
        if m and total > 0:
            t = int(m[1]) / 1e6
            progress(lo + (hi - lo) * min(1.0, t / total), f"{label} %{min(100, round(100 * t / total))}")
    p.wait()
    if p.returncode != 0:
        errf.seek(0)
        err = errf.read().decode("utf-8", "replace")[-2500:]
        raise RuntimeError(f"FFmpeg hatası:\n{err}")


def _font():
    from .renderer import _find_font
    return _find_font()




def output_size(st, infos, preview):
    first = next((i for i in infos if i.get("has_video")), {})
    w, h = first.get("width") or 1280, first.get("height") or 720
    if st["dondur"] in (90, 270):
        w, h = h, w
    if st["format"]["oran"] in SIZES:
        W, H = SIZES[st["format"]["oran"]]
        # kaynaktan büyütme yapma (720p videoyu 1080p'ye şişirme)
        sc = min(1.0, max(w, h) / max(W, H)) if max(w, h) >= 720 else 720 / max(W, H)
        W, H = W * sc, H * sc
    else:
        sc = min(1.0, 1920 / max(w, h))
        W, H = w * sc, h * sc
    f = 0.5 if preview else 1.0
    return _even(W * f), _even(H * f)


def _font():
    from .renderer import _find_font
    return _find_font()


def _fit(src, dst, W, H, dolgu, tag):
    """Klibi çıktı boyutuna oturtur (farklı oranlı klipler de aynı boyuta gelir)."""
    if dolgu == "kirp":
        return [f"{src}scale={W}:{H}:force_original_aspect_ratio=increase:flags=bicubic,crop={W}:{H},setsar=1{dst}"]
    if dolgu == "siyah":
        return [f"{src}scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1{dst}"]
    w4, h4 = _even(W / 4), _even(H / 4)
    return [f"{src}split[bg0{tag}][fg0{tag}]",
            f"[bg0{tag}]scale={w4}:{h4}:force_original_aspect_ratio=increase,crop={w4}:{h4},boxblur=10:2,"
            f"scale={W}:{H},eq=brightness=-0.06[bg{tag}]",
            f"[fg0{tag}]scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg{tag}]",
            f"[bg{tag}][fg{tag}]overlay=(W-w)/2:(H-h)/2,setsar=1{dst}"]


def build_args(st, infos, preview, tmp, music=None, cap=None):
    """FFmpeg argümanlarını ve filtre grafiğini üretir. Dönüş: (args, grafik, toplam, W, H, fps)."""
    clips = st["klipler"]
    if not clips:
        raise RuntimeError("Projede hiç klip yok. Soldan bir video ekle.")
    durs = [i["duration"] for i in infos]
    for i, (c, inf) in enumerate(zip(clips, infos)):
        if inf.get("yok") or not inf.get("has_video"):
            raise RuntimeError(f"{i + 1}. klip ({Path(c['yol']).name}) bulunamadı ya da görüntüsü yok. Klibi projeden çıkar.")
        if not keep_segments(c, durs[i]):
            raise RuntimeError(f"{i + 1}. klipte ({Path(c['yol']).name}) hiçbir şey kalmıyor, tamamı kesilmiş.")
    fps = min(60.0, max((i.get("fps") or 30.0) for i in infos))
    fps = 30.0 if fps < 10 else fps
    W, H = output_size(st, infos, preview)
    lay, total = layout(st, durs)
    # tek klip + orijinal oran: kenar gerekmez; farklı oranlı klipler için seçili dolgu kullanılır
    dolgu = st["format"]["dolgu"] if st["format"]["oran"] != "orijinal" or len(clips) > 1 else "kirp"
    args, g = [], []
    idx = 0
    for ci, c in enumerate(clips):
        src, inf = clip_path(c), infos[ci]
        segs = keep_segments(c, durs[ci])
        labels = []
        for j, (s, e) in enumerate(segs):
            L = e - s
            args += ["-ss", f"{s:.3f}", "-t", f"{L:.3f}", "-i", src]
            g.append(f"[{idx}:v]settb=AVTB,setpts=PTS-STARTPTS,fps={fps:.3f},setsar=1,format=yuv420p[c{ci}v{j}]")
            if inf["has_audio"]:
                g.append(f"[{idx}:a]asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                         f"apad,atrim=0:{L:.3f}[c{ci}a{j}]")
            else:
                g.append(f"anullsrc=r=44100:cl=stereo,atrim=0:{L:.3f},aformat=sample_fmts=fltp[c{ci}a{j}]")
            labels.append(f"[c{ci}v{j}][c{ci}a{j}]")
            idx += 1
        if len(segs) > 1:
            g.append("".join(labels) + f"concat=n={len(segs)}:v=1:a=1[c{ci}vc][c{ci}ac]")
        else:
            g.append(f"[c{ci}v0]null[c{ci}vc]")
            g.append(f"[c{ci}a0]anull[c{ci}ac]")
        vf = []
        if c["hiz"] != 1:
            vf += [f"setpts=PTS/{c['hiz']:.4f}", f"fps={fps:.3f}"]
        if c["ters"]:
            vf.append("reverse")
        if st["sabitle"]:
            vf.append("deshake")
        vf += {90: ["transpose=1"], 180: ["hflip", "vflip"], 270: ["transpose=2"]}.get(st["dondur"], [])
        if st["aynala"]:
            vf.append("hflip")
        if st["dikey_cevir"]:
            vf.append("vflip")
        z = st["yakinlastir"]
        if z > 1:
            vf.append(f"crop=trunc(iw/{z:.3f}/2)*2:trunc(ih/{z:.3f}/2)*2")
        g.append(f"[c{ci}vc]{','.join(vf) if vf else 'null'}[c{ci}vx]")
        g += _fit(f"[c{ci}vx]", f"[c{ci}vf]", W, H, dolgu, f"c{ci}")
        g.append(f"[c{ci}vf]fps={fps:.3f},settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[cv{ci}]")
        af = []
        if c["hiz"] != 1:
            af.append(_atempo(c["hiz"]))
        if c["ters"]:
            af.append("areverse")
        if c["sessiz"]:
            af.append("volume=0")
        af += ["aresample=44100", "aformat=sample_fmts=fltp:channel_layouts=stereo", "asetpts=PTS-STARTPTS"]
        g.append(f"[c{ci}ac]{','.join(af)}[ca{ci}]")

    # --- klipleri birleştir (geçişlerle)
    v, a = "[cv0]", "[ca0]"
    cur = lay[0]["uzunluk"]
    for i in range(1, len(clips)):
        td = lay[i]["gecis_suresi"]
        if td <= 0:
            g.append(f"{v}{a}[cv{i}][ca{i}]concat=n=2:v=1:a=1[jv{i}][ja{i}]")
            g.append(f"[jv{i}]settb=AVTB[jv{i}b]")
            v, a = f"[jv{i}b]", f"[ja{i}]"
        else:
            off = max(0.0, cur - td)
            g.append(f"{v}[cv{i}]xfade=transition={XFADE[lay[i]['gecis']]}:duration={td:.3f}:offset={off:.3f}[jv{i}]")
            g.append(f"{a}[ca{i}]acrossfade=d={td:.3f}[ja{i}]")
            v, a = f"[jv{i}]", f"[ja{i}]"
        cur = lay[i]["bas"] + lay[i]["uzunluk"]

    # --- tüm videoya uygulanan görüntü ayarları
    cf = _color_filters(st["renk"])
    g.append(f"{v}{','.join(cf) if cf else 'null'}[vcol]")
    v = "[vcol]"
    if cap:
        cidx, y0 = cap
        g.append(f"[{cidx}:v]format=rgba,setpts=PTS-STARTPTS,settb=AVTB[capv]")
        g.append(f"{v}[capv]overlay=x=0:y={y0}:eof_action=pass:format=auto[vcap]")
        v = "[vcap]"
    post = []
    font = _font()
    for i, y in enumerate(st["yazilar"]):
        if not font:
            break
        tf = Path(tmp) / f"yazi_{i}.txt"
        tf.write_text(y["metin"], encoding="utf-8")
        size = max(12, int(y["boyut"] * min(W, H) / 1080))
        ypos = {"ust": "h*0.10", "orta": "(h-text_h)/2", "alt": "h*0.84-text_h"}[y["konum"]]
        b, e = y["bas"], (y["son"] if y["son"] > y["bas"] else total + 1)
        post.append(f"drawtext=fontfile={_esc(font)}:textfile={_esc(tf)}:fontsize={size}:fontcolor={_color_hex(y['renk'])}"
                    f":borderw={max(2, size // 14)}:bordercolor=black@0.85:x=(w-text_w)/2:y={ypos}"
                    f":enable='between(t,{b:.3f},{e:.3f})':alpha='min(1,(t-{b:.3f})/0.25)'")
    fi, fo = st["solma"]["giris"], st["solma"]["cikis"]
    if fi > 0:
        post.append(f"fade=t=in:st=0:d={min(fi, total / 2):.3f}")
    if fo > 0:
        d = min(fo, total / 2)
        post.append(f"fade=t=out:st={max(0, total - d):.3f}:d={d:.3f}")
    post.append("format=yuv420p")
    g.append(f"{v}{','.join(post)}[vout]")

    # --- ses
    af = []
    if st["ses"]["gurultu_azalt"]:
        af.append("afftdn=nf=-25")
    lv = 0.0 if st["ses"]["sessiz"] else st["ses"]["seviye"]
    af.append(f"volume={lv:.3f}")
    g.append(f"{a}{','.join(af)}[ao]")
    a = "[ao]"
    if music:
        mi = idx + (1 if cap else 0)
        g.append(f"[{mi}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,aresample=44100,"
                 f"aformat=sample_fmts=fltp:channel_layouts=stereo,volume={st['muzik']['seviye']:.3f}"
                 f",afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[mus]")
        g.append(f"{a}[mus]amix=inputs=2:duration=first:normalize=0[am]")
        a = "[am]"
    afade = []
    if fi > 0:
        afade.append(f"afade=t=in:st=0:d={min(fi, total / 2):.3f}")
    if fo > 0:
        d = min(fo, total / 2)
        afade.append(f"afade=t=out:st={max(0, total - d):.3f}:d={d:.3f}")
    g.append(f"{a}{','.join(afade) if afade else 'anull'}[aout]")
    return args, ";\n".join(g), total, W, H, fps, idx


def _captions(st, infos, W, H, fps, total, tmp, log):
    from . import captions
    cfg = st["altyazi"]
    durs = [i["duration"] for i in infos]
    lay, _ = layout(st, durs)
    out = []
    cache = {}
    for ci, c in enumerate(st["klipler"]):
        p = clip_path(c)
        if str(p) not in cache:
            cache[str(p)] = captions.transcribe(p, cfg["dil"], log) if infos[ci]["has_audio"] and not c["sessiz"] else []
        O, L = lay[ci]["bas"], lay[ci]["uzunluk"]
        for w in cache[str(p)]:
            s = map_time(c, durs[ci], w["s"])
            e = map_time(c, durs[ci], max(w["s"], w["e"] - 0.01))
            if s is None:
                continue
            if e is None or (not c["ters"] and e < s):
                e = s + 0.3
            s, e = sorted((s, e))
            s, e = O + s, O + min(e, L)
            out.append({"w": w["w"], "bas": round(s, 3), "son": round(max(e, s + 0.12), 3)})
    if not out:
        return None, None
    out.sort(key=lambda x: x["bas"])
    for i in range(len(out) - 1):
        out[i]["son"] = min(out[i]["son"], out[i + 1]["bas"])
    chunks = captions.chunk(out, cfg["mod"])
    return captions.render_overlay(chunks, {"altyazi": cfg}, W, H, fps, total, tmp, _font())


def _safe_stem(t):
    t = t.lower().translate(str.maketrans("çğıöşüâîû ", "cgiosuaiu_"))
    return "".join(ch for ch in t if ch.isalnum() or ch in "_-")[:40] or "video"


def render(st, preview=False, progress=lambda p, m: None, log=print):
    st = normalize(st)
    infos = clip_infos(st)
    tmp = tempfile.mkdtemp(prefix="duzenle_", dir=CACHE)
    try:
        progress(3, "Hazırlanıyor")
        if not st["klipler"]:
            raise RuntimeError("Projede hiç klip yok. Soldan bir video ekle.")
        W, H = output_size(st, infos, preview)
        fps = min(60.0, max((i.get("fps") or 30.0) for i in infos))
        total = output_duration(st, [i["duration"] for i in infos])
        n_inputs = sum(len(keep_segments(c, infos[i]["duration"])) for i, c in enumerate(st["klipler"]))
        cap, cap_args = None, []
        if st["altyazi"]["aktif"]:
            progress(5, "Altyazı için konuşma yazıya dökülüyor...")
            lst, y0 = _captions(st, infos, W, H, fps, total, tmp, log)
            if lst:
                cap = (n_inputs, y0)
                cap_args = ["-f", "concat", "-safe", "0", "-i", lst]
            else:
                log("Videoda konuşma bulunamadı, altyazı eklenmedi.")
        music = None
        if st["muzik"]["dosya"]:
            mp = Path(st["muzik"]["dosya"])
            if not mp.is_absolute():
                mp = DATA / mp
            if mp.exists():
                music = mp
            else:
                log(f"Müzik dosyası bulunamadı: {mp.name}")
        args, graph, total, W, H, fps, _ = build_args(st, infos, preview, tmp, music, cap)
        args += cap_args
        if music:
            args += ["-stream_loop", "-1", "-i", music]
        gfile = Path(tmp) / "graph.txt"
        gfile.write_text(graph, encoding="utf-8")
        stem = _safe_stem(Path(st["klipler"][0]["yol"]).stem)
        if preview:
            PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
            for old in PREVIEW_DIR.glob("*.mp4"):
                old.unlink(missing_ok=True)
            out = PREVIEW_DIR / f"onizleme_{time.strftime('%H%M%S')}.mp4"
        else:
            extra = f"_{len(st['klipler'])}klip" if len(st["klipler"]) > 1 else ""
            out = FOLDERS["cikti"] / f"{stem}{extra}_duzenlendi_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
        args += [media.filter_script_option(), gfile, "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
                 "-c:v", "libx264", "-preset", "ultrafast" if preview else "medium",
                 "-crf", "27" if preview else "18", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
        try:
            _run_progress(args, total, progress, 10, 99, "Önizleme hazırlanıyor" if preview else "Video kaydediliyor")
        except Exception:
            out.unlink(missing_ok=True)
            raise
        progress(100, f"Bitti: {out.name}")
        return out, total
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

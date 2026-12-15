"""Video Düzenle modu: bir ya da birden fazla videoyu komutlarla / elle düzenler.

Bir düzenleme projesi klip listesinden (her klibin kendi kırpma, hız, geçiş ayarı) ve tüm videoya
uygulanan ayarlardan (format, renk, ses, müzik, yazı, altyazı, solma) oluşur. Orijinal dosyalara
dokunulmaz. Her değişiklik geçmişe yazılır, böylece geri/ileri alınabilir.
"""
import copy
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import time
import uuid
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
    "hareket": "yok",                          # Ken Burns: yok / yaklas / uzaklas / sola / saga
    "rampa": "yok",                            # hız rampası (velocity): yok / hizlan / yavasla / vurus / ...
    "seviye": 1.0,                             # bu klibin ses seviyesi
    "kare": -1.0,                              # >= 0: dondurulmuş kare (kaynaktaki bu an, kare_sure saniye)
    "kare_sure": 2.0,
    "id": "",                                  # kalıcı kimlik: zaman çizelgesinde klip taşınınca öğeler kaymasın
    "hook": False,                             # Rüzo / hook: başa kopyalanan çarpıcı an (orijinal yerinde durur)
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
             "vinyet": False, "keskinlik": 0.0, "lut": "", "lut_guc": 1.0},
    "renk_esitle": False,                      # klipler arası renk eşitleme (ilk klip referans)
    "ses": {"seviye": 1.0, "sessiz": False, "gurultu_azalt": False, "normalle": False, "ducking": True,
            "efekt": "yok", "netlik": False},
    "ses_anahtar": [],                         # ses seviyesi anahtar kareleri: [{"zaman","seviye"}] (çıktı zamanı)
    "muzik": {"dosya": "", "seviye": 0.5, "bas": 0.0, "giris": 0.0, "son": 0.0, "fade_giris": 0.0, "fade_cikis": 1.5},
                                               # bas: parçanın kaçıncı saniyesinden başlasın; giris/son: videoda nerede
                                               # başlayıp bitsin (son 0 = video sonu); fade_*: yumuşak giriş / çıkış
    "yazilar": [],                             # çıktı zamanında: [{"metin","bas","son","konum","boyut","renk"}]
    "solma": {"giris": 0.0, "cikis": 0.0, "ses_giris": 0.0, "ses_cikis": 0.0},   # görüntü ve ses ayrı ayrı
    "altyazi": {"aktif": False, "mod": "grup", "konum": "alt", "boyut": 78, "renk": "beyaz", "vurgu": "sari",
                "buyuk_harf": True, "dil": "tr", "stil": "klasik", "emoji": False, "duzeltmeler": [],
                "kelimeler": {},                 # tek tek düzeltilen kelimeler: {"<yol>@<sn>": "yeni metin" ("" = sil)}
                "giris": "pop", "cikis": "yok", "anim_sure": 0.2,    # her satırın giriş / çıkış animasyonu
                "satirlar": {}},                 # satıra özel: {"<ilk kelimenin anahtarı>": {"giris","cikis"}}
    "efektler": [],                            # zamanlı görüntü efektleri: [{"ad","bas","son","guc"}]
    "katmanlar": [],                           # resim içinde resim / yeşil ekran: [{"yol","bas","son","konum","boyut",...}]
    "logo": {"dosya": "", "konum": "sag_ust", "boyut": 14, "opaklik": 0.85},
    "sesefektler": [],                         # [{"ad","zaman","seviye","sure"}] ad: yerleşik efekt ya da dosya yolu
    "gecis_sesi": "",                          # her klip geçişine otomatik eklenecek efekt ("" = yok)
    "cikis": {"kalite": "normal", "fps": 0, "bitrate": 0, "ses_kbps": 192},   # fps/bitrate 0 = otomatik
    "cikartmalar": [],                         # [{"ad","bas","son","konum","x","y","boyut","animasyon","metin"}]
    "ilerleme": {"aktif": False, "konum": "alt", "renk": "kirmizi", "kalinlik": 10},
    "sansurler": [],                           # [{"bas","son","x","y","w","h","tip","takip","an","oto","ad"}] x,y,w,h: 0-1 (çıktıya göre)
                                               # takip: kutu nesneyi izler; an: x,y'nin doğru olduğu an
}
CLIP_KEYS = ("kes", "silinenler", "hiz", "ters")      # eski tek videolu projelerde üst düzeyde dururdu
ORANLAR = ["orijinal", "9:16", "16:9", "1:1", "4:5"]
DOLGULAR = ["bulanik", "siyah", "kirp", "takip"]
DOLGU_AD = {"bulanik": "bulanık arka plan", "siyah": "siyah kenar", "kirp": "kırparak", "takip": "akıllı kadraj"}
SANSUR_TIP = ["bulanik", "piksel", "siyah"]
SANSUR_AD = {"bulanik": "Bulanık", "piksel": "Pikselli", "siyah": "Siyah bant"}
FILTRELER = ["yok", "siyah_beyaz", "sepya", "sinematik", "sicak", "soguk", "vintage", "canli", "soluk", "dram"]
GECISLER = ["kesme", "fade", "flash", "zoom", "kaydirma", "karartma", "glitch"]
XFADE = {"fade": "fade", "flash": "fadewhite", "zoom": "zoomin", "kaydirma": "smoothleft",
         "karartma": "fadeblack", "glitch": "pixelize"}
GECIS_AD = {"kesme": "Kesme", "fade": "Fade", "flash": "Flash", "zoom": "Zoom", "kaydirma": "Kaydırma",
            "karartma": "Karartma", "glitch": "Glitch"}
KONUMLAR = ["ust", "orta", "alt"]
HAREKETLER = ["yok", "yaklas", "uzaklas", "sola", "saga"]
HAREKET_AD = {"yaklas": "Yavaş yakınlaşma", "uzaklas": "Yavaş uzaklaşma", "sola": "Sola kayma", "saga": "Sağa kayma"}
EFEKTLER = ["sallanma", "zoom_vurus", "flas", "glitch", "rgb", "bulanik", "siyah_beyaz", "negatif", "film", "parlama"]
EFEKT_AD = {"sallanma": "Kamera sallanması", "zoom_vurus": "Ani zoom (punch)", "flas": "Beyaz flaş",
            "glitch": "Glitch", "rgb": "RGB kayması", "bulanik": "Bulanıklık", "siyah_beyaz": "Siyah-beyaz",
            "negatif": "Negatif", "film": "Eski film", "parlama": "Parlama (glow)"}
ANIMASYONLAR = ["yok", "pop", "kay_sol", "kay_sag", "kay_asagi", "kay_yukari", "daktilo", "solarak", "zipla", "zoom", "sallan"]
ANIM_AD = {"yok": "Sade", "pop": "Pop (büyüyerek)", "kay_sol": "Soldan kayarak", "kay_sag": "Sağdan kayarak",
           "kay_asagi": "Aşağıdan yükselerek", "kay_yukari": "Yukarıdan inerek", "daktilo": "Daktilo",
           "solarak": "Belirip kaybolarak", "zipla": "Zıplayarak", "zoom": "Zoom (yaklaşarak)", "sallan": "Sallanarak"}
CIKIS_ANIM = ["yok", "solarak", "kucul", "kay_asagi", "kay_yukari"]
CIKIS_AD = {"yok": "Yok", "solarak": "Solarak", "kucul": "Küçülerek", "kay_asagi": "Aşağı kayarak", "kay_yukari": "Yukarı kayarak"}
YAZI_STILLERI = ["kontur", "kutu", "golge", "neon", "etiket", "beyaz_kutu", "seffaf_kutu", "kalin_kontur", "cift_kontur",
                 "sade", "golge_3d"]
YAZI_STIL_AD = {"kontur": "Konturlu", "kutu": "Siyah kutu", "golge": "Gölgeli", "neon": "Neon", "etiket": "Renkli etiket",
                "beyaz_kutu": "Beyaz kutu (Reels)", "seffaf_kutu": "Yarı saydam kutu", "kalin_kontur": "Kalın kontur",
                "cift_kontur": "Çift kontur", "sade": "Sade", "golge_3d": "3D gölge"}
# Windows / macOS / Linux'ta hazır gelen yazı tipleri (ilk bulunan kullanılır)
FONTLAR = {
    "arial_kalin": ("Arial Kalın", ["C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                                    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]),
    "impact": ("Impact (meme / TikTok)", ["C:/Windows/Fonts/impact.ttf", "/System/Library/Fonts/Supplemental/Impact.ttf",
                                          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]),
    "arial_black": ("Arial Black (kalın başlık)", ["C:/Windows/Fonts/ariblk.ttf", "/System/Library/Fonts/Supplemental/Arial Black.ttf",
                                                   "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf",
                                                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]),
    "segoe_black": ("Segoe UI Black (modern)", ["C:/Windows/Fonts/seguibl.ttf", "/System/Library/Fonts/Supplemental/Arial Black.ttf",
                                                "/usr/share/fonts/opentype/inter/Inter-Black.otf",
                                                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]),
    "segoe": ("Segoe UI (sade)", ["C:/Windows/Fonts/segoeui.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
                                  "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
                                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]),
    "bahnschrift": ("Bahnschrift (dar, spor)", ["C:/Windows/Fonts/bahnschrift.ttf", "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf",
                                               "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"]),
    "georgia": ("Georgia (şık, serif)", ["C:/Windows/Fonts/georgiab.ttf", "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
                                        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
                                        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"]),
    "trebuchet": ("Trebuchet (yumuşak)", ["C:/Windows/Fonts/trebucbd.ttf", "/System/Library/Fonts/Supplemental/Trebuchet MS Bold.ttf",
                                         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]),
    "comic": ("Comic (eğlenceli)", ["C:/Windows/Fonts/comicbd.ttf", "/System/Library/Fonts/Supplemental/Comic Sans MS Bold.ttf",
                                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]),
    "el_yazisi": ("El yazısı", ["C:/Windows/Fonts/Inkfree.ttf", "C:/Windows/Fonts/segoepr.ttf", "C:/Windows/Fonts/segoesc.ttf",
                                "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf",
                                "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf"]),
    "daktilo": ("Daktilo (mono)", ["C:/Windows/Fonts/consolab.ttf", "C:/Windows/Fonts/courbd.ttf",
                                   "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
                                   "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]),
}
# hazır yazı görünümleri (Instagram / TikTok'ta popüler): arayüzde tek tıkla uygulanır
YAZI_HAZIR = {
    "tiktok": ("TikTok klasik", {"stil": "beyaz_kutu", "font": "arial_kalin", "renk": "siyah", "golge": False}),
    "reels": ("Reels etiket", {"stil": "etiket", "font": "segoe_black", "renk": "beyaz", "arka": "#E1306C"}),
    "mrbeast": ("MrBeast", {"stil": "kalin_kontur", "font": "impact", "renk": "sari", "kenar": "siyah", "golge": True,
                            "buyuk_harf": True}),
    "hormozi": ("Hormozi", {"stil": "kalin_kontur", "font": "arial_black", "renk": "#5BFF6A", "kenar": "siyah",
                            "buyuk_harf": True}),
    "meme": ("Meme", {"stil": "kalin_kontur", "font": "impact", "renk": "beyaz", "kenar": "siyah", "buyuk_harf": True}),
    "neon": ("Neon gece", {"stil": "neon", "font": "segoe_black", "renk": "#FF3CC8"}),
    "minimal": ("Minimal", {"stil": "sade", "font": "segoe", "renk": "beyaz", "golge": True}),
    "haber": ("Haber bandı", {"stil": "kutu", "font": "bahnschrift", "renk": "beyaz", "arka": "#C8102E"}),
    "sinema": ("Sinematik", {"stil": "sade", "font": "georgia", "renk": "#F5E6C8", "golge": True}),
    "vlog": ("Vlog el yazısı", {"stil": "golge", "font": "el_yazisi", "renk": "beyaz"}),
    "retro": ("Retro 3D", {"stil": "golge_3d", "font": "arial_black", "renk": "#FFD23F", "kenar": "#FF4D6D"}),
    "komik": ("Komik", {"stil": "cift_kontur", "font": "comic", "renk": "#FFE14D", "kenar": "#7B2FF7"}),
    "seffaf": ("Yarı saydam", {"stil": "seffaf_kutu", "font": "segoe_black", "renk": "beyaz"}),
    "daktilo": ("Daktilo", {"stil": "sade", "font": "daktilo", "renk": "beyaz", "animasyon": "daktilo"}),
}
KATMAN_KONUM = ["sag_ust", "sol_ust", "sag_alt", "sol_alt", "orta", "tam"]
KONUM_AD = {"sag_ust": "sağ üst", "sol_ust": "sol üst", "sag_alt": "sağ alt", "sol_alt": "sol alt", "orta": "orta",
            "tam": "tam ekran"}
SES_EFEKTLERI = ["yok", "ince", "sincap", "kalin", "canavar", "robot", "eko", "yanki", "radyo", "telefon", "titrek"]
SES_EFEKT_AD = {"ince": "İnce ses", "sincap": "Sincap", "kalin": "Kalın ses", "canavar": "Canavar", "robot": "Robot",
                "eko": "Eko", "yanki": "Mağara yankısı", "radyo": "Radyo", "telefon": "Telefon", "titrek": "Titrek ses"}
KALITELER = ["taslak", "normal", "yuksek"]
RAMPALAR = ["yok", "hizlan", "yavasla", "vurus", "yavas_hizli", "montaj"]
RAMPA_AD = {"hizlan": "Gittikçe hızlanan", "yavasla": "Gittikçe yavaşlayan", "vurus": "Hızlı → ağır çekim → hızlı",
            "yavas_hizli": "Ağır → hızlı → ağır", "montaj": "Edit (hızlan, sonda ağır çekim)"}
RAMPA_EGRI = {"hizlan": [0.5, 0.65, 0.85, 1.1, 1.5, 2.0, 2.6, 3.2], "yavasla": [3.2, 2.6, 2.0, 1.5, 1.1, 0.85, 0.65, 0.5],
              "vurus": [2.6, 2.6, 1.6, 0.35, 0.35, 1.6, 2.6, 2.6], "yavas_hizli": [0.45, 0.7, 1.6, 3.0, 3.0, 1.6, 0.7, 0.45],
              "montaj": [1.0, 1.8, 3.0, 3.0, 2.0, 0.8, 0.4, 0.35]}
YAZI_KONUM = ["ust", "orta", "alt", "sol_ust", "sag_ust", "sol_alt", "sag_alt", "sol", "sag"]
YAZI_KONUM_AD = {"ust": "üst", "orta": "orta", "alt": "alt", "sol_ust": "sol üst", "sag_ust": "sağ üst",
                 "sol_alt": "sol alt", "sag_alt": "sağ alt", "sol": "sol", "sag": "sağ"}
POS_XY = {"sol_ust": (0.2, 0.15), "ust": (0.5, 0.15), "sag_ust": (0.8, 0.15), "sol": (0.2, 0.5), "orta": (0.5, 0.5),
          "sag": (0.8, 0.5), "sol_alt": (0.2, 0.8), "alt": (0.5, 0.8), "sag_alt": (0.8, 0.8)}
CIKARTMA_ANIM = ["pop", "zipla", "salla", "yok"]
ALTYAZI_STILLERI = ["klasik", "kutu", "neon", "sade", "karaoke", "hormozi", "beyaz_kutu", "golge", "mrbeast", "minimal"]
ALTYAZI_STIL_AD = {"klasik": "Klasik (konturlu)", "kutu": "Kutulu vurgu (CapCut)", "neon": "Neon", "sade": "Sade",
                   "karaoke": "Karaoke (söylenen renklenir)", "hormozi": "Hormozi (büyük, vurgulu)",
                   "beyaz_kutu": "Beyaz kutu (Reels)", "golge": "Kalın gölge", "mrbeast": "MrBeast (sarı, kalın kontur)",
                   "minimal": "Minimal (ince)"}
ALTYAZI_MODLAR = ["kelime", "grup", "cumle", "birikerek"]
ALTYAZI_ANIM = ["yok", "solarak", "pop", "zipla", "zoom", "kay_yukari", "kay_asagi", "kay_sol", "kay_sag"]
ALTYAZI_ANIM_AD = {"yok": "Yok", "solarak": "Fade (solarak)", "pop": "Pop-up", "zipla": "Bounce (zıplayarak)",
                   "zoom": "Zoom", "kay_yukari": "Aşağıdan kayarak", "kay_asagi": "Yukarıdan kayarak",
                   "kay_sol": "Soldan kayarak", "kay_sag": "Sağdan kayarak"}
# Platform profilleri (çoklu dışa aktarma): oran, FPS, video bit hızı (kbps)
PROFILLER = {
    "reels": {"ad": "Instagram Reels", "oran": "9:16", "fps": 30, "bitrate": 9000, "not": "1080×1920, en fazla 90 sn önerilir"},
    "stories": {"ad": "Instagram Stories", "oran": "9:16", "fps": 30, "bitrate": 7000, "not": "1080×1920, 60 sn parçalar"},
    "tiktok": {"ad": "TikTok", "oran": "9:16", "fps": 30, "bitrate": 9000, "not": "1080×1920"},
    "shorts": {"ad": "YouTube Shorts", "oran": "9:16", "fps": 30, "bitrate": 10000, "not": "1080×1920, en fazla 60 sn"},
    "youtube": {"ad": "YouTube (yatay)", "oran": "16:9", "fps": 30, "bitrate": 12000, "not": "1920×1080"},
    "feed": {"ad": "Instagram gönderi (4:5)", "oran": "4:5", "fps": 30, "bitrate": 8000, "not": "1080×1350"},
    "kare": {"ad": "Kare gönderi (1:1)", "oran": "1:1", "fps": 30, "bitrate": 8000, "not": "1080×1080"},
}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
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
    d["ters"], d["sessiz"], d["hook"] = bool(d["ters"]), bool(d["sessiz"]), bool(d["hook"])
    d["gecis"] = d["gecis"] if d["gecis"] in GECISLER else "kesme"
    d["gecis_suresi"] = round(_clamp(d["gecis_suresi"], 0.1, 2, 0.5), 2)
    d["hareket"] = d["hareket"] if d["hareket"] in HAREKETLER else "yok"
    d["rampa"] = d["rampa"] if d["rampa"] in RAMPALAR else "yok"
    d["seviye"] = round(_clamp(d["seviye"], 0, 3, 1), 2)
    d["kare"] = round(_clamp(d["kare"], -1, 1e6, -1), 3)
    d["kare_sure"] = round(_clamp(d["kare_sure"], 0.3, 10, 2), 2)
    d["id"] = re.sub(r"[^\w-]", "", str(d.get("id") or ""))[:16]
    if d["kare"] >= 0:                          # dondurulmuş kare: hız / ters / kesim anlamsız
        d.update(hiz=1.0, ters=False, rampa="yok", silinenler=[], hareket=d["hareket"], kes={"bas": 0.0, "son": 0.0})
    else:
        d["kare"] = -1.0
    return d


def _iz_norm(it):
    """Nesneye yapışma (hareket takibi): iz = nesnenin kutusu {x,y,w,h,an} (0-1, an anındaki konum),
    iz_duz = elle düzeltmeler [[t, cx, cy]] (o anda nesnenin merkezi). Öğe, nesneyle aynı mesafeyi koruyarak hareket eder."""
    z = it.get("iz")
    if not isinstance(z, dict):
        return {"iz": None, "iz_duz": []}
    w, h = round(_clamp(z.get("w"), 0.02, 1, 0.2), 4), round(_clamp(z.get("h"), 0.02, 1, 0.2), 4)
    iz = {"x": round(_clamp(z.get("x"), 0, 1 - w, 0.4), 4), "y": round(_clamp(z.get("y"), 0, 1 - h, 0.4), 4), "w": w, "h": h,
          "an": round(_clamp(z.get("an"), 0, 1e6, 0), 2), "hassas": round(_clamp(z.get("hassas"), 0.5, 2.5, 1), 2),
          "dur": round(_clamp(z.get("dur"), 0, 1e6, 0), 2)}
    dz = []
    for p in it.get("iz_duz") or []:
        if isinstance(p, (list, tuple)) and len(p) == 3:
            dz.append([round(_clamp(p[0], 0, 1e6, 0), 2), round(_clamp(p[1], 0, 1, 0.5), 4), round(_clamp(p[2], 0, 1, 0.5), 4)])
    return {"iz": iz, "iz_duz": sorted(dz)[:40]}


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
    seen = set()
    for i, c in enumerate(d["klipler"]):            # kimliği olmayan (eski) kliplere kalıcı kimlik
        if not c["id"] or c["id"] in seen:          # kopyalanan klip: ilki kimliği korur, kopyaya yenisi
            c["id"] = hashlib.md5(f"{c['id']}|{c['yol']}|{i}|{c['kes']['bas']}".encode()).hexdigest()[:8]
        seen.add(c["id"])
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
    r["lut"] = str(r["lut"] or "").replace("\\", "/")
    r["lut_guc"] = round(_clamp(r["lut_guc"], 0, 1, 1), 2)
    d["renk_esitle"] = bool(d["renk_esitle"])
    s = d["ses"]
    s["seviye"] = round(_clamp(s["seviye"], 0, 4, 1), 2)
    for k in ("sessiz", "gurultu_azalt", "normalle", "ducking", "netlik"):
        s[k] = bool(s[k])
    sa = []
    for x in d["ses_anahtar"] or []:
        if isinstance(x, dict):
            sa.append({"zaman": round(_clamp(x.get("zaman"), 0, 1e6, 0), 2), "seviye": round(_clamp(x.get("seviye"), 0, 3, 1), 2)})
    d["ses_anahtar"] = sorted(sa, key=lambda x: x["zaman"])[:40]
    s["efekt"] = s["efekt"] if s["efekt"] in SES_EFEKTLERI else "yok"
    m = d["muzik"]
    m["dosya"] = str(m["dosya"] or "")
    m["seviye"] = round(_clamp(m["seviye"], 0, 2, 0.5), 2)
    m["bas"] = round(_clamp(m["bas"], 0, 3600, 0), 2)
    m["giris"] = round(_clamp(m["giris"], 0, 1e6, 0), 2)
    m["son"] = round(_clamp(m["son"], 0, 1e6, 0), 2)
    if m["son"] and m["son"] <= m["giris"] + 0.2:
        m["son"] = 0.0
    m["fade_giris"] = round(_clamp(m["fade_giris"], 0, 10, 0), 2)
    m["fade_cikis"] = round(_clamp(m["fade_cikis"], 0, 10, 1.5), 2)
    yz = []
    for y in d["yazilar"] or []:
        if not isinstance(y, dict) or not str(y.get("metin", "")).strip():
            continue
        yz.append({"metin": str(y["metin"])[:200], "bas": round(_clamp(y.get("bas"), 0, 1e6, 0), 2),
                   "son": round(_clamp(y.get("son"), 0, 1e6, 0), 2),
                   "konum": y.get("konum") if y.get("konum") in YAZI_KONUM else "orta",
                   "x": round(_clamp(y.get("x"), -1, 1, -1), 3), "y": round(_clamp(y.get("y"), -1, 1, -1), 3),
                   "boyut": int(_clamp(y.get("boyut"), 20, 220, 80)), "renk": str(y.get("renk") or "beyaz"),
                   "animasyon": y.get("animasyon") if y.get("animasyon") in ANIMASYONLAR else "yok",
                   "cikis": y.get("cikis") if y.get("cikis") in CIKIS_ANIM else "yok",
                   "stil": y.get("stil") if y.get("stil") in YAZI_STILLERI else "kontur",
                   "font": y.get("font") if y.get("font") in FONTLAR else "arial_kalin",
                   "kenar": str(y.get("kenar") or "siyah")[:16], "arka": str(y.get("arka") or "")[:16],
                   "kalinlik": round(_clamp(y.get("kalinlik"), 0, 3, 1), 2), "golge": bool(y.get("golge", False)),
                   "buyuk_harf": bool(y.get("buyuk_harf", False)), **_iz_norm(y)})
    d["yazilar"] = yz[:30]
    ef = []
    for e in d["efektler"] or []:
        if isinstance(e, dict) and e.get("ad") in EFEKTLER:
            b = round(_clamp(e.get("bas"), 0, 1e6, 0), 2)
            son = round(_clamp(e.get("son"), 0, 1e6, 0), 2)
            ef.append({"ad": e["ad"], "bas": b, "son": son if son > b else 0.0, "guc": round(_clamp(e.get("guc"), 0.2, 3, 1), 2)})
    d["efektler"] = ef[:40]
    ks = []
    for k in d["katmanlar"] or []:
        if isinstance(k, dict) and str(k.get("yol") or "").strip():
            b = round(_clamp(k.get("bas"), 0, 1e6, 0), 2)
            son = round(_clamp(k.get("son"), 0, 1e6, 0), 2)
            ks.append({"yol": str(k["yol"]).replace("\\", "/"), "bas": b, "son": son if son > b else 0.0,
                       "konum": k.get("konum") if k.get("konum") in KATMAN_KONUM else "sag_ust",
                       "boyut": int(_clamp(k.get("boyut"), 10, 100, 35)),
                       "yesil_ekran": bool(k.get("yesil_ekran")), "opaklik": round(_clamp(k.get("opaklik"), 0.1, 1, 1), 2),
                       "sessiz": bool(k.get("sessiz")),
                       "x": round(_clamp(k.get("x"), -1, 1, -1), 3), "y": round(_clamp(k.get("y"), -1, 1, -1), 3),
                       **_iz_norm(k)})
    d["katmanlar"] = ks[:8]
    lg = d["logo"]
    lg["dosya"] = str(lg["dosya"] or "").replace("\\", "/")
    lg["konum"] = lg["konum"] if lg["konum"] in KATMAN_KONUM[:5] else "sag_ust"
    lg["boyut"] = int(_clamp(lg["boyut"], 4, 60, 14))
    lg["opaklik"] = round(_clamp(lg["opaklik"], 0.1, 1, 0.85), 2)
    sx = []
    for e in d["sesefektler"] or []:
        if isinstance(e, dict) and str(e.get("ad") or "").strip():
            sx.append({"ad": str(e["ad"]).replace("\\", "/"), "zaman": round(_clamp(e.get("zaman"), 0, 1e6, 0), 2),
                       "seviye": round(_clamp(e.get("seviye"), 0, 3, 1), 2), "sure": round(_clamp(e.get("sure"), 0, 60, 0), 2)})
    d["sesefektler"] = sorted(sx, key=lambda e: e["zaman"])[:80]
    d["gecis_sesi"] = str(d["gecis_sesi"] or "")
    d["cikis"]["kalite"] = d["cikis"]["kalite"] if d["cikis"]["kalite"] in KALITELER else "normal"
    sl = d["solma"]
    raw_sl = st.get("solma") if isinstance(st.get("solma"), dict) else {}
    if "ses_giris" not in raw_sl:                  # eski projeler: ses, görüntüyle birlikte solardı
        sl["ses_giris"], sl["ses_cikis"] = sl["giris"], sl["cikis"]
    for k in ("giris", "cikis", "ses_giris", "ses_cikis"):
        sl[k] = round(_clamp(sl[k], 0, 10, 0), 2)
    cx = d["cikis"]
    cx["fps"] = int(cx["fps"]) if cx["fps"] in (0, 24, 25, 30, 50, 60) else 0
    cx["bitrate"] = int(_clamp(cx["bitrate"], 0, 80000, 0))
    cx["ses_kbps"] = int(cx["ses_kbps"]) if cx["ses_kbps"] in (128, 192, 256, 320) else 192
    a = d["altyazi"]
    a["aktif"], a["buyuk_harf"] = bool(a["aktif"]), bool(a["buyuk_harf"])
    a["mod"] = a["mod"] if a["mod"] in ALTYAZI_MODLAR else "grup"
    a["giris"] = a["giris"] if a["giris"] in ALTYAZI_ANIM else "pop"
    a["cikis"] = a["cikis"] if a["cikis"] in ALTYAZI_ANIM else "yok"
    a["anim_sure"] = round(_clamp(a["anim_sure"], 0.05, 1.0, 0.2), 2)
    a["konum"] = a["konum"] if a["konum"] in KONUMLAR else "alt"
    a["dil"] = a["dil"] if a["dil"] in ("tr", "en", "otomatik") else "tr"
    a["boyut"] = int(_clamp(a["boyut"], 30, 160, 78))
    a["stil"] = a["stil"] if a["stil"] in ALTYAZI_STILLERI else "klasik"
    a["emoji"] = bool(a["emoji"])
    dz = []
    for x in a["duzeltmeler"] or []:
        if isinstance(x, dict) and str(x.get("eski") or "").strip():
            dz.append({"eski": str(x["eski"]).strip()[:60], "yeni": str(x.get("yeni") or "").strip()[:60]})
    a["duzeltmeler"] = dz[:60]
    sr = a["satirlar"] if isinstance(a["satirlar"], dict) else {}
    a["satirlar"] = {str(k)[:300]: {kk: vv for kk, vv in v.items() if kk in ("giris", "cikis") and vv in ALTYAZI_ANIM}
                     for k, v in list(sr.items())[:2000] if isinstance(v, dict)}
    kw = a["kelimeler"] if isinstance(a["kelimeler"], dict) else {}
    a["kelimeler"] = {str(k)[:300]: str(v or "").strip()[:40] for k, v in list(kw.items())[:3000]}
    from . import cikartma
    ck = []
    for c in d["cikartmalar"] or []:
        if not isinstance(c, dict) or (c.get("ad") not in cikartma.CIKARTMALAR and c.get("ad") != "geri_sayim"):
            continue
        b = round(_clamp(c.get("bas"), 0, 1e6, 0), 2)
        son = round(_clamp(c.get("son"), 0, 1e6, 0), 2)
        varsay = 3.0 if c["ad"] in ("geri_sayim", "abone") else 2.5
        ck.append({"ad": c["ad"], "bas": b, "son": son if son > b + 0.1 else round(b + varsay, 2),
                   "konum": c.get("konum") if c.get("konum") in YAZI_KONUM else "orta",
                   "x": round(_clamp(c.get("x"), -1, 1, -1), 3), "y": round(_clamp(c.get("y"), -1, 1, -1), 3),
                   "boyut": int(_clamp(c.get("boyut"), 5, 90, 40 if c["ad"] == "abone" else 22)),
                   "animasyon": c.get("animasyon") if c.get("animasyon") in CIKARTMA_ANIM else "pop",
                   "metin": str(c.get("metin") or "")[:40], **_iz_norm(c)})
    d["cikartmalar"] = sorted(ck, key=lambda c: c["bas"])[:40]
    il = d["ilerleme"]
    il["aktif"] = bool(il["aktif"])
    il["konum"] = il["konum"] if il["konum"] in ("ust", "alt") else "alt"
    il["renk"] = str(il["renk"] or "kirmizi")
    il["kalinlik"] = int(_clamp(il["kalinlik"], 3, 40, 10))
    sn = []
    for x in d["sansurler"] or []:
        if not isinstance(x, dict):
            continue
        b = round(_clamp(x.get("bas"), 0, 1e6, 0), 2)
        son = round(_clamp(x.get("son"), 0, 1e6, 0), 2)
        w, h = round(_clamp(x.get("w"), 0.02, 1, 0.25), 4), round(_clamp(x.get("h"), 0.02, 1, 0.2), 4)
        sn.append({"bas": b, "son": son if son > b + 0.05 else round(b + 3, 2),
                   "x": round(_clamp(x.get("x"), 0, 1 - w, 0.5 - w / 2), 4), "y": round(_clamp(x.get("y"), 0, 1 - h, 0.4), 4),
                   "w": w, "h": h, "tip": x.get("tip") if x.get("tip") in SANSUR_TIP else "bulanik",
                   "takip": bool(x.get("takip", False)), "oto": bool(x.get("oto", False)),
                   "ad": str(x.get("ad") or "")[:60]})
        e = sn[-1]
        e["an"] = round(_clamp(x.get("an"), e["bas"], e["son"], e["bas"]), 2)
    d["sansurler"] = sorted(sn, key=lambda x: x["bas"])[:20]
    return d


def json_schema():
    """Claude'un döndüreceği durum için JSON şeması."""
    num, boolean, string = {"type": "number"}, {"type": "boolean"}, {"type": "string"}

    def obj(props):
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    clip = obj({"yol": string, "kes": obj({"bas": num, "son": num}),
                "silinenler": {"type": "array", "items": {"type": "array", "items": num}},
                "hiz": num, "ters": boolean, "sessiz": boolean,
                "gecis": {"type": "string", "enum": GECISLER}, "gecis_suresi": num,
                "hareket": {"type": "string", "enum": HAREKETLER}, "rampa": {"type": "string", "enum": RAMPALAR},
                "seviye": num, "kare": num, "kare_sure": num})
    konum = {"type": "string", "enum": KATMAN_KONUM}
    return obj({
        "klipler": {"type": "array", "items": clip},
        "dondur": {"type": "integer", "enum": [0, 90, 180, 270]},
        "aynala": boolean, "dikey_cevir": boolean, "yakinlastir": num, "sabitle": boolean,
        "format": obj({"oran": {"type": "string", "enum": ORANLAR}, "dolgu": {"type": "string", "enum": DOLGULAR}}),
        "renk": obj({"filtre": {"type": "string", "enum": FILTRELER}, "parlaklik": num, "kontrast": num,
                     "doygunluk": num, "sicaklik": {"type": "integer"}, "vinyet": boolean, "keskinlik": num,
                     "lut": string, "lut_guc": num}),
        "renk_esitle": boolean,
        "ses": obj({"seviye": num, "sessiz": boolean, "gurultu_azalt": boolean, "normalle": boolean,
                    "ducking": boolean, "efekt": {"type": "string", "enum": SES_EFEKTLERI}, "netlik": boolean}),
        "ses_anahtar": {"type": "array", "items": obj({"zaman": num, "seviye": num})},
        "sansurler": {"type": "array", "items": obj({"bas": num, "son": num, "x": num, "y": num, "w": num, "h": num,
                                                     "tip": {"type": "string", "enum": SANSUR_TIP}, "takip": boolean,
                                                     "an": num, "oto": boolean, "ad": string})},
        "muzik": obj({"dosya": string, "seviye": num}),
        "yazilar": {"type": "array", "items": obj({"metin": string, "bas": num, "son": num,
                                                   "konum": {"type": "string", "enum": YAZI_KONUM}, "x": num, "y": num,
                                                   "boyut": {"type": "integer"}, "renk": string,
                                                   "animasyon": {"type": "string", "enum": ANIMASYONLAR},
                                                   "stil": {"type": "string", "enum": YAZI_STILLERI}})},
        "solma": obj({"giris": num, "cikis": num}),
        "altyazi": obj({"aktif": boolean, "mod": {"type": "string", "enum": ["kelime", "grup", "cumle"]},
                        "konum": {"type": "string", "enum": KONUMLAR}, "boyut": {"type": "integer"},
                        "renk": string, "vurgu": string, "buyuk_harf": boolean,
                        "dil": {"type": "string", "enum": ["tr", "en", "otomatik"]},
                        "stil": {"type": "string", "enum": ALTYAZI_STILLERI}, "emoji": boolean,
                        "duzeltmeler": {"type": "array", "items": obj({"eski": string, "yeni": string})}}),
        "efektler": {"type": "array", "items": obj({"ad": {"type": "string", "enum": EFEKTLER}, "bas": num,
                                                    "son": num, "guc": num})},
        "katmanlar": {"type": "array", "items": obj({"yol": string, "bas": num, "son": num, "konum": konum,
                                                     "boyut": {"type": "integer"}, "yesil_ekran": boolean,
                                                     "opaklik": num, "sessiz": boolean})},
        "logo": obj({"dosya": string, "konum": konum, "boyut": {"type": "integer"}, "opaklik": num}),
        "sesefektler": {"type": "array", "items": obj({"ad": string, "zaman": num, "seviye": num, "sure": num})},
        "gecis_sesi": string,
        "cikis": obj({"kalite": {"type": "string", "enum": KALITELER}}),
        "cikartmalar": {"type": "array", "items": obj({"ad": string, "bas": num, "son": num,
                                                       "konum": {"type": "string", "enum": YAZI_KONUM}, "x": num, "y": num,
                                                       "boyut": {"type": "integer"},
                                                       "animasyon": {"type": "string", "enum": CIKARTMA_ANIM},
                                                       "metin": string})},
        "ilerleme": obj({"aktif": boolean, "konum": {"type": "string", "enum": ["ust", "alt"]}, "renk": string,
                         "kalinlik": {"type": "integer"}}),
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
            if d.get("v", 0) < 36:                   # 3.6: konuşmada müziği kısma varsayılan olarak açık
                d["durum"]["ses"]["ducking"] = True
                d["v"] = 36
            return d
        except Exception:
            pass
    return {"kaynak": rel, "durum": normalize({"klipler": [rel]}), "geri": [], "ileri": [], "v": 36}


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


# ------------------------------------------------------------------ adlı projeler
PROJE_DIR = DATA / "projeler"


def _proj_file(name):
    safe = re.sub(r"[^\w\- ]+", "", name, flags=re.UNICODE).strip()[:60] or "proje"
    return PROJE_DIR / f"{safe}.json"


def list_projects():
    out = []
    if PROJE_DIR.exists():
        for p in PROJE_DIR.glob("*.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                st = normalize(d.get("durum"))
                out.append({"ad": d.get("ad") or p.stem, "dosya": p.name, "zaman": d.get("zaman", p.stat().st_mtime),
                            "klip": len(st["klipler"]), "ilk": st["klipler"][0]["yol"] if st["klipler"] else ""})
            except Exception:
                continue
    return sorted(out, key=lambda x: -x["zaman"])


def save_project(name, st):
    PROJE_DIR.mkdir(parents=True, exist_ok=True)
    p = _proj_file(name)
    p.write_text(json.dumps({"ad": name.strip()[:60], "zaman": time.time(), "durum": normalize(st)},
                            ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def load_project(dosya):
    p = PROJE_DIR / Path(dosya).name
    d = json.loads(p.read_text(encoding="utf-8"))
    return d.get("ad") or p.stem, normalize(d["durum"])


def delete_project(dosya):
    (PROJE_DIR / Path(dosya).name).unlink(missing_ok=True)


def _rm_quiet(p):
    """Dosyayı siler; Windows'ta başka bir işlem (ör. oynatıcı) açık tutuyorsa hata vermeden geçer."""
    try:
        Path(p).unlink(missing_ok=True)
    except OSError:
        pass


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
    if c.get("kare", -1) >= 0:                 # dondurulmuş kare: kaynakta tek an, süresi kare_sure
        k = round(min(c["kare"], max(0.0, duration - 0.15)) if duration else c["kare"], 3)
        return [[k, round(k + c.get("kare_sure", 2.0), 3)]]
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


def ramp_pieces(c, src_len):
    """Rampa varsa kaynak süresini eşit parçalara böler: [(baş, son, hız)] (kaynak ofsetinde)."""
    eg = RAMPA_EGRI.get(c.get("rampa", "yok"))
    if not eg or src_len < 0.8:
        return None
    n = len(eg)
    return [(src_len * k / n, src_len * (k + 1) / n, max(0.2, min(8.0, c["hiz"] * eg[k]))) for k in range(n)]


def _src_to_out(c, src_len, off):
    """Klip içindeki kaynak ofsetini (tutulan parçalar birleşik) çıktı süresine çevirir."""
    pcs = ramp_pieces(c, src_len)
    if not pcs:
        return off / c["hiz"]
    out = 0.0
    for a, b, k in pcs:
        if off <= a:
            break
        out += (min(off, b) - a) / k
    return out


def clip_length(c, duration):
    L = sum(e - s for s, e in keep_segments(c, duration))
    return _src_to_out(c, L, L)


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
    if c.get("kare", -1) >= 0:
        return None
    off = 0.0
    segs = keep_segments(c, duration)
    L = sum(e - s for s, e in segs)
    for s, e in segs:
        if s <= t < e:
            out = _src_to_out(c, L, off + t - s)
            return clip_length(c, duration) - out if c["ters"] else out
        off += e - s
    return None


def out_to_src(c, duration, t):
    """Klibin kendi çıktısındaki zamanı kaynak zamanına çevirir (map_time'ın tersi)."""
    segs = keep_segments(c, duration)
    if c.get("kare", -1) >= 0:
        return segs[0][0]
    L = sum(e - s for s, e in segs)
    Lo = _src_to_out(c, L, L)
    t = max(0.0, min(Lo, Lo - t if c["ters"] else t))
    lo, hi = 0.0, L
    for _ in range(40):
        mid = (lo + hi) / 2
        if _src_to_out(c, L, mid) < t:
            lo = mid
        else:
            hi = mid
    off = lo
    for s, e in segs:
        if off <= e - s:
            return round(s + off, 3)
        off -= e - s
    return segs[-1][1]


def locate(st, durs, t):
    """Çıktı zamanındaki klip: (klip no, klip içi zaman)."""
    lay, total = layout(st, durs)
    t = max(0.0, min(total, t))
    ci = 0
    for i, l in enumerate(lay):
        if l["bas"] <= t + 1e-6:
            ci = i
    return ci, t - lay[ci]["bas"], lay[ci]["uzunluk"]


def split_at(st, durs, t):
    """Klibi çıktıdaki t anından ikiye böler. Dönüş: (yeni durum, klip no)."""
    st = copy.deepcopy(st)
    ci, tc, L = locate(st, durs, t)
    c = st["klipler"][ci]
    if c.get("kare", -1) >= 0:
        if tc < 0.2 or tc > L - 0.2:
            raise RuntimeError("Dondurulmuş karenin başına ya da sonuna çok yakın.")
        a, b = copy.deepcopy(c), copy.deepcopy(c)
        a["kare_sure"], b["kare_sure"] = round(tc, 2), round(L - tc, 2)
        b["gecis"], b["id"] = "kesme", new_id()
        st["klipler"][ci:ci + 1] = [a, b]
        return st, ci
    if tc < 0.15 or tc > L - 0.15:
        raise RuntimeError("Bölmek için klibin başından ve sonundan biraz uzak bir an seç.")
    src = out_to_src(c, durs[ci], tc)
    a, b = copy.deepcopy(c), copy.deepcopy(c)
    if c["ters"]:                              # tersten oynayan klipte çıktının ilk yarısı kaynağın sonu
        a["kes"]["bas"], b["kes"]["son"] = src, src
    else:
        a["kes"]["son"], b["kes"]["bas"] = src, src
    b["gecis"] = "kesme"
    b["id"] = new_id()
    st["klipler"][ci:ci + 1] = [a, b]
    return st, ci


def new_id():
    return uuid.uuid4().hex[:8]


# Çıktı zamanına bağlı öğeler: (bölüm, [zaman alanları], aralık mı)
ZAMANLI = (("yazilar", ("bas", "son")), ("cikartmalar", ("bas", "son")), ("efektler", ("bas", "son")),
           ("katmanlar", ("bas", "son")), ("sansurler", ("bas", "son", "an")), ("sesefektler", ("zaman",)),
           ("ses_anahtar", ("zaman",)))


def _anchor(st, durs, t):
    """Çıktı zamanı -> (klip kimliği, yol, klip sırası, kaynak zamanı)."""
    if not st["klipler"]:
        return None
    ci, tc, L = locate(st, durs, t)
    c = st["klipler"][ci]
    return c["id"], c["yol"], ci, out_to_src(c, durs[ci], min(tc, max(0.0, L - 1e-3)))


def _place_anchor(st, durs, lay, a):
    """Kaynak zamanını yeni durumda çıktı zamanına çevirir (o kare artık yoksa None)."""
    cid, yol, ci0, src = a
    best = None
    for pas in (0, 1):                       # önce aynı klip, yoksa aynı dosyadan kesilmiş başka parça
        for i, c in enumerate(st["klipler"]):
            if (c["id"] != cid) if pas == 0 else (c["yol"] != yol or c["id"] == cid):
                continue
            m = map_time(c, durs[i], src)
            if m is None:
                continue
            if best is None or abs(i - ci0) < abs(best[0] - ci0):
                best = (i, lay[i]["bas"] + m)
        if best:
            return best[1]
    return None


def remap_overlays(old, new, dur_of, keys=None):
    """Klip yapısı (sıra, kesim, hız...) değişince yazı, sansür, efekt, çıkartma ve ses efektlerini
    göründükleri kareye göre yeniden zamanlar. Sadece `keys` içindeki (değişmemiş) bölümlere dokunur.
    Dönüş: (yeni durum, taşınan öğe sayısı)."""
    if not old["klipler"] or not new["klipler"]:
        return new, 0
    if [(c["id"], c["kes"], c["silinenler"], c["hiz"], c["ters"], c["rampa"], c["kare"], c["kare_sure"], c["gecis"], c["gecis_suresi"])
            for c in old["klipler"]] == [(c["id"], c["kes"], c["silinenler"], c["hiz"], c["ters"], c["rampa"], c["kare"],
                                         c["kare_sure"], c["gecis"], c["gecis_suresi"]) for c in new["klipler"]]:
        return new, 0
    od = [dur_of(c["yol"]) for c in old["klipler"]]
    nd = [dur_of(c["yol"]) for c in new["klipler"]]
    _, ototal = layout(old, od)
    nlay, ntotal = layout(new, nd)
    new = copy.deepcopy(new)
    moved = 0

    def mp(t, end=False):
        if t >= ototal - 1e-3 and end:
            return ntotal
        a = _anchor(old, od, max(0.0, t - (0.02 if end else 0)))
        r = _place_anchor(new, nd, nlay, a) if a else None
        return None if r is None else r + (0.02 if end else 0)

    for key, fields in ZAMANLI:
        if keys is not None and key not in keys:
            continue
        if new.get(key) != old.get(key):
            continue
        for it in new[key]:
            before = {f: it[f] for f in fields}
            if "bas" in fields:
                b, e = it["bas"], it["son"]
                nb = mp(b)
                ne = mp(e, True) if e > b else None
                if nb is None and ne is None:
                    continue
                if nb is None:
                    nb = max(0.0, ne - (e - b))
                it["bas"] = round(max(0.0, nb), 2)
                if e > b:
                    if ne is not None and ne > nb + 0.05 and e - b > 0.04:
                        ne = ne - 0.02 + 0.02 * (ne - 0.02 - nb) / (e - 0.02 - b)   # son kareyi hızla ölçekle
                    it["son"] = round(ne if ne is not None and ne > nb + 0.05 else nb + (e - b), 2)
                if "an" in fields:
                    na = mp(it.get("an", b))
                    it["an"] = round(min(max(na if na is not None else it["bas"], it["bas"]), it["son"]), 2)
            else:
                nt = mp(it["zaman"])
                if nt is not None:
                    it["zaman"] = round(nt, 2)
            if any(abs(it[f] - before[f]) > 0.01 for f in fields):
                moved += 1
    return new, moved


def freeze_at(st, durs, t, sure=2.0):
    """Çıktıdaki t anındaki kareyi `sure` saniye dondurur (klibi o noktadan böler, araya kare koyar)."""
    st = copy.deepcopy(st)
    ci, tc, L = locate(st, durs, t)
    c = st["klipler"][ci]
    src = out_to_src(c, durs[ci], tc)
    fr = normalize_clip({"yol": c["yol"], "kare": src, "kare_sure": sure, "gecis": "kesme", "id": new_id()})
    if c.get("kare", -1) >= 0:
        c["kare_sure"] = round(c["kare_sure"] + sure, 2)
        return st, ci
    if tc < 0.15:
        st["klipler"].insert(ci, fr)
        if ci + 1 < len(st["klipler"]) and ci == 0:
            st["klipler"][ci + 1]["gecis"] = "kesme"
        return st, ci
    if tc > L - 0.15:
        st["klipler"].insert(ci + 1, fr)
        return st, ci + 1
    st, ci = split_at(st, durs, t)
    st["klipler"].insert(ci + 1, fr)
    return st, ci + 1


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
        if c["hareket"] != "yok":
            out.append({"anahtar": f"k{i}.hareket", "metin": f"🎥 {pre}{HAREKET_AD[c['hareket']]}"})
        if c["rampa"] != "yok":
            out.append({"anahtar": f"k{i}.rampa", "metin": f"📈 {pre}Hız rampası: {RAMPA_AD[c['rampa']]}"})
        if c["kare"] >= 0:
            out.append({"anahtar": f"k{i}.kare", "metin": f"⏸ {pre}Dondurulmuş kare ({c['kare_sure']:g} sn)"})
        if c["seviye"] != 1 and not c["sessiz"]:
            out.append({"anahtar": f"k{i}.seviye", "metin": f"🔉 {pre}Klip sesi %{round(c['seviye'] * 100)}"})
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
        dl = DOLGU_AD[st["format"]["dolgu"]]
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
    if r["lut"]:
        from . import lut
        out.append({"anahtar": "renk.lut", "metin": f"🎞 LUT: {lut.name(r['lut'])}" + (f" (%{round(r['lut_guc'] * 100)})" if r["lut_guc"] < 1 else "")})
    if st["renk_esitle"] and len(st["klipler"]) > 1:
        out.append({"anahtar": "renk_esitle", "metin": "🎨 Klip renkleri eşitlendi"})
    s = st["ses"]
    if s["sessiz"]:
        out.append({"anahtar": "ses", "metin": "🔇 Orijinal ses kapalı"})
    elif s["seviye"] != 1:
        out.append({"anahtar": "ses", "metin": f"🔊 Ses %{round(s['seviye'] * 100)}"})
    if s["gurultu_azalt"]:
        out.append({"anahtar": "gurultu", "metin": "🎧 Gürültü azaltma"})
    if s["netlik"]:
        out.append({"anahtar": "ses.netlik", "metin": "🎙 Podcast sesi (netlik)"})
    if st["ses_anahtar"]:
        out.append({"anahtar": "ses_anahtar", "metin": f"📉 Ses seviyesi anahtar kareleri ({len(st['ses_anahtar'])})"})
    if st["muzik"]["dosya"]:
        from . import muzik
        out.append({"anahtar": "muzik", "metin": f"🎵 Müzik: {muzik.name(st['muzik']['dosya'])} (%{round(st['muzik']['seviye'] * 100)})"})
    for i, y in enumerate(st["yazilar"]):
        zaman = f"{_t(y['bas'])}–{_t(y['son']) if y['son'] else 'son'}"
        out.append({"anahtar": f"yazi:{i}", "metin": f"🅣 \"{y['metin'][:24]}\" ({zaman})"})
    if st["solma"]["giris"] or st["solma"]["cikis"]:
        out.append({"anahtar": "solma", "metin": f"◐ Solma: giriş {st['solma']['giris']:g} sn, çıkış {st['solma']['cikis']:g} sn"})
    if st["altyazi"]["aktif"]:
        out.append({"anahtar": "altyazi", "metin": "💬 Otomatik altyazı"})
    if s["normalle"]:
        out.append({"anahtar": "ses.normalle", "metin": "📶 Ses seviyesi dengelendi"})
    if not s["ducking"] and st["muzik"]["dosya"]:
        out.append({"anahtar": "ses.ducking", "metin": "🎚 Konuşmada müzik kısılmıyor"})
    if s["efekt"] != "yok":
        out.append({"anahtar": "ses.efekt", "metin": f"🎙 Ses efekti: {SES_EFEKT_AD[s['efekt']]}"})
    for i, e in enumerate(st["efektler"]):
        zaman = f"{_t(e['bas'])}–{_t(e['son']) if e['son'] else 'son'}"
        out.append({"anahtar": f"efekt:{i}", "metin": f"✨ {EFEKT_AD[e['ad']]} ({zaman})"})
    for i, k in enumerate(st["katmanlar"]):
        tur = "Yeşil ekran" if k["yesil_ekran"] else "Resim içinde resim"
        out.append({"anahtar": f"katman:{i}", "metin": f"🖼 {tur}: {Path(k['yol']).name} ({KONUM_AD[k['konum']]}, {_t(k['bas'])}'den)"})
    if st["logo"]["dosya"]:
        out.append({"anahtar": "logo", "metin": f"🏷 Logo: {Path(st['logo']['dosya']).name} ({KONUM_AD[st['logo']['konum']]})"})
    from . import sfx
    for i, e in enumerate(st["sesefektler"]):
        out.append({"anahtar": f"sesefekt:{i}", "metin": f"🔔 {sfx.display(e['ad'])} @ {_t(e['zaman'])}"})
    if st["gecis_sesi"]:
        out.append({"anahtar": "gecis_sesi", "metin": f"🔔 Her geçişte: {sfx.display(st['gecis_sesi'])}"})
    from . import cikartma
    for i, c in enumerate(st["cikartmalar"]):
        ad = "⏱ Geri sayım" if c["ad"] == "geri_sayim" else cikartma.CIKARTMALAR[c["ad"]][0]
        out.append({"anahtar": f"cikartma:{i}", "metin": f"{ad} ({_t(c['bas'])}–{_t(c['son'])})"})
    if st["ilerleme"]["aktif"]:
        out.append({"anahtar": "ilerleme", "metin": "▬ İlerleme çubuğu"})
    a = st["altyazi"]
    if a["aktif"] and (a["stil"] != "klasik" or a["emoji"]):
        out.append({"anahtar": "altyazi.stil", "metin": f"💬 Altyazı stili: {ALTYAZI_STIL_AD[a['stil']]}{' + emoji' if a['emoji'] else ''}"})
    for i, x in enumerate(a["duzeltmeler"]):
        out.append({"anahtar": f"duzeltme:{i}", "metin": f"✏ Altyazı: \"{x['eski']}\" → \"{x['yeni']}\""})
    if a["kelimeler"]:
        out.append({"anahtar": "altyazi.kelimeler", "metin": f"✏ Altyazıda {len(a['kelimeler'])} kelime elle düzeltildi"})
    for i, x in enumerate(st["sansurler"]):
        out.append({"anahtar": f"sansur:{i}", "metin": f"🚫 Sansür ({SANSUR_AD[x['tip']]}, {_t(x['bas'])}–{_t(x['son'])})"})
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
        elif field == "kare":
            del st["klipler"][i]
        elif field in C and field != "yol":
            c[field] = copy.deepcopy(C[field])
        return st
    m = re.match(r"(yazi|efekt|katman|sesefekt|cikartma|duzeltme|sansur):(\d+)$", key)
    if m:
        if m[1] == "duzeltme":
            st["altyazi"]["duzeltmeler"] = [y for j, y in enumerate(st["altyazi"]["duzeltmeler"]) if j != int(m[2])]
            return st
        field = {"yazi": "yazilar", "efekt": "efektler", "katman": "katmanlar", "sesefekt": "sesefektler",
                 "cikartma": "cikartmalar", "sansur": "sansurler"}[m[1]]
        st[field] = [y for j, y in enumerate(st[field]) if j != int(m[2])]
    elif key == "altyazi.stil":
        st["altyazi"]["stil"], st["altyazi"]["emoji"] = "klasik", False
    elif key.startswith("ses."):
        st["ses"][key[4:]] = copy.deepcopy(D["ses"][key[4:]])
    elif key == "renk.filtre":
        st["renk"]["filtre"] = "yok"
    elif key == "renk.lut":
        st["renk"]["lut"], st["renk"]["lut_guc"] = "", 1.0
    elif key == "altyazi.kelimeler":
        st["altyazi"]["kelimeler"] = {}
    elif key == "renk.ayar":
        st["renk"] = {**copy.deepcopy(D["renk"]), "filtre": st["renk"]["filtre"], "lut": st["renk"]["lut"],
                      "lut_guc": st["renk"]["lut_guc"]}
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
    """FFmpeg'i ilerleme göstererek çalıştırır. Bazı FFmpeg sürümleri (özellikle Windows) dosyayı bitirdiği hâlde
    kapanmayabiliyor ("%99'da kalıyor"): sona gelindikten sonra çıktı bir süre değişmezse işlem kapatılır, dosya
    sağlamsa iş başarılı sayılır."""
    import threading
    cmd = [media.ffmpeg_bin(), "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats",
           *[str(a) for a in args]]
    out = Path(str(args[-1]))
    errf = tempfile.TemporaryFile()
    p = media.popen(cmd, stdout=subprocess.PIPE, stderr=errf)
    st = {"t": 0.0, "end": False, "seen": time.time()}

    def reader():
        for line in p.stdout:
            st["seen"] = time.time()
            m = re.match(rb"out_time_(?:us|ms)=(\d+)", line)
            if m and total > 0:
                t = int(m[1]) / 1e6
                st["t"] = t
                progress(lo + (hi - lo) * min(1.0, t / total), f"{label} %{min(100, round(100 * t / total))}")
            elif line.startswith(b"progress=end"):
                st["end"] = True
    th = threading.Thread(target=reader, daemon=True)
    th.start()
    forced = False
    size, size_t = -1, time.time()
    try:
        while True:
            try:
                p.wait(timeout=1)
                break
            except subprocess.TimeoutExpired:
                pass
            media.check_cancel()
            now = time.time()
            try:
                sz = out.stat().st_size
            except OSError:
                sz = -1
            if sz != size:
                size, size_t = sz, now
            at_end = st["end"] or (total > 0 and st["t"] >= min(total - 0.15, total * 0.97))
            silent, still = now - st["seen"], now - size_t
            if ((st["end"] and silent > 15) or (at_end and silent > 45 and still > 45)
                    or (silent > 120 and still > 120)):              # hiç ilerlemiyor: takıldı
                forced = True                              # sona gelindi ama FFmpeg kapanmıyor
                p.kill()
                p.wait()
                break
        th.join(timeout=5)
    finally:
        media.forget(p)
    media.check_cancel()
    if forced:
        try:
            info = media.probe(out)
            if info.get("duration", 0) >= total - 1.0:
                progress(hi, f"{label} %100")
                return
        except Exception:
            pass
        raise RuntimeError("FFmpeg uzun süre ilerlemedi ve durduruldu; video tamamlanamadı. Tekrar dene. Sürerse "
                           "Ayarlar'da ekran kartının kapalı olduğundan emin ol.")
    if p.returncode != 0:
        errf.seek(0)
        err = errf.read().decode("utf-8", "replace")[-2500:]
        raise RuntimeError(f"FFmpeg hatası:\n{err}")


def _font():
    from .renderer import _find_font
    return _find_font()




LONG_SIDE = {"taslak": 1280, "normal": 1920, "yuksek": 3840}


def output_size(st, infos, preview):
    first = next((i for i in infos if i.get("has_video")), {})
    w, h = first.get("width") or 1280, first.get("height") or 720
    if st["dondur"] in (90, 270):
        w, h = h, w
    if st["format"]["oran"] in SIZES:
        W, H = SIZES[st["format"]["oran"]]
        lim = LONG_SIDE[st["cikis"]["kalite"]]
        if lim > 1920 and max(w, h) > 1920:                    # 4K kaynak + yüksek kalite: 4K çıktı
            W, H = W * 2, H * 2
        # kaynaktan büyütme yapma (720p videoyu 1080p'ye şişirme)
        sc = min(1.0, max(w, h) / max(W, H)) if max(w, h) >= 720 else 720 / max(W, H)
        sc = min(sc, lim / max(W, H))
        W, H = W * sc, H * sc
    else:
        sc = min(1.0, LONG_SIDE[st["cikis"]["kalite"]] / max(w, h))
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


VOICE_FX = {
    "ince": ["asetrate=44100*1.35", "aresample=44100", "atempo=0.7407"],
    "sincap": ["asetrate=44100*1.7", "aresample=44100", "atempo=0.5882"],
    "kalin": ["asetrate=44100*0.8", "aresample=44100", "atempo=1.25"],
    "canavar": ["asetrate=44100*0.62", "aresample=44100", "atempo=1.6129", "aecho=0.8:0.6:40:0.3"],
    "robot": ["afftfilt=real='hypot(re,im)*sin(0)':imag='hypot(re,im)*cos(0)':win_size=512:overlap=0.75",
              "volume=1.6"],
    "eko": ["aecho=0.8:0.85:280|560:0.45|0.25"],
    "yanki": ["aecho=0.8:0.9:900|1700|2500:0.35|0.22|0.12"],
    "radyo": ["highpass=f=250", "lowpass=f=4500", "acompressor=threshold=0.1:ratio=6:makeup=2"],
    "telefon": ["highpass=f=400", "lowpass=f=3200", "acompressor=threshold=0.08:ratio=8:makeup=2.5"],
    "titrek": ["vibrato=f=6:d=0.45"],
}
SFX_GAIN = 0.42                     # efektler konuşmayı bastırmasın (seviye 1 = ~-7 dB)
MOMENTARY = {"sallanma": 1.0, "zoom_vurus": 0.5, "flas": 0.35, "glitch": 0.6}


def _n_inputs(args):
    return sum(1 for a in args if str(a) == "-i")


def _kenburns(kind, L, W, H, fps, preview):
    """Klip boyunca yavaş zoom / kaydırma (zoompan). Titremeyi azaltmak için önce büyütülür."""
    if kind == "yok" or L <= 0:
        return ""
    p = f"min(1,it/{max(L, 0.1):.3f})"
    z = {"yaklas": f"1+0.18*{p}", "uzaklas": f"1.18-0.18*{p}"}.get(kind, "1.15")
    x = {"sola": f"(iw-iw/zoom)*(1-{p})", "saga": f"(iw-iw/zoom)*{p}"}.get(kind, "iw/2-iw/zoom/2")
    up = 1.0 if preview else 1.5
    pre = f"scale={_even(W * up)}:{_even(H * up)}:flags=bicubic," if up > 1 else ""
    return f"{pre}zoompan=z='{z}':x='{x}':y='ih/2-ih/zoom/2':d=1:s={W}x{H}:fps={fps:.3f},setsar=1,"


def _eff_span(e, total):
    a = min(e["bas"], max(0.0, total - 0.05))
    b = e["son"] if e["son"] > a else (a + MOMENTARY[e["ad"]] if e["ad"] in MOMENTARY else total + 1)
    return a, b


def _visual_effects(g, v, effs, total, W, H, fps):
    """Zamanlı görüntü efektleri (çıktı zamanında)."""
    if not effs:
        return v
    zs, xs, ys, chain = [], [], [], []
    for e in effs:
        a, b = _eff_span(e, total)
        k = e["guc"]
        en = f"enable='between(t,{a:.3f},{b:.3f})'"
        if e["ad"] == "zoom_vurus":
            D = max(0.1, b - a)
            zs.append(f"{0.25 * k:.3f}*between(it,{a:.3f},{b:.3f})*pow(1-(it-{a:.3f})/{D:.3f},2)")
        elif e["ad"] == "sallanma":
            w = f"between(it,{a:.3f},{b:.3f})"
            zs.append(f"{0.07 * k:.3f}*{w}")
            xs.append(f"{0.022 * k:.4f}*iw*{w}*sin(it*53)")
            ys.append(f"{0.018 * k:.4f}*ih*{w}*cos(it*41)")
        elif e["ad"] == "flas":
            D = max(0.08, b - a)
            chain.append(f"eq=brightness='{min(1.0, 0.75 * k):.3f}*max(0,1-(t-{a:.3f})/{D:.3f})':eval=frame:{en}")
        elif e["ad"] == "glitch":
            sh = max(2, int(10 * k * W / 1080))
            chain += [f"rgbashift=rh={-sh}:bh={sh}:rv={sh // 2}:{en}", f"noise=alls={int(min(60, 28 * k))}:allf=t:{en}",
                      f"hue=h='50*sin(t*37)':{en}"]
        elif e["ad"] == "rgb":
            sh = max(2, int(7 * k * W / 1080))
            chain.append(f"rgbashift=rh={-sh}:bh={sh}:{en}")
        elif e["ad"] == "bulanik":
            chain.append(f"gblur=sigma={min(40, 10 * k):.1f}:{en}")
        elif e["ad"] == "siyah_beyaz":
            chain.append(f"hue=s=0:{en}")
        elif e["ad"] == "negatif":
            chain.append(f"negate={en}")
        elif e["ad"] == "film":
            chain += [f"colorchannelmixer=.45:.6:.15:0:.38:.58:.14:0:.3:.48:.12:0:{en}",
                      f"noise=alls={int(min(50, 20 * k))}:allf=t+u:{en}", f"vignette=angle=PI/4:{en}"]
        elif e["ad"] == "parlama":
            n = len(g)
            g.append(f"{v}split=2[gl{n}a][gl{n}b]")
            g.append(f"[gl{n}b]gblur=sigma={max(4, int(18 * W / 1080))}[gl{n}c]")
            g.append(f"[gl{n}a][gl{n}c]blend=all_mode=screen:all_opacity={min(1, 0.55 * k):.2f}:{en}[gl{n}]")
            v = f"[gl{n}]"
    if zs or xs:
        z = "1+" + "+".join(zs) if zs else "1"
        x = "iw/2-iw/zoom/2" + "".join(f"+{q}" for q in xs)
        y = "ih/2-ih/zoom/2" + "".join(f"+{q}" for q in ys)
        chain.insert(0, f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={W}x{H}:fps={fps:.3f},setsar=1")
    if chain:
        g.append(f"{v}{','.join(chain)}[vfx]")
        v = "[vfx]"
    return v


def _overlay_pos(konum, W, H, m):
    return {"sag_ust": (f"W-w-{m}", f"{m}"), "sol_ust": (f"{m}", f"{m}"), "sag_alt": (f"W-w-{m}", f"H-h-{m}"),
            "sol_alt": (f"{m}", f"H-h-{m}"), "orta": ("(W-w)/2", "(H-h)/2"), "tam": ("(W-w)/2", "(H-h)/2")}[konum]


def _layers(g, v, st, total, W, H, fps, base, extra_args, extra_audio):
    """Resim içinde resim / yeşil ekran katmanları ve logo."""
    paths = st.get("_iz2") or {}
    items = [dict(k, logo=False, _path=paths.get(f"katman:{j}")) for j, k in enumerate(st["katmanlar"])]
    lg = st["logo"]
    if lg["dosya"]:
        items.append({"yol": lg["dosya"], "bas": 0.0, "son": 0.0, "konum": lg["konum"], "boyut": lg["boyut"],
                      "yesil_ekran": False, "opaklik": lg["opaklik"], "sessiz": True, "logo": True})
    m = _even(0.04 * min(W, H))
    for n, k in enumerate(items):
        p = DATA / k["yol"]
        if not p.is_file() or k["bas"] >= total:
            continue
        a = k["bas"]
        b = k["son"] if k["son"] > a else total
        dur = max(0.1, b - a)
        img = p.suffix.lower() in IMAGE_EXT
        idx = base + _n_inputs(extra_args)
        if img:
            extra_args += ["-loop", "1", "-framerate", f"{fps:.3f}", "-t", f"{dur:.3f}", "-i", p]
            info = {"has_audio": False}
        else:
            info = media.probe(p)
            if not info.get("has_video"):
                continue
            if k["logo"]:
                extra_args += ["-stream_loop", "-1", "-t", f"{dur:.3f}"]
            extra_args += ["-i", p]
        f = [f"fps={fps:.3f}"]
        if k["yesil_ekran"]:
            f += ["format=rgba", "colorkey=0x00FF00:0.38:0.1", "despill=type=green:mix=0.6:expand=0.1"]
        if k["konum"] == "tam":
            f.append(f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}")
        else:
            f.append(f"scale={_even(W * k['boyut'] / 100)}:-2")
        f += ["format=rgba", f"colorchannelmixer=aa={k['opaklik']:.2f}", f"trim=0:{dur:.3f}",
              f"setpts=PTS-STARTPTS+{a:.3f}/TB"]
        g.append(f"[{idx}:v]{','.join(f)}[ly{n}]")
        x, y = _overlay_pos(k["konum"], W, H, m)
        if k["konum"] != "tam" and not k["logo"] and (k.get("x", -1) >= 0 or k.get("y", -1) >= 0):
            fx = k["x"] if k.get("x", -1) >= 0 else 0.5
            fy = k["y"] if k.get("y", -1) >= 0 else 0.5
            x, y = f"{fx * W:.1f}-w/2", f"{fy * H:.1f}-h/2"
            if k.get("_path") and k.get("iz"):      # nesneye yapışık logo / görsel
                z = k["iz"]
                dx, dy = (fx - (z["x"] + z["w"] / 2)) * W, (fy - (z["y"] + z["h"] / 2)) * H
                cx, cy = _track_xy(k["_path"], W, H)
                x, y = f"'({cx})+{dx:.1f}-w/2'", f"'({cy})+{dy:.1f}-h/2'"
        g.append(f"{v}[ly{n}]overlay=x={x}:y={y}:eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[vly{n}]")
        v = f"[vly{n}]"
        if not img and info.get("has_audio") and not k["sessiz"]:
            ms = int(a * 1000)
            g.append(f"[{idx}:a]atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,aresample=44100,"
                     f"aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={ms}|{ms}[lya{n}]")
            extra_audio.append(f"[lya{n}]")
    return v


def _sfx_items(st, lay):
    from . import sfx
    items = [dict(e) for e in st["sesefektler"]]
    for c in st["cikartmalar"]:
        if c["ad"] == "abone" and c["son"] - c["bas"] > 1.6:
            items += [{"ad": "tik", "zaman": c["bas"] + 1.2, "seviye": 1.0, "sure": 0},
                      {"ad": "zil", "zaman": c["bas"] + 1.3, "seviye": 0.6, "sure": 0}]
    if st["gecis_sesi"]:
        try:
            L = sfx.length(st["gecis_sesi"]) if st["gecis_sesi"] in sfx.EFEKTLER else 0.6
        except Exception:
            L = 0.6
        for i in range(1, len(lay)):
            mid = lay[i]["bas"] + lay[i]["gecis_suresi"] / 2
            items.append({"ad": st["gecis_sesi"], "zaman": max(0.0, mid - L * 0.5), "seviye": 0.8, "sure": 0})
    return items


def _sfx_mix(g, a, st, lay, total, base, extra_args, extra_audio):
    """Ses efektlerini (ve katman seslerini) ana sese karıştırır."""
    from . import sfx
    labels = list(extra_audio)
    for n, e in enumerate(_sfx_items(st, lay)):
        if e["zaman"] >= total - 0.05:
            continue
        try:
            p = sfx.resolve(e["ad"])
        except Exception:
            p = None
        if not p:
            continue
        idx = base + _n_inputs(extra_args)
        L = min(e["sure"] or 30.0, total - e["zaman"])
        if e["sure"] > 0:
            extra_args += ["-stream_loop", "-1", "-t", f"{max(0.1, L) + 0.2:.3f}"]
        extra_args += ["-i", p]
        ms = int(e["zaman"] * 1000)
        g.append(f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=0:{L:.3f},"
                 f"asetpts=PTS-STARTPTS,volume={e['seviye'] * SFX_GAIN:.3f},adelay={ms}|{ms}[sx{n}]")
        labels.append(f"[sx{n}]")
    if not labels:
        return a
    g.append(f"{a}{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:normalize=0:dropout_transition=0[asfx]")
    return "[asfx]"


def _text_width(font, size, text):
    try:
        from PIL import ImageFont
        return ImageFont.truetype(str(font), size).getlength(text)
    except Exception:
        return None


def _wrap_text(font, size, text, maxw):
    """Ekrana sığmayan uzun yazıyı kelime kelime alt satıra böler (elle yazılmış satır sonları korunur)."""
    out = []
    for line in str(text).split("\n"):
        tw = _text_width(font, size, line)
        if not tw or tw <= maxw or " " not in line.strip():
            out.append(line)
            continue
        cur = ""
        for w_ in line.split():
            t = f"{cur} {w_}".strip()
            if cur and (_text_width(font, size, t) or 0) > maxw:
                out.append(cur)
                cur = w_
            else:
                cur = t
        out.append(cur)
    return "\n".join(out)


def font_path(key):
    """FONTLAR anahtarı → bilgisayarda bulunan yazı tipi dosyası (yoksa varsayılan)."""
    for c in FONTLAR.get(key, ("", []))[1]:
        if Path(c).exists():
            return c
    return _font()


def _upper(t):
    return t.replace("i", "İ").replace("ı", "I").upper()


def _track_xy(path, W, H, step=0.125):
    """Takip yolu → nesne merkezinin piksel ifadeleri (x, y)."""
    from . import sansur_iz
    return (sansur_iz.center_expr(path, "x", W, step), sansur_iz.center_expr(path, "y", H, step))


def _text_filters(y, i, font, W, H, total, tmp, path=None):
    font = font_path(y.get("font", "arial_kalin")) or font
    size = max(12, int(y["boyut"] * min(W, H) / 1080))
    col = _color_hex(y["renk"])
    edge = _color_hex(y.get("kenar") or "siyah")
    b, e = y["bas"], (y["son"] if y["son"] > y["bas"] else total + 1)
    kn = y["konum"]
    ypos = ("h*0.10" if kn in ("ust", "sol_ust", "sag_ust") else "h*0.84-text_h" if kn in ("alt", "sol_alt", "sag_alt")
            else "(h-text_h)/2")
    x = "w*0.06" if kn in ("sol", "sol_ust", "sol_alt") else "w*0.94-text_w" if kn in ("sag", "sag_ust", "sag_alt") else "(w-text_w)/2"
    if y["x"] >= 0:
        x = f"max(w*0.02,min(w*0.98-text_w,w*{y['x']:.4f}-text_w/2))"
    if y["y"] >= 0:
        ypos = f"max(h*0.02,min(h*0.98-text_h,h*{y['y']:.4f}-text_h/2))"
    if path and y.get("iz"):                          # nesneye yapışık: nesne merkezine göre sabit uzaklık
        z = y["iz"]
        fx = y["x"] if y["x"] >= 0 else POS_XY.get(kn, (0.5, 0.5))[0]
        fy = y["y"] if y["y"] >= 0 else POS_XY.get(kn, (0.5, 0.5))[1]
        dx, dy = (fx - (z["x"] + z["w"] / 2)) * W, (fy - (z["y"] + z["h"] / 2)) * H
        cx, cy = _track_xy(path, W, H)
        x = f"({cx})+{dx:.1f}-text_w/2"
        ypos = f"({cy})+{dy:.1f}-text_h/2"
    base_x = x
    fs = str(size)
    T = f"(t-{b:.3f})"
    alpha_in = f"min(1,{T}/0.25)"
    an = y["animasyon"]
    q = f"pow(max(0,1-{T}/0.4),3)"
    if an == "pop":
        fs = f"{size}*if(lt({T},0.12),0.35+0.77*{T}/0.12,1+0.12*exp(-({T}-0.12)*14))"
        alpha_in = "1"
    elif an == "zoom":
        fs = f"{size}*(0.55+0.45*min(1,{T}/0.35))"
        alpha_in = f"min(1,{T}/0.2)"
    elif an == "kay_sol":
        x = f"{base_x}-w*{q}"
        alpha_in = "1"
    elif an == "kay_sag":
        x = f"{base_x}+w*{q}"
        alpha_in = "1"
    elif an == "kay_asagi":
        ypos = f"{ypos}+h*0.2*{q}"
        alpha_in = f"min(1,{T}/0.3)"
    elif an == "kay_yukari":
        ypos = f"{ypos}-h*0.2*{q}"
        alpha_in = f"min(1,{T}/0.3)"
    elif an == "solarak":
        alpha_in = f"min(1,{T}/0.5)"
    elif an == "zipla":
        ypos = f"{ypos}-h*0.06*abs(sin({T}*9))*exp(-{T}*2.5)"
        alpha_in = "1"
    elif an == "sallan":
        x = f"{base_x}+w*0.012*sin({T}*10)"
    out_a = "1"
    cx_ = y.get("cikis", "yok")
    if an == "solarak" and cx_ == "yok":
        cx_ = "solarak"                                # eski "belirip kaybolarak" davranışı
    if e <= total + 0.5:
        R = f"({e:.3f}-t)"
        qo = f"pow(max(0,1-{R}/0.35),2)"
        if cx_ == "solarak":
            out_a = f"min(1,max(0,{R}/0.4))"
        elif cx_ == "kucul":
            fs = f"({fs})*(1-0.7*{qo})"
            out_a = f"min(1,max(0,{R}/0.3))"
        elif cx_ == "kay_asagi":
            ypos = f"{ypos}+h*0.25*{qo}"
            out_a = f"min(1,max(0,{R}/0.35))"
        elif cx_ == "kay_yukari":
            ypos = f"{ypos}-h*0.25*{qo}"
            out_a = f"min(1,max(0,{R}/0.35))"
    alpha = f"max(0,min(1,({alpha_in})*({out_a})))"
    stl = y["stil"]
    k = y.get("kalinlik", 1.0)
    bw = max(1, int(size / 14 * k)) if k > 0 else 0
    fcol = col
    looks = []                                        # alttan üste çizilecek katmanlar: (görünüm, renk, dx, dy)
    shadow = f":shadowcolor=black@0.7:shadowx={max(2, size // 14)}:shadowy={max(2, size // 14)}" if y.get("golge") else ""
    arka = _color_hex(y["arka"]) if y.get("arka") else None
    if stl == "kutu":
        looks.append((f":box=1:boxcolor={arka or 'black'}@0.65:boxborderw={max(6, size // 3)}", fcol))
    elif stl == "etiket":
        looks.append((f":box=1:boxcolor={arka or '0xE1306C'}@1:boxborderw={max(8, size // 3)}", fcol))
    elif stl == "beyaz_kutu":
        fcol = "black" if y["renk"] in ("beyaz", "white", "#ffffff", "#FFFFFF") else col
        looks.append((f":box=1:boxcolor={arka or 'white'}@1:boxborderw={max(8, size // 3)}", fcol))
    elif stl == "seffaf_kutu":
        looks.append((f":box=1:boxcolor={arka or 'black'}@0.38:boxborderw={max(8, size // 3)}", fcol))
    elif stl == "golge":
        looks.append((f":borderw={max(1, size // 30)}:bordercolor=black@0.6:shadowcolor=black@0.75"
                       f":shadowx={max(2, size // 12)}:shadowy={max(2, size // 12)}", fcol))
        shadow = ""
    elif stl == "neon":
        looks.append((f":borderw={max(3, int(size / 9 * max(k, 0.5)))}:bordercolor={col}", "white"))
    elif stl == "kalin_kontur":
        looks.append((f":borderw={max(2, int(size / 7 * max(k, 0.3)))}:bordercolor={edge}", fcol))
    elif stl == "cift_kontur":
        looks.append((f":borderw={max(4, int(size / 5 * max(k, 0.3)))}:bordercolor={edge}", edge))
        looks.append((f":borderw={max(2, size // 16)}:bordercolor=black", fcol))
    elif stl == "golge_3d":
        o = max(2, size // 12)
        looks.append((f":borderw={max(1, size // 20)}:bordercolor={edge}", edge, o, o))
        looks.append((f":borderw={max(1, size // 20)}:bordercolor=black@0.8", fcol))
    elif stl == "sade":
        looks.append(("", fcol))
    else:                                              # kontur
        looks.append((f":borderw={bw}:bordercolor={edge}@0.9" if bw else "", fcol))
    text = _upper(y["metin"]) if y.get("buyuk_harf") else y["metin"]
    out = []
    if an == "daktilo":
        txt = text[:90]
        tw = _text_width(font, size, txt)
        if tw and not (path and y.get("iz")):
            if y["x"] >= 0:
                xv = max(W * 0.02, min(W * 0.98 - tw, W * y["x"] - tw / 2))
            elif kn in ("sol", "sol_ust", "sol_alt"):
                xv = W * 0.06
            elif kn in ("sag", "sag_ust", "sag_alt"):
                xv = W * 0.94 - tw
            else:
                xv = (W - tw) / 2
            x0 = f"{xv:.1f}"
        else:
            x0 = base_x.replace("text_w", f"{tw or 0:.1f}") if tw else "(w-text_w)/2"
        step = min(0.08, 1.6 / max(1, len(txt)))
        for k_ in range(1, len(txt) + 1):
            if txt[k_ - 1] == " " and k_ < len(txt):
                continue
            tf = Path(tmp) / f"yazi_{i}_{k_}.txt"
            tf.write_text(txt[:k_], encoding="utf-8")
            s0 = b + (k_ - 1) * step
            nxt = next((j for j in range(k_ + 1, len(txt) + 1) if txt[j - 1] != " " or j == len(txt)), None)
            s1 = b + (nxt - 1) * step if nxt else e
            for lk in looks:
                look, c_ = lk[0], lk[1]
                ox, oy = (lk[2], lk[3]) if len(lk) > 2 else (0, 0)
                out.append(f"drawtext=fontfile={_esc(font)}:fontcolor={c_}{look}{shadow}:textfile={_esc(tf)}:fontsize={size}"
                           f":x='{x0}+{ox}':y='{ypos}+{oy}':alpha='{alpha}':enable='between(t,{s0:.3f},{min(s1, e):.3f})'")
        return out
    tf = Path(tmp) / f"yazi_{i}.txt"
    tf.write_text(_wrap_text(font, size, text, W * 0.9), encoding="utf-8")
    for lk in looks:
        look, c_ = lk[0], lk[1]
        ox, oy = (lk[2], lk[3]) if len(lk) > 2 else (0, 0)
        out.append(f"drawtext=fontfile={_esc(font)}:fontcolor={c_}{look}{shadow}:textfile={_esc(tf)}:fontsize='{fs}'"
                   f":x='{x}+{ox}':y='{ypos}+{oy}':enable='between(t,{b:.3f},{e:.3f})':alpha='{alpha}'")
    return out


def _xy(c, W, H):
    """Çıkartma merkezinin piksel konumu."""
    fx, fy = POS_XY[c["konum"]]
    if c["x"] >= 0:
        fx = c["x"]
    if c["y"] >= 0:
        fy = c["y"]
    return fx * W, fy * H


def _sticker_frames(path, anim, fps, dur, tmp, n):
    """Çıkartmanın animasyon karelerini sabit boyutlu tuvale çizer. Dönüş: ffconcat dosyası."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    cw, chh = _even(im.width * 1.3 + 2), _even(im.height * 1.3 + 2)
    tmp = Path(tmp)
    seq = []

    def frame(sc, k):
        c = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
        w, h = max(1, int(im.width * sc)), max(1, int(im.height * sc))
        r = im.resize((w, h), Image.LANCZOS) if (w, h) != im.size else im
        c.alpha_composite(r, ((cw - w) // 2, (chh - h) // 2))
        name = f"stk{n}_{k:03d}.png"
        c.save(tmp / name, compress_level=1)
        return name
    fd = 1.0 / fps
    t = 0.0
    if anim == "pop":
        k = 0
        while t < min(0.6, dur - fd):
            T = t
            sc = 0.2 + 0.95 * T / 0.14 if T < 0.14 else 1 + 0.15 * math.exp(-(T - 0.14) * 9) * math.cos((T - 0.14) * 18)
            seq.append((frame(max(0.05, min(1.28, sc)), k), fd))
            t += fd
            k += 1
    last = frame(1.0, 999)
    seq.append((last, max(fd, dur - t)))
    lines = ["ffconcat version 1.0"]
    for nm, d in seq:
        lines += [f"file '{nm}'", f"duration {d:.4f}"]
    lines.append(f"file '{last}'")
    lst = tmp / f"stk{n}.ffconcat"
    lst.write_text("\n".join(lines), encoding="utf-8")
    return lst


def _stickers(g, v, st, total, W, H, fps, base, extra_args, tmp):
    """Çıkartmalar: pop / zıplama / sallanma animasyonlu PNG katmanları."""
    from . import cikartma
    items = []
    paths = st.get("_iz2") or {}
    for ci_, c in enumerate(st["cikartmalar"]):
        if c["ad"] == "geri_sayim" or c["bas"] >= total:
            continue
        c = dict(c, _path=paths.get(f"cikartma:{ci_}"))
        if c["ad"] == "abone" and c["son"] - c["bas"] > 1.6:
            items.append(dict(c, son=c["bas"] + 1.25))
            items.append(dict(c, ad="abone_oldu", bas=c["bas"] + 1.25, animasyon="yok"))
        else:
            items.append(c)
    for n, c in enumerate(items):
        a, b = c["bas"], min(c["son"], total)
        if b - a < 0.05:
            continue
        px = _even(c["boyut"] / 100 * min(W, H) * (2.2 if c["ad"] in ("abone", "abone_oldu") else 1))
        try:
            lst = _sticker_frames(cikartma.png(c["ad"], px, c["metin"]), c["animasyon"], fps, b - a, tmp, n)
        except Exception:
            continue
        idx = base + _n_inputs(extra_args)
        extra_args += ["-f", "concat", "-safe", "0", "-i", lst]
        X, Y = _xy(c, W, H)
        T = f"(t-{a:.3f})"
        chain = [f"format=rgba,setpts=PTS-STARTPTS+{a:.3f}/TB"]
        if c["animasyon"] == "salla":
            chain.append(f"rotate=a='0.16*sin({T}*7)':c=none")
        if b - a > 0.5 and c["ad"] != "abone":
            chain.append(f"fade=t=out:st={b - 0.18:.3f}:d=0.18:alpha=1")
        xexpr, yexpr = f"{X:.1f}-overlay_w/2", f"{Y:.1f}-overlay_h/2"
        if c.get("_path") and c.get("iz"):          # nesneye yapışık emoji / ok / grafik
            z = c["iz"]
            dx, dy = X - (z["x"] + z["w"] / 2) * W, Y - (z["y"] + z["h"] / 2) * H
            cx, cy = _track_xy(c["_path"], W, H)
            xexpr, yexpr = f"({cx})+{dx:.1f}-overlay_w/2", f"({cy})+{dy:.1f}-overlay_h/2"
        if c["animasyon"] == "zipla":
            yexpr += f"-{H * 0.05:.1f}*abs(sin({T}*8))*exp(-{T}*1.4)"
        g.append(f"[{idx}:v]{','.join(chain)}[stk{n}]")
        g.append(f"{v}[stk{n}]overlay=x='{xexpr}':y='{yexpr}':eof_action=pass:format=auto"
                 f":enable='between(t,{a:.3f},{b:.3f})'[vstk{n}]")
        v = f"[vstk{n}]"
    return v


def _progress(g, v, st, total, W, H, fps):
    """Videonun ne kadarının izlendiğini gösteren ince çubuk."""
    il = st["ilerleme"]
    if not il["aktif"] or total <= 0:
        return v
    h = max(3, int(il["kalinlik"] * min(W, H) / 1080)) // 2 * 2 or 2
    y = 0 if il["konum"] == "ust" else H - h
    col = _color_hex(il["renk"])
    g.append(f"{v}drawbox=x=0:y={y}:w={W}:h={h}:color=black@0.35:t=fill[vpb0]")
    g.append(f"color=c={col}:s={W}x{h}:r={fps:.3f}:d={total + 0.5:.3f},format=rgba[pbar]")
    g.append(f"[vpb0][pbar]overlay=x='-{W}+{W}*t/{total:.3f}':y={y}:shortest=1:eof_action=pass[vpb]")
    return "[vpb]"


def _countdown(c, font, W, H, total):
    """3-2-1 geri sayım (her saniye büyüyerek)."""
    a, b = c["bas"], min(c["son"], total)
    size = max(24, int(c["boyut"] * 2.2 * min(W, H) / 100 * 0.5))
    X, Y = _xy(c, W, H)
    T = f"(t-{a:.3f})"
    fs = f"{size}*(1+0.45*exp(-mod({T},1)*7))"
    col = _color_hex(c["metin"] or "beyaz") if c["metin"] else "white"
    return (f"drawtext=fontfile={_esc(font)}:text='%{{eif\\:ceil({b:.3f}-t)\\:d}}':fontsize='{fs}':fontcolor={col}"
            f":borderw={max(3, size // 12)}:bordercolor=black@0.9:x='{X:.1f}-text_w/2':y='{Y:.1f}-text_h/2'"
            f":enable='between(t,{a:.3f},{b - 0.01:.3f})'")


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
    if st["cikis"]["fps"] and not preview:
        fps = float(st["cikis"]["fps"])
    W, H = output_size(st, infos, preview)
    lay, total = layout(st, durs)
    # tek klip + orijinal oran: kenar gerekmez; farklı oranlı klipler için seçili dolgu kullanılır
    dolgu = st["format"]["dolgu"] if st["format"]["oran"] != "orijinal" or len(clips) > 1 else "kirp"
    takip = dolgu == "takip" and st["dondur"] in (0, 180)
    if dolgu == "takip":
        dolgu = "kirp"
    esitle = [None] * len(clips)
    if st["renk_esitle"] and len(clips) > 1:
        from . import lut
        esitle = lut.match_filters(clips, [clip_path(c) for c in clips], [keep_segments(c, d) for c, d in zip(clips, durs)])
    args, g = [], []
    idx = 0
    for ci, c in enumerate(clips):
        src, inf = clip_path(c), infos[ci]
        segs = keep_segments(c, durs[ci])
        labels = []
        if c["kare"] >= 0:                                 # dondurulmuş kare: tek kareyi süre boyunca tut
            k, D = segs[0][0], segs[0][1] - segs[0][0]
            args += ["-ss", f"{k:.3f}", "-t", "1", "-i", src]
            g.append(f"[{idx}:v]trim=end_frame=1,setpts=PTS-STARTPTS,settb=AVTB,setsar=1,format=yuv420p,"
                     f"tpad=stop_mode=clone:stop_duration={D + 0.5:.3f},fps={fps:.3f},trim=duration={D:.3f},"
                     f"setpts=PTS-STARTPTS[c{ci}v0]")
            g.append(f"anullsrc=r=44100:cl=stereo,atrim=0:{D:.3f},aformat=sample_fmts=fltp[c{ci}a0]")
            idx += 1
            segs_in = []
        else:
            segs_in = segs
        for j, (s, e) in enumerate(segs_in):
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
        if takip:                                          # akıllı kadraj: ilgi merkezini takip eden kırpma
            from . import kadraj
            try:
                cf = kadraj.crop_filter(src, segs, inf.get("width") or 0, inf.get("height") or 0, W, H)
            except Exception:
                cf = None
            if cf:
                g.append(f"[c{ci}vc]{cf}[c{ci}vk]")
                g.append(f"[c{ci}vk]null[c{ci}vc_]")
            else:
                g.append(f"[c{ci}vc]null[c{ci}vc_]")
        else:
            g.append(f"[c{ci}vc]null[c{ci}vc_]")
        pcs = ramp_pieces(c, sum(e - s for s, e in segs))
        if pcs:                                            # hız rampası: parça parça farklı hız
            n = len(pcs)
            g.append(f"[c{ci}vc_]split={n}" + "".join(f"[c{ci}rv{k}]" for k in range(n)))
            g.append(f"[c{ci}ac]asplit={n}" + "".join(f"[c{ci}ra{k}]" for k in range(n)))
            rl = []
            for k, (pa, pb, sp) in enumerate(pcs):
                g.append(f"[c{ci}rv{k}]trim=start={pa:.4f}:end={pb:.4f},setpts=(PTS-STARTPTS)/{sp:.4f},fps={fps:.3f}[c{ci}rw{k}]")
                g.append(f"[c{ci}ra{k}]atrim=start={pa:.4f}:end={pb:.4f},asetpts=PTS-STARTPTS,{_atempo(sp)}[c{ci}rb{k}]")
                rl.append(f"[c{ci}rw{k}][c{ci}rb{k}]")
            g.append("".join(rl) + f"concat=n={n}:v=1:a=1[c{ci}rvc][c{ci}rac]")
            g.append(f"[c{ci}rvc]null[c{ci}vc2]")
            g.append(f"[c{ci}rac]anull[c{ci}ac2]")
        else:
            g.append(f"[c{ci}vc_]null[c{ci}vc2]")
            g.append(f"[c{ci}ac]anull[c{ci}ac2]")
        vf = [esitle[ci]] if esitle[ci] else []
        if c["hiz"] != 1 and not pcs:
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
        g.append(f"[c{ci}vc2]{','.join(vf) if vf else 'null'}[c{ci}vx]")
        g += _fit(f"[c{ci}vx]", f"[c{ci}vf]", W, H, dolgu, f"c{ci}")
        kb = _kenburns(c["hareket"], lay[ci]["uzunluk"], W, H, fps, preview)
        g.append(f"[c{ci}vf]{kb}fps={fps:.3f},settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[cv{ci}]")
        af = []
        if c["hiz"] != 1 and not pcs:
            af.append(_atempo(c["hiz"]))
        if c["ters"]:
            af.append("areverse")
        if c["sessiz"]:
            af.append("volume=0")
        elif c["seviye"] != 1:
            af.append(f"volume={c['seviye']:.3f}")
        af += ["aresample=44100", "aformat=sample_fmts=fltp:channel_layouts=stereo", "asetpts=PTS-STARTPTS"]
        g.append(f"[c{ci}ac2]{','.join(af)}[ca{ci}]")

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
    lp = None
    if st["renk"]["lut"]:
        from . import lut
        lp = lut.resolve(st["renk"]["lut"])
    if lp and st["renk"]["lut_guc"] > 0:
        lf = f"lut3d=file={_esc(lp)}:interp=tetrahedral"
        if st["renk"]["lut_guc"] >= 0.99:
            g.append(f"{v}{lf},format=yuv420p[vlut]")
        else:
            g.append(f"{v}split[lut0][lut1]")
            g.append(f"[lut1]{lf},format=yuv420p[lut2]")
            g.append(f"[lut2][lut0]blend=all_mode=normal:all_opacity={st['renk']['lut_guc']:.2f},format=yuv420p[vlut]")
        v = "[vlut]"
    cf = _color_filters(st["renk"])
    g.append(f"{v}{','.join(cf) if cf else 'null'}[vcol]")
    v = "[vcol]"
    v = _visual_effects(g, v, st["efektler"], total, W, H, fps)
    extra_args, extra_audio = [], []
    base = idx + (1 if cap else 0) + (1 if music else 0)
    v = _layers(g, v, st, total, W, H, fps, base, extra_args, extra_audio)
    v = _stickers(g, v, st, total, W, H, fps, base, extra_args, tmp)
    v = _progress(g, v, st, total, W, H, fps)
    v = _censor(g, v, st, total, W, H)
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
        post += _text_filters(y, i, font, W, H, total, tmp, (st.get("_iz2") or {}).get(f"yazi:{i}"))
    for c in st["cikartmalar"]:
        if c["ad"] == "geri_sayim" and font and c["bas"] < total:
            post.append(_countdown(c, font, W, H, total))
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
    if st["ses"]["netlik"]:
        af += PODCAST
    af += VOICE_FX.get(st["ses"]["efekt"], [])
    lv = 0.0 if st["ses"]["sessiz"] else st["ses"]["seviye"]
    af += [f"volume={lv:.3f}"]
    if st["ses_anahtar"] and lv > 0:
        af.append(_volume_keys(st["ses_anahtar"]))
    af += ["aresample=44100", "aformat=sample_fmts=fltp:channel_layouts=stereo"]
    g.append(f"{a}{','.join(af)}[ao]")
    a = "[ao]"
    if music:
        mi = idx + (1 if cap else 0)
        mz = st["muzik"]
        m0 = min(mz["giris"], max(0.0, total - 0.3))
        m1 = min(total, mz["son"]) if mz["son"] > m0 + 0.2 else total
        span = m1 - m0
        mf = [f"atrim=0:{span:.3f}", "asetpts=PTS-STARTPTS", "aresample=44100",
              "aformat=sample_fmts=fltp:channel_layouts=stereo", f"volume={mz['seviye']:.3f}"]
        if mz["fade_giris"] > 0:
            mf.append(f"afade=t=in:st=0:d={min(mz['fade_giris'], span / 2):.3f}")
        if mz["fade_cikis"] > 0:
            d_ = min(mz["fade_cikis"], span / 2)
            mf.append(f"afade=t=out:st={max(0, span - d_):.3f}:d={d_:.3f}")
        if m0 > 0.005:
            ms = int(round(m0 * 1000))
            mf.append(f"adelay={ms}|{ms}")
        mf.append(f"apad=whole_dur={total:.3f}")
        g.append(f"[{mi}:a]{','.join(mf)}[mus]")
        mus = "[mus]"
        if st["ses"]["ducking"] and lv > 0:
            g.append(f"{a}asplit=2[aod][aosc]")
            g.append("[mus][aosc]sidechaincompress=threshold=0.012:ratio=5:attack=15:release=800:makeup=1:knee=3"
                     ":detection=rms:level_sc=2[musd]")
            a, mus = "[aod]", "[musd]"
        g.append(f"{a}{mus}amix=inputs=2:duration=first:normalize=0[am]")
        a = "[am]"
    a = _sfx_mix(g, a, st, lay, total, base, extra_args, extra_audio)
    if st["ses"]["normalle"]:
        g.append(f"{a}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,"
                 f"aformat=sample_fmts=fltp:channel_layouts=stereo[anorm]")
        a = "[anorm]"
    afade = []
    afi, afo = st["solma"]["ses_giris"], st["solma"]["ses_cikis"]      # ses kararması görüntüden bağımsız
    if afi > 0:
        afade.append(f"afade=t=in:st=0:d={min(afi, total / 2):.3f}")
    if afo > 0:
        d = min(afo, total / 2)
        afade.append(f"afade=t=out:st={max(0, total - d):.3f}:d={d:.3f}")
    afade.append("alimiter=limit=0.94:level=0:attack=3:release=60:latency=1")      # hiçbir zaman patlamasın
    g.append(f"{a}{','.join(afade)}[aout]")
    return args, ";\n".join(g), total, W, H, fps, idx, extra_args


PODCAST = ["highpass=f=75", "equalizer=f=220:t=q:w=1.2:g=-2.5", "equalizer=f=3200:t=q:w=1.0:g=3",
           "equalizer=f=9000:t=q:w=1.2:g=1.5", "deesser=i=0.4",
           "acompressor=threshold=0.08:ratio=3.2:attack=8:release=180:makeup=2.2", "alimiter=limit=0.95:level=0"]


def _volume_keys(keys):
    """Ses seviyesi anahtar kareleri → zamanla değişen volume ifadesi (aradaki geçiş doğrusal)."""
    terms = [f"{keys[0]['seviye']:.3f}"]
    for a, b in zip(keys, keys[1:]):
        d = b["seviye"] - a["seviye"]
        if abs(d) < 0.005:
            continue
        span = max(0.05, b["zaman"] - a["zaman"])
        terms.append(f"{d:+.3f}*clip((t-{a['zaman']:.3f})/{span:.3f},0,1)")
    return f"volume='max(0,{''.join(terms)})':eval=frame"


def _censor(g, v, st, total, W, H):
    """Sansür: seçilen bölgeyi bulanıklaştırır, pikselleştirir ya da siyahla kapatır."""
    for i, x in enumerate(st["sansurler"]):
        a, b = x["bas"], min(x["son"], total)
        if b - a < 0.05:
            continue
        w, h = max(4, _even(x["w"] * W)), max(4, _even(x["h"] * H))
        X, Y = min(W - w, _even(x["x"] * W)), min(H - h, _even(x["y"] * H))
        en = f"enable='between(t,{a:.3f},{b:.3f})'"
        path = (st.get("_iz") or {}).get(i)
        if path:                                       # nesneyi takip eden kutu
            from . import sansur_iz
            stp = 0.125 if b - a <= 90 else 0.25 if b - a <= 600 else 0.5
            X, Y = (f"'{sansur_iz.expr(path, 'x', w, W, a, b, stp)}'", f"'{sansur_iz.expr(path, 'y', h, H, a, b, stp)}'")
            k = 14 if x["tip"] == "piksel" else 10
            sw, sh = max(2, _even(w / k)), max(2, _even(h / k))
            fx = ("drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill" if x["tip"] == "siyah" else
                  f"scale={sw}:{sh}:flags=area,scale={w}:{h}:flags=neighbor" if x["tip"] == "piksel"
                  else f"scale={sw}:{sh}:flags=area,gblur=sigma=1.5,scale={w}:{h}:flags=bicubic")
            g.append(f"{v}split[sn{i}a][sn{i}b]")
            g.append(f"[sn{i}b]crop=w={w}:h={h}:x={X}:y={Y},{fx}[sn{i}c]")
            g.append(f"[sn{i}a][sn{i}c]overlay=x={X}:y={Y}:{en}[vsn{i}]")
        elif x["tip"] == "siyah":
            g.append(f"{v}drawbox=x={X}:y={Y}:w={w}:h={h}:color=black:t=fill:{en}[vsn{i}]")
        else:
            k = 14 if x["tip"] == "piksel" else 10
            sw, sh = max(2, _even(w / k)), max(2, _even(h / k))
            blur = (f"scale={sw}:{sh}:flags=area,scale={w}:{h}:flags=neighbor" if x["tip"] == "piksel"
                    else f"scale={sw}:{sh}:flags=area,gblur=sigma=1.5,scale={w}:{h}:flags=bicubic")
            g.append(f"{v}split[sn{i}a][sn{i}b]")
            g.append(f"[sn{i}b]crop={w}:{h}:{X}:{Y},{blur}[sn{i}c]")
            g.append(f"[sn{i}a][sn{i}c]overlay={X}:{Y}:{en}[vsn{i}]")
        v = f"[vsn{i}]"
    return v


def _apply_fixes(words, fixes):
    """Altyazı düzeltmeleri: yanlış anlaşılan kelimeleri değiştirir ("" = sil)."""
    if not fixes:
        return words
    from .local_ai import _norm
    table = {_norm(f["eski"]).strip(".,!?;:"): f["yeni"] for f in fixes}
    multi = [f for f in fixes if " " in f["eski"].strip()]
    out = []
    for w in words:
        key = _norm(w["w"]).strip(".,!?;:")
        if key in table:
            if table[key]:
                tail = w["w"][len(w["w"].rstrip(".,!?;:")):]
                out.append(dict(w, w=table[key] + tail))
        else:
            out.append(dict(w))
    for f in multi:                                   # birden çok kelimelik düzeltme: ilk kelimeye yaz, diğerlerini sil
        ek = [_norm(x).strip(".,!?;:") for x in f["eski"].split()]
        i = 0
        while i <= len(out) - len(ek):
            if [_norm(out[i + j]["w"]).strip(".,!?;:") for j in range(len(ek))] == ek:
                out[i] = dict(out[i], w=f["yeni"] or "", e=out[i + len(ek) - 1]["e"])
                del out[i + 1:i + len(ek)]
                if not f["yeni"]:
                    del out[i]
                    continue
            i += 1
    return out


def caption_words(st, infos, log=print, overrides=True):
    """Konuşmanın kelimeleri, çıktı zamanında: [{"w","bas","son","k","orj"}]. k: kelimenin kalıcı anahtarı."""
    from . import captions
    cfg = st["altyazi"]
    durs = [i["duration"] for i in infos]
    lay, _ = layout(st, durs)
    out = []
    cache = {}
    kw = cfg["kelimeler"] if overrides else {}
    for ci, c in enumerate(st["klipler"]):
        if c["kare"] >= 0:
            continue
        p = clip_path(c)
        if str(p) not in cache:
            cache[str(p)] = captions.transcribe(p, cfg["dil"], log) if infos[ci]["has_audio"] and not c["sessiz"] else []
            cache[str(p)] = _apply_fixes(cache[str(p)], cfg["duzeltmeler"])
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
            k = f"{c['yol']}@{w['s']:.2f}"
            txt = kw.get(k, w["w"]) if k in kw else w["w"]
            if not txt:
                continue
            out.append({"w": txt, "bas": round(s, 3), "son": round(max(e, s + 0.12), 3), "k": k, "orj": w["w"]})
    out.sort(key=lambda x: x["bas"])
    for i in range(len(out) - 1):
        out[i]["son"] = min(out[i]["son"], out[i + 1]["bas"])
    return out


def _srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(st, log=print):
    """Altyazıyı .srt dosyası olarak Çıktılar'a yazar (YouTube vb. için)."""
    from . import captions
    st = normalize(st)
    words = caption_words(st, clip_infos(st), log)
    if not words:
        raise RuntimeError("Videoda konuşma bulunamadı, altyazı dosyası oluşturulamadı.")
    chunks = captions.chunk(words, "cumle" if st["altyazi"]["mod"] == "kelime" else st["altyazi"]["mod"])
    lines = []
    for i, ch in enumerate(chunks, 1):
        lines += [str(i), f"{_srt_time(ch['bas'])} --> {_srt_time(max(ch['son'], ch['bas'] + 0.3))}", ch["metin"], ""]
    out = FOLDERS["cikti"] / f"{_safe_stem(Path(st['klipler'][0]['yol']).stem)}_altyazi_{time.strftime('%Y%m%d_%H%M%S')}.srt"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out, len(chunks)


def _captions(st, infos, W, H, fps, total, tmp, log):
    from . import captions
    cfg = st["altyazi"]
    out = [{"w": w["w"], "bas": w["bas"], "son": w["son"], "k": w["k"]} for w in caption_words(st, infos, log)]
    if not out:
        return None, None
    chunks = captions.chunk(out, cfg["mod"])
    for ch in chunks:                                  # satıra özel giriş / çıkış animasyonu
        o = cfg["satirlar"].get(ch["kelimeler"][0]["k"])
        if o:
            ch.update({k: v for k, v in o.items() if k in ("giris", "cikis")})
    return captions.render_overlay(chunks, {"altyazi": cfg}, W, H, fps, total, tmp, _font())


def _safe_stem(t):
    t = t.lower().translate(str.maketrans("çğıöşüâîû ", "cgiosuaiu_"))
    return "".join(ch for ch in t if ch.isalnum() or ch in "_-")[:40] or "video"


ENCODE = {"taslak": ("veryfast", "24"), "normal": ("medium", "19"), "yuksek": ("slow", "16")}
ORAN_EK = {"9:16": "dikey", "16:9": "yatay", "1:1": "kare", "4:5": "4x5", "orijinal": "orijinal"}


def render(st, preview=False, progress=lambda p, m: None, log=print, oran=None, kalite=None, ad_eki=""):
    orig = st
    st = normalize(st)
    if oran:
        st["format"]["oran"] = oran
    if kalite:
        st["cikis"]["kalite"] = kalite
    infos = clip_infos(st)
    tmp = tempfile.mkdtemp(prefix="duzenle_", dir=CACHE)
    try:
        progress(3, "Hazırlanıyor")
        if not st["klipler"]:
            raise RuntimeError("Projede hiç klip yok. Soldan bir video ekle.")
        W, H = output_size(st, infos, preview)
        fps = min(60.0, max((i.get("fps") or 30.0) for i in infos))
        fps = 30.0 if fps < 10 else fps
        if st["cikis"]["fps"] and not preview:
            fps = float(st["cikis"]["fps"])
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
            from . import muzik
            if st["muzik"]["dosya"].startswith(muzik.PREFIX):
                progress(6, "Müzik hazırlanıyor")
            music = muzik.resolve(st["muzik"]["dosya"])
            if not music:
                log(f"Müzik dosyası bulunamadı: {muzik.name(st['muzik']['dosya'])}")
        if any(x["takip"] for x in st["sansurler"]):
            progress(7, "Sansür kutuları nesneyi takip ediyor...")
            try:
                from . import sansur_iz
                st["_iz"] = sansur_iz.tracks(st, infos, log)
                for x in st["sansurler"]:                  # otomatik yerleşen kutular çağırana da yansısın (projeye yazılır)
                    for o in orig.get("sansurler") or []:
                        if o.get("oto") and not x["oto"] and all(o.get(k) == x[k] for k in ("bas", "son", "ad")):
                            o.update({k: x[k] for k in ("x", "y", "w", "h")}, oto=False)
                if st.get("_yerlesim") is not None:
                    orig["_yerlesim"] = st["_yerlesim"]
            except Exception as e:
                log(f"Sansür takibi yapılamadı, kutular sabit kalacak: {str(e)[:300]}")
        if any(it.get("iz") for f in ("yazilar", "cikartmalar", "katmanlar") for it in st[f]):
            progress(8, "Yazı / emoji / logo nesneyi takip ediyor...")
            try:
                from . import sansur_iz
                st["_iz2"] = sansur_iz.overlay_tracks(st, infos, log)
            except media.Iptal:
                raise
            except Exception as e:
                log(f"Nesne takibi yapılamadı, öğeler sabit kalacak: {str(e)[:300]}")
        args, graph, total, W, H, fps, _, extra = build_args(st, infos, preview, tmp, music, cap)
        args += cap_args
        if music:
            mz = st["muzik"]
            if mz["bas"] > 0:
                args += ["-ss", f"{mz['bas']:.3f}"]
            args += ["-stream_loop", "-1", "-t", f"{total + 0.5:.3f}", "-i", music]   # sınırlı: FFmpeg sonda beklemesin
        args += extra
        gfile = Path(tmp) / "graph.txt"
        gfile.write_text(graph, encoding="utf-8")
        stem = _safe_stem(Path(st["klipler"][0]["yol"]).stem)
        if preview:
            PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
            for old in PREVIEW_DIR.glob("*.mp4"):
                _rm_quiet(old)          # Windows: oynatıcının açık tuttuğu eski önizleme silinemezse sonra silinir
            out = PREVIEW_DIR / f"onizleme_{time.strftime('%H%M%S')}.mp4"
            n = 1
            while out.exists():         # aynı saniyede ya da kilitli dosyayla çakışmasın
                out = PREVIEW_DIR / f"onizleme_{time.strftime('%H%M%S')}_{n}.mp4"
                n += 1
        else:
            extra = f"_{len(st['klipler'])}klip" if len(st["klipler"]) > 1 else ""
            out = FOLDERS["cikti"] / f"{stem}{extra}{ad_eki}_duzenlendi_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
        preset, crf = ("ultrafast", "27") if preview else ENCODE[st["cikis"]["kalite"]]
        from . import donanim
        hw = donanim.encoder()
        base_args = args + [media.filter_script_option(), gfile, "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}"]
        ak = 128 if preview else st["cikis"]["ses_kbps"]
        tail = ["-c:a", "aac", "-b:a", f"{ak}k", "-movflags", "+faststart", out]
        cpu = donanim.cpu_args(preset, crf)
        br = 0 if preview else st["cikis"]["bitrate"]
        if br:                                     # platform profili: sabit hedef bit hızı (kbps)
            cpu = [x for x in cpu]
            for k in ("-crf", "-q:v", "-b:v"):
                if k in cpu:
                    j = cpu.index(k)
                    del cpu[j:j + 2]
            if "-preset" not in cpu and cpu[1] == "libx264":
                cpu += ["-preset", preset]
            cpu += ["-b:v", f"{br}k", "-maxrate", f"{int(br * 1.5)}k", "-bufsize", f"{br * 2}k"]
        safe = ["-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p"]
        label = "Önizleme hazırlanıyor" if preview else "Video kaydediliyor"
        try:
            if hw:
                try:
                    _run_progress(base_args + donanim.video_args(hw, crf, preview) + tail, total, progress, 10, 99,
                                  label + f" ({donanim.label(hw)})")
                except media.Iptal:
                    raise
                except Exception as e:
                    donanim.mark_failed(hw)
                    log(f"Ekran kartı kodlayıcısı çalışmadı, işlemciyle devam ediliyor. ({str(e)[-160:]})")
                    _run_progress(base_args + cpu + tail, total, progress, 10, 99, label)
            else:
                try:
                    _run_progress(base_args + cpu + tail, total, progress, 10, 99, label)
                except media.Iptal:
                    raise
                except Exception as e:
                    if cpu[1] == "mpeg4" or not re.search(r"(?i)encoder|codec|libx264|preset|crf|Error (opening|while opening)",
                                                          str(e)):
                        raise
                    log(f"İşlemci kodlayıcısı açılamadı, uyumlu kodlayıcıyla tekrar deneniyor. ({str(e)[-160:]})")
                    _run_progress(base_args + safe + tail, total, progress, 10, 99, label)
        except Exception:
            _rm_quiet(out)
            raise
        progress(100, f"Bitti: {out.name}")
        return out, total
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

"""Tek tıkla hazır edit şablonları.

Bir şablon kliplere dokunmaz (kesimler ve sıra aynı kalır); format, geçiş, efekt, yazı stili, ses efekti,
müzik ve altyazı gibi "görünüş" ayarlarını birlikte uygular. Geri al ile tek adımda geri alınır.
"""
import copy

from . import editor


def _gecisler(st, kind, dur):
    for i, c in enumerate(st["klipler"]):
        if i:
            c["gecis"], c["gecis_suresi"] = kind, dur


def _gecis_anlari(st, durs):
    lay, _ = editor.layout(st, durs)              # geçişler değiştiyse yerleşim de değişir: yeniden hesapla
    return [L["bas"] + L["gecis_suresi"] / 2 for L in lay[1:]]


def _efekt_gecislere(st, durs, ad, guc=1.0, once=0.05):
    st["efektler"] = [e for e in st["efektler"] if e["ad"] != ad]
    for t in _gecis_anlari(st, durs):
        st["efektler"].append({"ad": ad, "bas": round(max(0.0, t - once), 2), "son": 0.0, "guc": guc})


def _muzik(st, key, seviye, has_music):
    if not has_music:                       # kullanıcının kendi müziği yoksa kütüphaneden
        st["muzik"] = {"dosya": "kutuphane:" + key, "seviye": seviye}
    else:
        st["muzik"]["seviye"] = seviye


def _tiktok(st, durs):
    lay, total = editor.layout(st, durs)
    st["format"] = {"oran": "9:16", "dolgu": "bulanik"}
    _gecisler(st, "zoom", 0.3)
    _efekt_gecislere(st, durs, "zoom_vurus", 1.0)
    st["gecis_sesi"] = "whoosh"
    st["renk"]["filtre"] = "canli"
    st["altyazi"].update({"aktif": True, "mod": "kelime", "stil": "kutu", "emoji": True, "konum": "orta"})
    st["ilerleme"].update({"aktif": True, "renk": "kirmizi"})
    st["ses"].update({"normalle": True, "ducking": True})
    for c in st["klipler"]:
        c["hareket"] = "yaklas"
    return "trap", 0.35


def _vlog(st, durs):
    lay, total = editor.layout(st, durs)
    _gecisler(st, "fade", 0.5)
    st["renk"]["filtre"] = "sicak"
    st["altyazi"].update({"aktif": True, "mod": "grup", "stil": "klasik", "emoji": False})
    st["ses"].update({"normalle": True, "ducking": True, "gurultu_azalt": True})
    st["solma"] = {"giris": 0.5, "cikis": 1.0}
    return "lofi", 0.3


def _futbol(st, durs):
    for c in st["klipler"]:
        c["rampa"] = "vurus"
    lay, total = editor.layout(st, durs)
    st["format"] = {"oran": "9:16", "dolgu": "bulanik"}
    _gecisler(st, "flash", 0.25)
    _efekt_gecislere(st, durs, "sallanma", 1.2, 0.2)
    st["gecis_sesi"] = "swoosh"
    st["renk"]["filtre"] = "dram"
    st["renk"]["keskinlik"] = 0.6
    st["efektler"].append({"ad": "film", "bas": 0.0, "son": 0.0, "guc": 0.6})
    return "trap", 0.7


def _urun(st, durs):
    lay, total = editor.layout(st, durs)
    _gecisler(st, "kaydirma", 0.45)
    st["renk"]["filtre"] = "canli"
    st["renk"]["parlaklik"] = 0.04
    for i, c in enumerate(st["klipler"]):
        c["hareket"] = "yaklas" if i % 2 == 0 else "saga"
    st["efektler"].append({"ad": "parlama", "bas": 0.0, "son": 0.0, "guc": 0.6})
    st["cikartmalar"].append({"ad": "yeni", "bas": 0.2, "son": 2.6, "konum": "sag_ust", "boyut": 24, "animasyon": "pop"})
    st["ses"]["normalle"] = True
    return "house", 0.45


def _dogum(st, durs):
    lay, total = editor.layout(st, durs)
    _gecisler(st, "fade", 0.6)
    st["renk"]["filtre"] = "sicak"
    for c in st["klipler"]:
        c["hareket"] = "yaklas"
    if not any(y["metin"].upper().startswith("İYİ Kİ") for y in st["yazilar"]):
        st["yazilar"].append({"metin": "İYİ Kİ DOĞDUN!", "bas": 0.2, "son": min(total, 3.5), "konum": "ust", "boyut": 100,
                              "renk": "pembe", "animasyon": "pop", "stil": "neon"})
    st["cikartmalar"] += [{"ad": "kalp", "bas": 0.3, "son": 3.2, "konum": "sol_alt", "animasyon": "zipla"},
                          {"ad": "yildiz", "bas": 0.5, "son": 3.4, "konum": "sag_alt", "animasyon": "salla"}]
    st["sesefektler"].append({"ad": "alkis", "zaman": round(max(0.0, total - 2.5), 2), "seviye": 0.8, "sure": 0})
    st["solma"]["cikis"] = 1.0
    return "eglenceli", 0.45


def _sinematik(st, durs):
    lay, total = editor.layout(st, durs)
    st["format"] = {"oran": "16:9", "dolgu": "siyah"}
    _gecisler(st, "karartma", 0.8)
    st["renk"].update({"filtre": "sinematik", "vinyet": True})
    for i, c in enumerate(st["klipler"]):
        c["hareket"] = ("yaklas", "sola", "uzaklas", "saga")[i % 4]
    st["solma"] = {"giris": 1.0, "cikis": 1.5}
    st["ses"]["ducking"] = True
    return "epik", 0.45


def _komik(st, durs):
    lay, total = editor.layout(st, durs)
    _gecisler(st, "kesme", 0.5)
    _efekt_gecislere(st, durs, "zoom_vurus", 1.3)
    st["gecis_sesi"] = "boing"
    st["renk"]["filtre"] = "canli"
    st["altyazi"].update({"aktif": True, "mod": "kelime", "stil": "kutu", "emoji": True})
    for t in _gecis_anlari(st, durs)[:6]:
        st["cikartmalar"].append({"ad": "gulen", "bas": round(t, 2), "son": round(t + 1.2, 2), "konum": "sag_alt",
                                  "animasyon": "pop"})
    st["ses"]["ducking"] = True
    return "eglenceli", 0.35


SABLONLAR = {
    "tiktok": ("📱 TikTok viral", "9:16, ani zoom geçişler, whoosh, kelime kelime kutulu altyazı, ilerleme çubuğu", _tiktok),
    "vlog": ("🎒 Vlog", "Yumuşak geçişler, sıcak renk, altyazı, lo-fi müzik, temiz ses", _vlog),
    "futbol": ("⚽ Futbol edit", "Flash geçiş, sallanma, hız rampası, dramatik renk, trap", _futbol),
    "urun": ("🛍 Ürün tanıtımı", "Kaydırma geçişler, kamera hareketi, canlı renk, YENİ rozeti, house", _urun),
    "dogum_gunu": ("🎂 Doğum günü", "\"İyi ki doğdun\" yazısı, kalp ve yıldız, alkış, eğlenceli müzik", _dogum),
    "sinematik": ("🎬 Sinematik", "16:9, karartma geçiş, sinematik renk, vinyet, epik müzik", _sinematik),
    "komik": ("😂 Komik", "Ani zoom, boing sesleri, gülen yüzler, kutulu altyazı", _komik),
}
ESANLAM = {"tiktok": ("tiktok", "viral", "reels", "shorts"), "vlog": ("vlog",), "futbol": ("futbol", "mac", "gol", "spor"),
           "urun": ("urun", "tanitim", "reklam"), "dogum_gunu": ("dogum gunu", "dogumgunu", "iyi ki dogdun"),
           "sinematik": ("sinematik", "film gibi", "sinema"), "komik": ("komik", "eglenceli video", "mizah")}


def apply(st, key, durs, has_music):
    """Şablonu uygular. Dönüş: yeni durum."""
    st = editor.normalize(copy.deepcopy(st))
    music_key, level = SABLONLAR[key][2](st, durs)
    _muzik(st, music_key, level, has_music and bool(st["muzik"]["dosya"]))
    return editor.normalize(st)


def catalog():
    return [{"anahtar": k, "ad": v[0], "aciklama": v[1]} for k, v in SABLONLAR.items()]


def find(t):
    for k, words in ESANLAM.items():
        if any(w in t for w in words):
            return k
    return None

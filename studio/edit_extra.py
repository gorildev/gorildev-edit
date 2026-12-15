"""Video Düzenle: 3.3 komutları (akıllı kurgu, ses efektleri, görüntü efektleri, katmanlar, logo, kalite).

edit_commands.parse bu modülü çağırır. Burada tanınan niyetler eski kuralların yanlış tetiklenmesini de engeller
(ör. "boom sesini kaldır" tüm sesi kapatmasın, "yavaş zoom ekle" sabit zoom yapmasın).
"""
import copy
import re
from pathlib import Path

from . import cikartma, editor, lut, muzik, sablonlar, sfx
from .local_ai import _norm, _has

NUM = r"(\d+(?:[.,]\d+)?)"

VFX_WORDS = (
    (("sallan", "sarsinti efekt", "deprem efekt", "titret", "kamera sars", "shake"), "sallanma"),
    (("zoom efekt", "ani zoom", "punch", "zoom vurus", "vurus zoom", "zoom in efekt", "hizli zoom", "zoom patlat"), "zoom_vurus"),
    (("flas efekt", "flash efekt", "beyaz flas", "flas patlat", "flas ver", "flash ver", "flas at"), "flas"),
    (("glitch",), "glitch"),
    (("rgb", "renk kaymasi", "kromatik"), "rgb"),
    (("bulaniklastir", "bulanik efekt", "bulaniklik efekt", "blur efekt", "bulaniklik ver", "videoyu bulanik",
      "goruntuyu bulanik", "her seyi bulanik"), "bulanik"),
    (("negatif",), "negatif"),
    (("eski film", "film efekt", "film greni", "grain", "kumlanma", "eski kamera"), "film"),
    (("parlama", "glow", "isilti", "parilti"), "parlama"),
)
KB_WORDS = (
    (("yavas yakinlas", "yavasca yakinlas", "yavas zoom", "ken burns", "yaklasarak", "yavas yaklas", "yavasca yaklas",
      "kamera hareketi", "yavas yavas yakinlas"), "yaklas"),
    (("yavas uzaklas", "yavasca uzaklas", "uzaklasarak", "yavas yavas uzaklas"), "uzaklas"),
    (("sola kaydir", "sola dogru kay", "sola pan", "sola kayarak"), "sola"),
    (("saga kaydir", "saga dogru kay", "saga pan", "saga kayarak"), "saga"),
)
VOICE_WORDS = (
    (("robot",), "robot"), (("sincap", "cizgi film sesi", "chipmunk"), "sincap"),
    (("ince ses", "sesi incelt", "sesimi incelt", "tiz ses", "kadin sesi", "cocuk sesi"), "ince"),
    (("canavar", "seytan sesi", "korkunc ses"), "canavar"),
    (("kalin ses", "sesi kalinlastir", "sesimi kalinlastir", "bas ses", "erkek sesi", "kalinlastir"), "kalin"),
    (("magara", "yanki", "katedral"), "yanki"), (("eko",), "eko"),
    (("radyo",), "radyo"), (("telefon",), "telefon"), (("titrek", "vibrato"), "titrek"),
)
ANIM_WORDS = (
    (("daktilo", "yazilarak", "harf harf", "tek tek harf", "yaziliyormus"), "daktilo"),
    (("pop", "buyuyerek", "patlayarak", "aniden belir"), "pop"),
    (("soldan",), "kay_sol"), (("sagdan",), "kay_sag"),
    (("asagidan", "yukselerek", "alttan"), "kay_asagi"),
    (("belirerek", "solarak", "yavasca belir", "fade ile"), "solarak"),
    (("ziplayarak", "ziplayan", "hoplayarak", "ziplasin"), "zipla"),
    (("animasyonsuz", "sade yazi", "animasyonu kaldir"), "yok"),
)
STYLE_WORDS = ((("kutulu", "kutu icinde", "arka planli", "arkasi siyah", "kutu"), "kutu"),
               (("golgeli", "golge"), "golge"), (("neon", "parlayan yazi"), "neon"),
               (("konturlu", "kenarli", "normal yazi stili"), "kontur"))
POS_WORDS = (("sag ust", "sag_ust"), ("sol ust", "sol_ust"), ("sag alt", "sag_alt"), ("sol alt", "sol_alt"),
             ("tam ekran", "tam"), ("tum ekran", "tam"), ("ortaya", "orta"), ("ortada", "orta"))
LAYER_CTX = ("kose", "pip", "resim icinde", "kucuk pencere", "yesil ekran", "green screen", "greenscreen", "katman",
             "ustune", "uzerine", "overlay", "kroma", "chroma")
RAMPA_WORDS = ((("gittikce hizlan", "hizlanarak", "yavastan hizliya", "giderek hizlan"), "hizlan"),
               (("gittikce yavasla", "yavaslayarak", "hizlidan yavasa", "giderek yavasla"), "yavasla"),
               (("agir hizli agir", "yavas hizli yavas", "yavaslayip hizlan"), "yavas_hizli"),
               (("montaj rampa", "edit rampa", "sonda agir cekim", "sonu agir cekim"), "montaj"),
               (("hizli agir hizli", "hizlanip yavasla", "hiz rampa", "rampa", "velocity"), "vurus"))
TEXT_POS = (("sag ust", "sag_ust"), ("sol ust", "sol_ust"), ("sag alt", "sag_alt"), ("sol alt", "sol_alt"),
            ("saga", "sag"), ("sagda", "sag"), ("sag tarafa", "sag"), ("sola", "sol"), ("solda", "sol"),
            ("sol tarafa", "sol"), ("uste", "ust"), ("ustte", "ust"), ("yukari", "ust"), ("alta", "alt"),
            ("altta", "alt"), ("asagi", "alt"), ("ortaya", "orta"), ("ortada", "orta"), ("merkez", "orta"))
STICKER_CTX = ("emoji", "cikartma", "sticker", "ikon", "simge", "isaret", "rozet", "balon", "surat", "yuz ifade")
SMART_SIL = ("bosluk", "sessiz yer", "sessiz kisim", "sessizlik", "duraksama", "olu an", "nefes yer", "bos kisim",
             "bos yer", "sessiz an", "konusmayan yer")
SMART_OZET = ("ozet", "en iyi an", "highlight", "en guzel an", "en heyecanli", "one cikan", "en iyi kisim",
              "en hareketli")
SMART_BEAT = ("ritme gore", "ritmine gore", "muzige gore kes", "vurusa gore", "vuruslara gore", "beat", "ritimle",
              "ritme uygun", "ritmine uygun", "vuruslarla", "muzikle senkron", "ritme senkron", "muzigin ritmi")
TIME = r"(\d+:\d{1,2}(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"


def _num(x):
    return float(x.replace(",", "."))


def _t(x):
    if ":" in x:
        m, s = x.split(":", 1)
        return int(m) * 60 + _num(s)
    return _num(x)


def _at(t):
    """'3. saniyede', '3 sn'de', '0:05'te' -> 3.0"""
    m = re.search(TIME + r"\s*\.?\s*(?:sn|saniye|san|s)?\s*'?\s*(?:de|da|te|ta|ye|ya|e|a|inci|nci|uncu|ncu)\b", t)
    if not m:
        m = re.search(TIME + r"\s*\.?\s*(?:sn|saniye)\w*", t)
    return _t(m[1]) if m else None


def _range(t):
    m = re.search(TIME + r"\s*\.?\s*(?:sn|saniye)?\S*\s*(?:ile|-|–|ila)\s*" + TIME, t)
    if m:
        a, b = _t(m[1]), _t(m[2])
        if b > a:
            return a, b
    m = re.search(TIME + r"\s*\.?\s*(?:sn|saniye)?\S*?(?:den|dan|ten|tan)\s+" + TIME, t)
    if m:
        a, b = _t(m[1]), _t(m[2])
        if b > a:
            return a, b
    return None


def _strength(t):
    if _has(t, "hafif", "az ", "biraz", "yumusak"):
        return 0.6
    if _has(t, "sert", "guclu", "cok", "asiri", "fazla", "yogun"):
        return 1.6
    return 1.0


def intents(t, text_mode):
    """Eski kuralları susturmak için hangi yeni niyetlerin bulunduğu."""
    keys = sfx.find(t)
    if text_mode and not _has(t, "sesi", "ses efekt", "sesli"):      # yazı komutunda "pop", "daktilo" animasyondur
        keys = []
    if not _has(t, "ses", "efekt", "sfx"):                          # "telefon için", "saat 5", "dramatik renk" ses değil
        keys = [k for k in keys if k not in sfx.SESLI_GEREKIR]
    sfx_ctx = _has(t, "ses", "efekt", "ekle", "koy", "cal", "olsun", "patlat", "gelsin", "duyulsun", "gecis", "basa",
                   "sona", "basta", "sonda") or _at(t) is not None or _range(t) is not None or len(t.split()) <= 2
    if "bip" in keys and _has(t, "sansur") and not _has(t, "bip", "ses"):
        keys = [k for k in keys if k != "bip"]          # "sansürü kaldır" görüntü sansürüdür
    vfx = [k for words, k in VFX_WORDS if _has(t, *words)]
    gecis_ctx = _has(t, "gecis", "arasina", "aralarina", "klipler arasi")
    if "glitch" in vfx and (gecis_ctx or "glitch" in keys):
        vfx.remove("glitch")
    if "parlama" in vfx and _has(t, "parlaklik", "parlak yap", "daha parlak"):
        vfx.remove("parlama")
    has_time = bool(re.search(r"\d", t))
    if has_time and not gecis_ctx and _has(t, "zoom") and not _has(t, "yakinlastir") and "zoom_vurus" not in vfx:
        vfx.append("zoom_vurus")
    if has_time and not gecis_ctx and _has(t, "flas", "flash") and "flas" not in vfx:
        vfx.append("flas")
    if (_range(t) or _at(t) is not None) and _has(t, "siyah beyaz", "siyah-beyaz") and "siyah_beyaz" not in vfx:
        vfx.append("siyah_beyaz")
    kb = next((k for words, k in KB_WORDS if _has(t, *words)), None)
    voice = next((k for words, k in VOICE_WORDS if _has(t, *words)), None)
    if voice and not _has(t, "ses", "konusma", "efekt", "yap", "ekle", "olsun", "ver", "koy"):
        voice = None
    if voice == "telefon" and _has(t, "telefon icin", "telefona", "telefonda"):
        voice = None
    if voice and not _has(t, "ses efekt", "efekti", "sesi ekle", "sesi koy"):
        keys = [k for k in keys if k not in ("robot", "telefon")]       # "sesimi robot yap": ses değiştirici
    rampa = None
    if _has(t, "rampa", "velocity", "gittikce hizlan", "gittikce yavasla", "hizlanarak", "yavaslayarak", "giderek hizlan",
            "giderek yavasla", "hizli agir hizli", "agir hizli agir", "yavas hizli yavas", "hizlanip yavasla",
            "yavaslayip hizlan", "yavastan hizliya", "hizlidan yavasa", "sonda agir cekim", "sonu agir cekim"):
        rampa = next((k for words, k in RAMPA_WORDS if _has(t, *words)), "vurus")
    ck = None
    if _has(t, "geri sayim", "countdown", "3 2 1", "geri say"):
        ck = "geri_sayim"
    elif _has(t, "abone") and _has(t, "animasyon", "buton", "dugme", "ekle", "koy", "olsun", "cikar", "goster"):
        ck = "abone"
    elif _has(t, *STICKER_CTX) and not _has(t, "sesi", "ses efekt", "sesli"):
        ck = cikartma.find(t)
        keys = []                                     # "kalp emojisi" ses efekti değil, çıkartma
    sablon = sablonlar.find(t) if _has(t, "sablon", "tarzi", "tarzinda", "hazir edit", "gibi yap", "gibi olsun",
                                       "tarz ") else None
    mlib = muzik.find(t) if _has(t, "muzik", "muzig", "sarki", "fon ", "altlik", "parca") else None
    freeze = _has(t, "kareyi dondur", "kare dondur", "freeze", "goruntuyu dondur", "goruntu donsun", "kare donsun",
                  "donmus kare", "dondurulmus kare", "ani dondur", "videoyu dondur", "burada dondur", "dondur burada") or (
        _has(t, "dondur", "donsun") and _has(t, "kare", "saniye", " sn") and not _has(t, "saga", "sola", "derece", "yan cevir"))
    split = _has(t, "ikiye bol", "klibi bol", "buradan bol", "burada bol", "burdan bol", "bu anda bol", "videoyu bol",
                 "bol burada", "ikiye ayir", "klibi ikiye", "split", "parcaya bol", "iki parcaya")
    hook = _has(t, "hook", "en iyi ani basa", "en carpici", "dikkat cekici giris", "en iyi kismi basa", "en iyi yeri basa",
                "en iyi ani one", "en heyecanli ani basa", "basa en iyi")
    sansur = None
    obj = _has(t, *SANSUR_NESNE)
    whole = _has(t, "videoyu bulanik", "goruntuyu bulanik", "videoyu bulaniklastir", "goruntuyu bulaniklastir",
                 "tum videoyu bulanik", "her seyi bulanik") and not obj
    if not whole and not _has(t, "arka plan", "arkaplan", "kenarlar", "bulanik arka") and (
            _has(t, "sansur", "pikselle", "mozaik", "yuzu gizle", "yuzunu gizle", "yuzu kapat", "plakayi gizle",
                 "plakayi kapat", "plakayi bulanik", "yuzu bulanik")
            or (_has(t, "bulaniklastir", "gizle") and not _has(t, "yaziyi", "yazilari", "altyazi"))
            or (obj and _has(t, "kapat", "bulanik", "siyah bant", "karala", "piksel", "gizle", "gorunmesin",
                             "belli olmasin", "okunmasin", "gozukmesin"))):
        sansur = ("piksel" if _has(t, "piksel", "mozaik") else "siyah" if _has(t, "siyah", "kapat", "karala")
                  else "bulanik")
        vfx = [v for v in vfx if v != "bulanik"]
    has_lut = bool(re.search(r"(?<![a-z0-9])lut(?!fen)", t))      # "lütfen" LUT sayılmasın
    lutk = lut.find(t) if has_lut or _has(t, "renk paketi", "gorunum", "golden hour", "teal", "altin saat", "hollywood",
                                 "filmik", "film lut") else None
    if not lutk and has_lut:
        lutk = "?"
    tpos = None
    if not text_mode and _has(t, "yaziyi", "yazilari", "yazi ", "yazinin", "basligi", "metni") and not _has(t, "kayarak", "gelsin", "kaysin"):
        tpos = next((k for w, k in TEXT_POS if _has(t, w)), None)
    return {
        "dondur": freeze,
        "bol": split and not freeze,
        "hook": hook,
        "sansur": sansur,
        "sansur_n": _censor_count(t) if sansur else 0,
        "sansur_rm": _has(t, "sansuru kaldir", "sansurleri kaldir", "sansur olmasin", "bulanikligi kaldir"),
        "netlik": _has(t, "podcast", "sesi netlestir", "sesi netles", "ses netligi", "konusmayi netlestir", "studyo sesi",
                       "sesi iyilestir", "konusma sesini iyilestir", "net ses", "sesi temiz", "sesi profesyonel",
                       "spiker sesi", "radyo sesi gibi net"),
        "lut": lutk,
        "renk_esitle": _has(t, "renkleri esitle", "renk esitle", "renkleri eslestir", "renk eslestir", "renkleri ayni",
                            "renk uyumu", "renkleri uyumlu", "renkleri birbirine", "klip renklerini"),
        "takip": _has(t, "akilli kadraj", "konuyu takip", "kadraj takip", "kadraji takip", "takip etsin", "otomatik kadraj",
                      "yuzu takip", "kisiyi takip", "beni takip", "takip et", "kadraj otomatik"),
        "srt": _has(t, "srt", "altyazi dosya", "altyaziyi indir", "altyaziyi disa aktar", "altyazi indir", "altyaziyi kaydet",
                    "altyazi kaydet", "altyazi metni"),
        "kuyruk": _has(t, "siraya ekle", "kuyruga ekle", "kuyruga al", "siraya al", "sonra kaydet", "kuyruga koy"),
        "rampa": rampa,
        "rampa_rm": _has(t, "rampayi kaldir", "rampa kaldir", "rampasini kaldir", "rampa olmasin", "rampalari kaldir"),
        "muzik_lib": mlib,
        "sablon": sablon,
        "cikartma": ck,
        "cikartma_rm": _has(t, "cikartmalari", "emojileri", "stickerlari", "cikartmayi", "emojiyi", "geri sayimi")
                       and _has(t, "kaldir", "sil", "cikar", "istemiyorum", "temizle"),
        "ilerleme": _has(t, "ilerleme cubug", "ilerleme bar", "progress", "ilerleme cizgi", "izlenme cubug"),
        "kapak": _has(t, "kapak", "thumbnail", "kucuk resim"),
        "yazi_konum": tpos,
        "sfx": keys if (keys and sfx_ctx) else [],
        "sfx_rm": _has(t, "ses efektlerini", "ses efektleri", "efekt seslerini", "gecis sesini", "gecis seslerini"),
        "gecis_sesi": _has(t, "gecis sesi", "gecis efekti sesi", "gecislere ses", "her gecise ses", "gecis sesleri"),
        "vfx": vfx,
        "kb": kb,
        "kb_rm": _has(t, "hareketi kaldir", "kamera hareketini kaldir", "hareketleri kaldir"),
        "voice": voice,
        "voice_rm": _has(t, "ses efektini kaldir", "normal ses", "sesi normale", "ses degistiriciyi kaldir", "sesi duzelt"),
        "norm": _has(t, "sesi dengele", "ses seviyesini dengele", "sesi esitle", "seviyeleri esitle", "normalize",
                     "ses seviyesini esitle", "sesi standart", "ses dengele", "sesleri dengele"),
        "duck": _has(t, "ducking", "konusunca muzig", "konusurken muzig", "konusmada muzig", "muzik konusmayi",
                     "konusma olunca muzig", "otomatik kis", "konusmayi bastirmasin", "konusmanin altinda"),
        "layer": (_has(t, *LAYER_CTX) and not ck) or (not text_mode and _has(t, "sag ust", "sol ust", "sag alt", "sol alt")
                                         and _has(t, "koy", "ekle", "yerlestir", "olsun")
                                         and not _has(t, "yazi", "metin", "altyazi", "logo", "filigran", *STICKER_CTX)),
        "logo": _has(t, "logo", "filigran", "watermark"),
        "sil": _has(t, *SMART_SIL) and _has(t, "sil", "kes", "cikar", "at", "temizle", "kaldir", "kisalt", "yok et"),
        "ozet": not hook and (_has(t, *SMART_OZET) or (bool(re.search(NUM + r"\s*(?:sn|saniye)", t)) and _has(t, "shorts", "reels", "tiktok")
                                         and _has(t, "cikar", "olustur", "hazirla", "kes"))),
        "beat": _has(t, *SMART_BEAT),
        "quality": next((q for words, q in ((("yuksek kalite", "4k", "en iyi kalite", "en yuksek kalite", "kaliteli kaydet",
                                               "kaliteyi artir", "kaliteyi yukselt"), "yuksek"),
                                             (("taslak", "dusuk kalite", "hizli kaydet", "kaliteyi dusur"), "taslak"),
                                             (("normal kalite", "standart kalite", "orta kalite"), "normal"))
                         if _has(t, *words)), None),
        "multi": _has(t, "tum formatlarda", "her formatta", "hem dikey hem yatay", "tum boyutlarda", "butun formatlarda",
                      "butun platformlar", "tum platformlar", "her platform", "3 formatta", "uc formatta"),
    }


def any_new(it):
    return any(it[k] for k in it)


def _pick_file(scan, files, prefer=None, exts=None):
    cand = [f for f in files if exts is None or Path(f).suffix.lower() in exts]
    named = [f for f in cand if len(_norm(Path(f).stem)) >= 3 and _norm(Path(f).stem).replace("_", " ") in scan.replace("_", " ")]
    if named:
        return named[0]
    if prefer:
        pf = [f for f in cand if any(p in _norm(Path(f).stem) for p in prefer)]
        if pf:
            return pf[0]
    return cand[0] if cand else None


SANSUR_NESNE = ("plaka", "yuz", "logo", "marka", "isim", "numara", "urun", "sise", "kutu", "parlatici", "firca",
                "elindeki", "elinde", "elimdeki", "elimde", "telefon", "ekrani", "etiket", "tabela", "adres", "kart",
                "nesne", "esya", "kutuyu", "paket", "kavanoz", "bardak", "kalem", "sprey", "cilali", "boya", "deterjan",
                "sampuan", "krem", "parfum", "kimlik", "belge", "kagit", "plakasi", "yuzunu", "yuzleri", "kisiyi",
                "kisileri", "insanlari", "cocugu", "cocuklari", "dovme", "sigara", "silah", "bicak", "para")
WHOLE_VIDEO = ("video boyunca", "boyunca", "tum video", "butun video", "videonun tamami", "videonun hepsi", "bastan sona",
               "bastan sonuna", "her yerde", "surekli", "tum sure", "hep ", "en bastan en sona", "baslangictan sona")


def _censor_count(t):
    """"lastik parlatıcı ve fırçaya sansür" → 2 kutu (fiilden önceki "ve" / virgüller)."""
    m = re.search(r"\b(sansur\w*|bulanik\w*|pikselle\w*|gizle\w*|kapat\w*|karala\w*|mozaik\w*)", t)
    head = t[:m.start()] if m else t
    head = re.sub(r"\bve\s+(sonra|ardindan)\b", " ", head)
    head = re.sub(r"[\d.,]+\s*(?:\.?\s*(?:sn|saniye\w*))?\s*(?:ve|ile|-)\s*[\d.,]+", " ", head)   # "4 ile 8 arası"
    head = re.sub(r"(?<=\d),(?=\d)", ".", head)
    n = 1 + len(re.findall(r"\sve\s", head)) + len(re.findall(r",\s*\D", head))
    return max(1, min(4, n))


_ISIM_KOK = sorted({"yuz", "urun", "plaka", "logo", "marka", "telefon", "ekran", "kart", "etiket", "tabela", "kalem",
                    "sigara", "bicak", "silah", "para", "kimlik", "belge", "kagit", "adres", "isim", "numara", "dovme",
                    "paket", "kavanoz", "bardak", "sprey", "kutu", "sise", "cocuk", "kafa", "el", "ag", "goz"},
                   key=len, reverse=True)


def _censor_names(raw, k):
    """"adamın elindeki lastik parlatıcı ve fırçaya sansür koy" → ["adamın elindeki lastik parlatıcı", "fırça"]."""
    low = (raw or "").lower().replace("İ", "i").replace("I", "ı")
    m = re.search(r"(sans[uü]r\w*|bulan[iı]k\w*|pikselle\w*|gizle\w*|kapat\w*|karala\w*|mozaik\w*|siyah bant\w*|"
                  r"bant\w*|maskele\w*|ört\w*|sakla\w*)", low)
    head = low[:m.start()] if m else low
    head = re.sub(r"[\d.,]+\s*(?:\.?\s*(?:sn|saniye\w*))?\s*(?:ve|ile|-|ila)\s*[\d.,]+\s*\S*", " ", head)
    head = re.sub(r"\d+[.,]?\d*\s*\.?\s*(sn|saniye)\w*", " ", head)
    parts = [p.strip(" .,;:-") for p in re.split(r"\s+ve\s+|,", head)]
    out = []
    for p in parts:
        q = " " + p + " "
        for w in ("videodaki", "videoda", "video boyunca", "boyunca", "tüm videoda", "tüm video", "bütün video",
                  "baştan sona", "her yerde", "sürekli", "lütfen", "bütün", "tüm"):
            q = q.replace(" " + w + " ", " ")
        q = re.sub(r"\s+", " ", q).strip(" .,;:-")
        # yönelme / belirtme ekini at: "fırçasına" → "fırçası", "plakaya" → "plaka"
        q = re.sub(r"\b(aras[ıi]\w*|saniye\w*|sn)\b", " ", q)
        q = re.sub(r"\s+", " ", q).strip()
        last = q.split()[-1] if q else ""
        stem = next((k for k in _ISIM_KOK if _norm(last).startswith(k) and len(_norm(last)) - len(k) <= 4), None)
        if stem:                                                       # "ürüne" → "ürün", "yüzünü" → "yüz"
            q = q[:len(q) - len(last)] + last[:len(stem)]
        elif len(q) > 4:
            q = re.sub(r"(s[ıiuü])n([ae]|[ıiuü])$", r"\1", q)          # fırçasına / fırçasını → fırçası
            q = re.sub(r"([aeıioöuü])y([ae]|[ıiuü])$", r"\1", q)        # şişeye / plakayı → şişe, plaka
        if q:
            out.append(q[:50])
    if len(out) != k:
        out = (out + [""] * k)[:k]
    return [o or f"nesne {i + 1}" for i, o in enumerate(out)]


def apply(it, t, scan, raw, s, refs, n, dur_of, music_files, videos, gorseller, simdi, text_mode, done):
    """Yeni niyetleri durumda uygular. Dönüş: eylem (None / 'kaydet_hepsi')."""
    from . import smart
    clips = s["klipler"]
    durs = [dur_of(c["yol"]) for c in clips]
    lay, total = editor.layout(s, durs) if clips else ([], 0.0)
    rng, at = _range(t), _at(t)
    now = simdi if simdi is not None else 0.0
    action = None
    neg = _has(t, "kaldir", "sil", "istemiyorum", "olmasin", "iptal", "kapat", "cikar", "temizle")

    # ------------------------------------------------ akıllı kurgu
    if it["sil"] and clips:
        idxs = refs or list(range(len(clips)))
        new, gain, cnt = smart.remove_silences(s, idxs, dur_of, strength=1.4 if _has(t, "agresif", "hepsini", "tamamen", "daha fazla") else 1.0)
        s.update(new)
        done.append(f"{cnt} sessiz bölüm silindi, video {gain:g} sn kısaldı" if cnt else
                    "silinecek belirgin bir sessizlik bulamadım (konuşma sürekli ya da videoda ses yok)")
    if it["ozet"] and clips:
        m = re.search(NUM + r"\s*(?:sn|saniye)", t)
        cur = editor.output_duration(s, durs)
        target = _num(m[1]) if m else min(30.0, max(5.0, cur / 2))
        if target >= cur - 0.5:
            done.append(f"video zaten {cur:.1f} sn; özet için daha kısa bir süre söyle")
        else:
            new, got = smart.highlights(s, target, dur_of)
            s.update(new)
            done.append(f"en iyi anlardan {got:g} sn'lik özet çıkarıldı ({len(new['klipler'])} parça)")
    if it["beat"] and clips:
        mf, mval = None, None
        for f in music_files:
            if _norm(Path(f).stem) and _norm(Path(f).stem) in t:
                mf = f
        if not mf and it["muzik_lib"]:
            mval = muzik.PREFIX + it["muzik_lib"]
            mf = muzik.resolve(mval)
        if not mf and s["muzik"]["dosya"]:
            mval = s["muzik"]["dosya"]
            mf = muzik.resolve(mval)
        if not mf and music_files:
            mf = music_files[0]
        if not mf:
            mval = muzik.PREFIX + "trap"
            mf = muzik.resolve(mval)
        if not mf:
            done.append("ritme göre kesmek için önce Müzik klasörüne bir şarkı ekle")
        else:
            m = re.search(NUM + r"\s*(?:sn|saniye)", t)
            every = 1 if _has(t, "her vurus", "her beat", "hizli kes") else (4 if _has(t, "yavas", "sakin") else 2)
            new, bpm, cnt = smart.beat_cut(s, Path(mf), dur_of, _num(m[1]) if m else None, every)
            if new:
                s.update(new)
                s["muzik"]["dosya"] = mval or str(mf)
                s["ses"]["ducking"] = True                    # konuşmada müzik kısılsın
                done.append(f"müziğin ritmine göre {cnt} kesimlik montaj yapıldı ({bpm} BPM, {muzik.name(s['muzik']['dosya'])})")
            else:
                done.append("müzikte belirgin bir ritim bulamadım")
        clips = s["klipler"]

    # ------------------------------------------------ ses efektleri
    if it["sfx_rm"] and neg and not it["sfx"]:
        if _has(t, "gecis ses"):
            s["gecis_sesi"] = ""
            done.append("geçiş sesleri kaldırıldı")
        else:
            s["sesefektler"], s["gecis_sesi"] = [], ""
            done.append("tüm ses efektleri kaldırıldı")
    elif it["sfx"] and neg and _has(t, "kaldir", "sil", "cikar", "istemiyorum") and not it["sansur_rm"]:
        before = len(s["sesefektler"])
        s["sesefektler"] = [e for e in s["sesefektler"] if e["ad"] not in it["sfx"]]
        if s["gecis_sesi"] in it["sfx"]:
            s["gecis_sesi"] = ""
        done.append(f"{', '.join(sfx.display(k) for k in it['sfx'])} kaldırıldı ({before - len(s['sesefektler'])} adet)")
    elif it["sfx"] or it["gecis_sesi"]:
        keys = it["sfx"] or ["whoosh"]
        lv = 1.6 if _has(t, "yuksek", "guclu", "sert") else (0.5 if _has(t, "hafif", "kisik", "alcak") else 1.0)
        if it["gecis_sesi"] or _has(t, "her gecis", "gecislere", "gecislerde", "kesimlere", "her kesim", "klip gecis",
                                    "her klip", "kliplerin arasina", "klipler arasina", "geciste"):
            s["gecis_sesi"] = keys[0]
            done.append(f"her geçişe {sfx.display(keys[0])} sesi eklendi")
        elif _has(t, "yazilara", "yazilarda", "her yazi", "yazilar cikinca", "yazi cikinca"):
            for y in s["yazilar"]:
                s["sesefektler"].append({"ad": keys[0], "zaman": y["bas"], "seviye": lv, "sure": 0})
            done.append(f"{len(s['yazilar'])} yazının çıkışına {sfx.display(keys[0])} eklendi" if s["yazilar"]
                        else "henüz yazı yok, önce yazı ekle")
        elif _has(t, "efektlere", "efektlerde", "her efekt") and s["efektler"]:
            for e in s["efektler"]:
                s["sesefektler"].append({"ad": keys[0], "zaman": e["bas"], "seviye": lv, "sure": 0})
            done.append(f"{len(s['efektler'])} efekte {sfx.display(keys[0])} eklendi")
        else:
            if rng:
                z, sure = rng[0], rng[1] - rng[0]
            elif at is not None:
                z, sure = at, 0
            elif _has(t, "basa", "basta", "baslangic", "acilis"):
                z, sure = 0.0, 0
            elif _has(t, "sona", "sonda", "bitis", "kapanis"):
                z, sure = max(0.0, total - max(sfx.length(k) for k in keys if k in sfx.EFEKTLER) - 0.1), 0
            else:
                z, sure = now, 0
            for k in keys:
                s["sesefektler"].append({"ad": k, "zaman": round(z, 2), "seviye": lv,
                                         "sure": round(sure, 2) if k == "bip" else 0})
            done.append(f"{', '.join(sfx.display(k) for k in keys)} eklendi ({z:g}. sn{f', {sure:g} sn' if sure and 'bip' in keys else ''})")
    if _has(t, "ses efektleri neler", "hangi ses efektleri", "ses efektlerini listele", "efekt listesi", "hangi efektler var"):
        cats = {}
        for k, v in sfx.EFEKTLER.items():
            cats.setdefault(v[1], []).append(v[0])
        done.append("ses efektleri → " + " | ".join(f"{c}: {', '.join(x)}" for c, x in cats.items()) +
                    ". Görüntü efektleri → " + ", ".join(editor.EFEKT_AD.values()))

    # ------------------------------------------------ ses: efekt / dengeleme / ducking
    a = s["ses"]
    if it["voice_rm"] and not it["voice"]:
        a["efekt"] = "yok"
        done.append("ses efekti kaldırıldı")
    elif it["voice"]:
        a["efekt"] = "yok" if neg else it["voice"]
        done.append(f"ses efekti: {editor.SES_EFEKT_AD.get(a['efekt'], 'yok')}")
    if it["norm"]:
        a["normalle"] = not (neg and _has(t, "dengelemeyi"))
        done.append("ses seviyesi dengeleme " + ("açık" if a["normalle"] else "kapalı"))
    if it["duck"]:
        a["ducking"] = not (neg and _has(t, "ducking", "otomatik kismayi"))
        done.append("konuşma olunca müzik otomatik kısılacak" if a["ducking"] else "otomatik müzik kısma kapalı")

    # ------------------------------------------------ görüntü efektleri
    if _has(t, "efektleri kaldir", "efektleri sil", "gorsel efektleri", "tum efektleri kaldir", "efektlerin hepsini") \
            and neg and not it["sfx_rm"] and not it["vfx"]:
        s["efektler"] = []
        done.append("görüntü efektleri kaldırıldı")
    elif it["vfx"] and neg and _has(t, "kaldir", "sil", "istemiyorum", "cikar"):
        s["efektler"] = [e for e in s["efektler"] if e["ad"] not in it["vfx"]]
        done.append(f"{', '.join(editor.EFEKT_AD[k] for k in it['vfx'])} kaldırıldı")
    elif it["vfx"]:
        g = _strength(t)
        for k in it["vfx"]:
            momentary = k in editor.MOMENTARY
            if rng:
                spans = [(rng[0], rng[1])]
            elif at is not None:
                spans = [(at, 0.0)]
            elif len(lay) > 1 and _has(t, "gecis", "arasina", "aralarina", "klipler arasi"):
                mids = [L["bas"] + L["gecis_suresi"] / 2 for L in lay[1:]]
                spans = ([(max(0.0, m - (0.05 if k != "sallanma" else 0.2)), 0.0) for m in mids] if momentary
                         else [(max(0.0, m - 0.4), m + 0.4) for m in mids])
            elif _has(t, "basa", "basta", "baslangic"):
                spans = [(0.0, 0.0 if momentary else 2.0)]
            elif _has(t, "sona", "sonda"):
                spans = [(max(0.0, total - (editor.MOMENTARY.get(k, 2.0))), 0.0)]
            elif momentary:
                spans = [(now, 0.0)]
            else:
                spans = [(0.0, 0.0)]
            for b, e in spans:
                s["efektler"].append({"ad": k, "bas": round(b, 2), "son": round(e, 2), "guc": g})
            where = ("her geçişte" if len(spans) > 1 else
                     f"{spans[0][0]:g}–{spans[0][1]:g} sn" if spans[0][1] else
                     ("tüm videoda" if not momentary and spans[0][0] == 0 else f"{spans[0][0]:g}. sn"))
            done.append(f"{editor.EFEKT_AD[k]} efekti ({where})")

    # ------------------------------------------------ Ken Burns
    if it["kb_rm"]:
        for i in (refs or range(len(clips))):
            clips[i]["hareket"] = "yok"
        done.append("kamera hareketi kaldırıldı")
    elif it["kb"] and clips:
        for i in (refs or range(len(clips))):
            clips[i]["hareket"] = it["kb"]
        who = ", ".join(f"{i + 1}." for i in refs) + " klip" if refs else "tüm klipler"
        done.append(f"{editor.HAREKET_AD[it['kb']]} ({who})")

    # ------------------------------------------------ katman (PiP / yeşil ekran)
    if it["layer"] and not it["logo"]:
        green = _has(t, "yesil ekran", "green screen", "greenscreen", "kroma", "chroma")
        if neg and _has(t, "kaldir", "sil", "cikar"):
            s["katmanlar"] = [k for k in s["katmanlar"] if not k["yesil_ekran"]] if green else []
            done.append("yeşil ekran katmanı kaldırıldı" if green else "üst katmanlar kaldırıldı")
        else:
            vids = [g for g in gorseller if Path(g).suffix.lower() not in editor.IMAGE_EXT]
            pool = (list(gorseller) + [v for v in videos]) if not green else (vids + list(videos))
            f = _pick_file(scan, pool, prefer=("yesil", "green", "chroma", "kroma") if green else None)
            if f and not _has(t, *LAYER_CTX) and _norm(Path(f).stem).replace("_", " ") not in scan.replace("_", " "):
                f = None                                  # yalnızca konum söylendi, dosya adı yok: katman ekleme
                done.append("hangi dosyayı koyayım? Dosyanın adını yaz (ör. \"b_roll'u sol alta koy\")")
            elif not f:
                done.append("eklenecek dosya yok: Görseller klasörüne bir video ya da resim ekle")
            else:
                konum = next((p for w, p in POS_WORDS if _has(t, w)), "tam" if green else "sag_ust")
                pct = re.search(r"%\s*" + NUM, t)
                boyut = int(_num(pct[1])) if pct else (55 if _has(t, "buyuk") else 25 if _has(t, "kucuk") else 35)
                if rng:
                    b, e = rng
                elif at is not None:
                    b, e = at, 0.0
                else:
                    b, e = 0.0, 0.0
                s["katmanlar"].append({"yol": f, "bas": round(b, 2), "son": round(e, 2), "konum": konum, "boyut": boyut,
                                       "yesil_ekran": green, "opaklik": 1.0,
                                       "sessiz": _has(t, "sessiz", "sesi olmadan", "sesini kapat")})
                done.append(f"{'yeşil ekran' if green else 'resim içinde resim'}: {Path(f).name} ({editor.KONUM_AD[konum]}, {b:g}. sn'den)")

    # ------------------------------------------------ logo
    if it["logo"] and not (it["sansur"] and not _has(t, "logo ekle", "logomu", "logo koy", "filigran")):
        lg = s["logo"]
        if neg and _has(t, "kaldir", "sil", "cikar", "istemiyorum"):
            lg["dosya"] = ""
            done.append("logo kaldırıldı")
        else:
            f = _pick_file(scan, gorseller, prefer=("logo", "filigran", "marka"), exts=editor.IMAGE_EXT) or \
                _pick_file(scan, gorseller, prefer=("logo",))
            named = _pick_file(scan, gorseller, exts=None) if any(
                len(_norm(Path(g).stem)) >= 3 and _norm(Path(g).stem).replace("_", " ") in scan.replace("_", " ")
                for g in gorseller) else None
            if f or lg["dosya"]:
                if named or not lg["dosya"]:
                    lg["dosya"] = named or f
                lg["konum"] = next((p for w, p in POS_WORDS if _has(t, w) and p != "tam"), lg["konum"])
                if _has(t, "buyut", "daha buyuk", "buyuk"):
                    lg["boyut"] = min(60, int(lg["boyut"] * 1.4))
                elif _has(t, "kucult", "daha kucuk", "kucuk"):
                    lg["boyut"] = max(4, int(lg["boyut"] / 1.4))
                if _has(t, "saydam", "silik", "transparan", "seffaf"):
                    lg["opaklik"] = 0.45
                elif _has(t, "net", "belirgin", "opak"):
                    lg["opaklik"] = 1.0
                done.append(f"logo: {Path(lg['dosya']).name} ({editor.KONUM_AD[lg['konum']]})")
            else:
                done.append("logo için önce soldaki Görseller klasörüne bir PNG ekle")

    # ------------------------------------------------ yazı animasyonu / stili (var olan yazılara)
    if not text_mode and not it["sfx"] and s["yazilar"] and _has(t, "yazilari", "yazilara", "yaziyi", "yaziya", "yazilar",
                                                                 "son yazi", "basliklar"):
        anim = next((k for words, k in ANIM_WORDS if _has(t, *words)), None)
        sty = next((k for words, k in STYLE_WORDS if _has(t, *words)), None)
        if _has(t, "animasyon") and not anim:
            anim = "pop"
        targets = [s["yazilar"][-1]] if _has(t, "yaziyi", "yaziya", "son yazi") else s["yazilar"]
        for y in targets:
            if anim:
                y["animasyon"] = anim
            if sty:
                y["stil"] = sty
        if anim or sty:
            parts = ([editor.ANIM_AD[anim]] if anim else []) + ([f"{sty} stili"] if sty else [])
            done.append(f"{len(targets)} yazı: {', '.join(parts)}")

    # ------------------------------------------------ 3.4: hız rampası
    if it["rampa_rm"]:
        for i in (refs or range(len(clips))):
            clips[i]["rampa"] = "yok"
        done.append("hız rampası kaldırıldı")
    elif it["rampa"] and clips:
        tg = refs or range(len(clips))
        for i in tg:
            clips[i]["rampa"] = it["rampa"]
        who = ", ".join(f"{i + 1}." for i in refs) + " klip" if refs else "tüm klipler"
        done.append(f"hız rampası: {editor.RAMPA_AD[it['rampa']]} ({who})")

    # ------------------------------------------------ müzik kütüphanesi
    if it["muzik_lib"] and not it["beat"] and not it["sablon"] and not neg:
        s["muzik"]["dosya"] = muzik.PREFIX + it["muzik_lib"]
        s["ses"]["ducking"] = True                    # konuşmada müzik kısılsın
        if s["muzik"]["seviye"] == editor.DEFAULT["muzik"]["seviye"] and s["klipler"]:
            s["muzik"]["seviye"] = 0.4
        done.append(f"müzik: {muzik.name(s['muzik']['dosya'])} (hazır kütüphaneden)")

    # ------------------------------------------------ şablon
    if it["sablon"] and clips:
        has_music = bool(s["muzik"]["dosya"]) and not s["muzik"]["dosya"].startswith(muzik.PREFIX)
        new = sablonlar.apply(s, it["sablon"], [dur_of(c["yol"]) for c in clips], has_music)
        s.clear()
        s.update(new)
        clips = s["klipler"]
        done.append(f"{sablonlar.SABLONLAR[it['sablon']][0]} şablonu uygulandı ({sablonlar.SABLONLAR[it['sablon']][1]})")

    # ------------------------------------------------ çıkartmalar
    if it["cikartma_rm"]:
        s["cikartmalar"] = [c for c in s["cikartmalar"] if it["cikartma"] and c["ad"] != it["cikartma"]] if it["cikartma"] else []
        done.append("çıkartmalar kaldırıldı")
    elif it["cikartma"]:
        lay2, total2 = editor.layout(s, [dur_of(c["yol"]) for c in clips]) if clips else ([], 0.0)
        ad = it["cikartma"]
        dur = 3.0 if ad in ("geri_sayim", "abone") else 2.5
        nsec = re.search(NUM + r"\s*(?:sn|saniye)\w*\s*(?:geri|sayim|boyunca)", t)
        if ad == "geri_sayim" and nsec:
            dur = max(1.0, min(10.0, _num(nsec[1])))
        if rng:
            b, e = rng
        elif at is not None and not (ad == "geri_sayim" and nsec):
            b, e = at, at + dur
        elif _has(t, "basa", "basta", "baslangic"):
            b, e = 0.0, dur
        elif _has(t, "sona", "sonda", "bitis") or ad == "abone" and not _has(t, "simdi", "burada", "buraya"):
            b, e = max(0.0, total2 - dur - (0.3 if ad == "abone" else 0)), total2
        else:
            b, e = now, now + dur
        konum = next((k for w, k in TEXT_POS if _has(t, w)), "alt" if ad == "abone" else "orta")
        quoted = re.search(r"[\"“”'‘’«](.+?)[\"“”'‘’»]", raw)
        boyut = 32 if _has(t, "buyuk") else 15 if _has(t, "kucuk") else (40 if ad == "abone" else 22)
        anim = "zipla" if _has(t, "zipla", "ziplayan") else "salla" if _has(t, "sallan", "salla") else \
            "yok" if _has(t, "animasyonsuz", "sabit") else "pop"
        s["cikartmalar"].append({"ad": ad, "bas": round(b, 2), "son": round(e, 2), "konum": konum, "x": -1, "y": -1,
                                 "boyut": boyut, "animasyon": anim, "metin": quoted.group(1) if quoted else ""})
        name = "⏱ Geri sayım" if ad == "geri_sayim" else cikartma.CIKARTMALAR[ad][0]
        done.append(f"{name} ({b:g}–{e:g} sn, {editor.YAZI_KONUM_AD[konum]})")

    # ------------------------------------------------ ilerleme çubuğu
    if it["ilerleme"]:
        il = s["ilerleme"]
        il["aktif"] = not neg or _has(t, "ekle")
        if _has(t, "uste", "ustte", "yukari"):
            il["konum"] = "ust"
        elif _has(t, "alta", "altta", "asagi"):
            il["konum"] = "alt"
        from .edit_commands import COLOR_WORDS
        for w, c in COLOR_WORDS.items():
            if _has(t, w):
                il["renk"] = c
        if _has(t, "kalin"):
            il["kalinlik"] = 18
        elif _has(t, "ince"):
            il["kalinlik"] = 6
        done.append("ilerleme çubuğu " + ("açık" if il["aktif"] else "kapalı"))

    # ------------------------------------------------ var olan yazının konumu
    if it["yazi_konum"] and s["yazilar"]:
        targets = s["yazilar"] if _has(t, "yazilari", "tum yazi", "butun yazi") else [s["yazilar"][-1]]
        for y in targets:
            y["konum"], y["x"], y["y"] = it["yazi_konum"], -1, -1
        done.append(f"{len(targets)} yazı {editor.YAZI_KONUM_AD[it['yazi_konum']]} konuma taşındı")

    # ------------------------------------------------ kapak
    if it["kapak"] and clips and not neg:
        action = "kapak"

    # ------------------------------------------------ klip böl / kare dondur / hook
    tt = at if at is not None else now
    if (it["bol"] or it["dondur"]) and clips:
        try:
            if it["dondur"]:
                m = re.search(r"(?<![\d.])(\d+(?:[.,]\d+)?)\s*(?:sn|saniye)(?!\s*(?:de|da|den|dan|ye|ya|ta|te)\b)(?!de|da|den|dan|ye|ya|ta|te)", t)
                sure = float(m[1].replace(",", ".")) if m else 2.0
                new, ci = editor.freeze_at(s, durs, tt, max(0.3, min(10.0, sure)))
                done.append(f"{editor._t(tt)} anındaki kare {sure:g} sn donduruldu")
            else:
                new, ci = editor.split_at(s, durs, tt)
                done.append(f"{ci + 1}. klip {editor._t(tt)} anından ikiye bölündü")
            s["klipler"] = new["klipler"]
            clips = s["klipler"]
            durs = [dur_of(c["yol"]) for c in clips]
            lay, total = editor.layout(s, durs)
        except RuntimeError as e:
            done.append(str(e).rstrip("."))
    if it["hook"] and clips:
        new, best = smart.hook(s, dur_of, 2.5)
        if best:
            s["klipler"] = new["klipler"]
            done.append(f"en çarpıcı an ({best['ci'] + 1}. klip, {best['a']:g}–{best['b']:g} sn) başa kondu (hook)")
        else:
            done.append("öne çıkan bir an bulunamadı")

    # ------------------------------------------------ sansür
    if it["sansur_rm"] or (it["sansur"] and neg and not _has(t, "ekle", "koy", "yap", "plaka", "yuz", "logo", "marka", "isim",
                                                             "numara", "bant", "gizle", "bulanik", "pikselle")):
        s["sansurler"] = []
        done.append("sansürler kaldırıldı")
    elif it["sansur"] and clips:
        if rng and not _has(t, *WHOLE_VIDEO):
            b0, e0 = rng
        elif at is not None and not _has(t, *WHOLE_VIDEO):
            b0, e0 = at, min(total, at + 3.0)
        else:                                         # zaman söylenmediyse ya da "video boyunca": tüm video
            b0, e0 = 0.0, round(total, 2)
        k = it["sansur_n"]
        w = 0.3 if k == 1 else 0.22
        xs = [0.35] if k == 1 else [0.08 + i * (0.84 - w) / (k - 1) for i in range(k)]
        an = round(min(e0, b0 + min(1.0, (e0 - b0) / 4)), 2)       # ilk karede nesne henüz görünmeyebilir
        for x, nm in zip(xs, _censor_names(raw, k)):
            s["sansurler"].append({"bas": b0, "son": e0, "x": round(x, 3), "y": 0.32, "w": w, "h": 0.22,
                                   "tip": it["sansur"], "takip": True, "an": an, "oto": True, "ad": nm})
        ad = editor.SANSUR_AD[it["sansur"]].lower()
        sure = "tüm video boyunca" if b0 == 0 and e0 >= total - 0.05 else f"{b0:g}–{e0:g} sn"
        from . import ai as _ai
        nasil = ("kareye bakıp nesneleri kendim bulacağım" if _ai.available() else
                 "nesneleri videodaki hareketten tahmin edip yerleştireceğim")
        done.append(f"{str(k) + ' ' if k > 1 else ''}{ad} sansür kutusu eklendi ({sure}): "
                    f"{', '.join(x['ad'] for x in s['sansurler'][-k:])}. Kutuları {nasil}, sonra nesneyi video boyunca "
                    f"takip edecekler. Yanlış yere oturursa ⚡ Canlı önizlemede ✏ Kutu çiz ile nesnenin etrafına çiz "
                    f"ya da kutuyu sürükle")

    # ------------------------------------------------ ses netliği, renk, kadraj
    if it["netlik"]:
        s["ses"]["netlik"] = not neg
        done.append("podcast sesi (netlik) " + ("açık" if s["ses"]["netlik"] else "kapalı"))
    if it["lut"]:
        if neg:
            s["renk"]["lut"] = ""
            done.append("LUT kaldırıldı")
        else:
            key = it["lut"]
            if key == "?":
                user = [x for x in lut.catalog() if x.get("kullanici")]
                named = [x for x in user if _norm(Path(x["anahtar"]).stem) in scan]
                key = (named or user or [{"anahtar": lut.PREFIX + "teal_orange"}])[0]["anahtar"]
            s["renk"]["lut"] = key
            m = re.search(r"%\s*(\d+)|(\d+)\s*%", raw)
            if m:
                s["renk"]["lut_guc"] = min(1.0, int(m[1] or m[2]) / 100)
            done.append(f"LUT: {lut.name(key)}")
    if it["renk_esitle"]:
        s["renk_esitle"] = not neg
        done.append("klip renkleri " + ("eşitlendi" if s["renk_esitle"] else "eşitleme kapalı"))
    if it["takip"]:
        if neg:
            s["format"]["dolgu"] = "bulanik"
            done.append("akıllı kadraj kapalı")
        else:
            s["format"]["dolgu"] = "takip"
            if s["format"]["oran"] == "orijinal":
                s["format"]["oran"] = "9:16"
            done.append(f"akıllı kadraj: {s['format']['oran']} formatında kadraj konuyu takip ediyor")
    if it["srt"]:
        action = "srt"
    if it["kuyruk"]:
        action = "kuyruk"

    # ------------------------------------------------ kalite / çoklu dışa aktarma
    if it["quality"]:
        s["cikis"]["kalite"] = it["quality"]
        done.append("dışa aktarma kalitesi: " + {"taslak": "taslak (hızlı, 720p)", "normal": "normal (1080p)",
                                                  "yuksek": "yüksek (en iyi, 4K'ya kadar)"}[it["quality"]])
    if it["multi"]:
        action = "kaydet_hepsi"
    return action


def text_extras(t, y):
    """Yeni eklenen yazıya animasyon / stil uygular."""
    anim = next((k for words, k in ANIM_WORDS if _has(t, *words)), None)
    sty = next((k for words, k in STYLE_WORDS if _has(t, *words)), None)
    if anim:
        y["animasyon"] = anim
    if sty:
        y["stil"] = sty
    return anim, sty

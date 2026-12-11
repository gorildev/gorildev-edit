"""API anahtarı olmadan çalışan Türkçe komut çözücü (kural tabanlı)."""
import copy
import re

_TR = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _norm(t):
    t = t.replace("I", "ı").replace("İ", "i").lower()
    return t.translate(_TR)


def _has(t, *words):
    return any(re.search(r"(?<![a-z0-9])" + re.escape(w), t) for w in words)


def parse_command(command, style):
    s = copy.deepcopy(style)
    raw = command.strip()
    t = _norm(raw)
    done = []
    neg = _has(t, "kapat", "kaldir", "istemiyorum", "olmasin", "yok et", "iptal", "sil")

    # Yazı: tırnak içindeki metin
    q = re.search(r"[\"“”'‘’](.+?)[\"“”'‘’]", raw)
    if q and _has(t, "yazi", "metin", "text", "baslik") and not _has(t, "altyazi"):
        s["yazi"].update({"aktif": True, "metin": q.group(1)})
        done.append(f'yazı eklendi: "{q.group(1)}"')
        for k, w in (("ust", ("ustte", "uste", "yukari")), ("orta", ("ortada", "ortaya")), ("alt", ("altta", "alta", "asagi"))):
            if _has(t, *w):
                s["yazi"]["konum"] = k
    elif _has(t, "yazi", "metin") and neg and not _has(t, "altyazi"):
        s["yazi"]["aktif"] = False
        done.append("yazı kaldırıldı")

    # Süre
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(sn|saniye|san)", t)
    m2 = re.search(r"(\d+(?:[.,]\d+)?)\s*(dk|dakika)", t)
    if m and not _has(t, "klip", "plan", "kesim"):
        s["hedef_sure"] = float(m.group(1).replace(",", "."))
        done.append(f"süre {s['hedef_sure']:g} sn")
    elif m2:
        s["hedef_sure"] = float(m2.group(1).replace(",", ".")) * 60
        done.append(f"süre {s['hedef_sure']:g} sn")
    elif m and _has(t, "klip", "plan", "kesim"):
        v = float(m.group(1).replace(",", "."))
        s["klip_min"], s["klip_max"] = max(0.2, v * 0.75), v * 1.25
        done.append(f"planlar ~{v:g} sn")

    # Tempo
    if _has(t, "cok hizli", "daha hizli", "hizli kes", "enerjik", "tempolu", "hizlandir", "seri"):
        s["klip_min"], s["klip_max"] = max(0.2, s["klip_min"] * 0.6), max(0.4, s["klip_max"] * 0.6)
        s["vurus_basina_kesim"] = max(1, s["vurus_basina_kesim"] // 2)
        done.append("tempo hızlandı")
    elif _has(t, "yavas", "sakin", "daha uzun", "rahat"):
        s["klip_min"], s["klip_max"] = s["klip_min"] * 1.6, s["klip_max"] * 1.6
        s["vurus_basina_kesim"] = min(16, s["vurus_basina_kesim"] * 2)
        done.append("tempo yavaşladı")
    if _has(t, "agir cekim", "slow motion", "slowmo", "slow mo"):
        s["agir_cekim"] = not neg
        done.append("ağır çekim " + ("kapalı" if neg else "açık"))
    if _has(t, "ritim", "beat", "vurus", "muzige gore"):
        s["ritme_kes"] = not neg
        done.append("ritme göre kesim " + ("kapalı" if neg else "açık"))

    # Oran
    for k, words in (("9:16", ("9:16", "dikey", "reels", "tiktok", "shorts", "story")),
                     ("16:9", ("16:9", "yatay", "youtube")), ("1:1", ("1:1", "kare")), ("4:5", ("4:5",))):
        if _has(t, *words):
            s["en_boy"] = k
            done.append(f"oran {k}")
            break

    # Geçişler
    trans = [("karisik", ("karisik gecis", "farkli gecis", "her gecis farkli")), ("flash", ("flas", "flash", "beyaz gecis", "beyaz parlama")),
             ("glitch", ("glitch", "bozulma")), ("zoom", ("zoom gecis", "zoom transition")),
             ("kaydirma", ("kaydirma", "whip", "slide", "kayma gecis")), ("karartma", ("karartma", "siyaha")),
             ("fade", ("fade", "yumusak gecis", "solma", "crossfade")), ("kesme", ("gecis olmasin", "gecis yok", "duz kes", "gecissiz"))]
    for k, words in trans:
        if _has(t, *words):
            s["gecis"] = k
            done.append(f"geçiş: {k}")
            break

    # Renk
    presets = [("siyah_beyaz", ("siyah beyaz", "siyah-beyaz", "black and white")), ("sinematik", ("sinematik", "cinematic", "film gibi")),
               ("vintage", ("vintage", "retro", "eski")), ("sicak", ("sicak", "turuncu", "gun batimi")),
               ("soguk", ("soguk", "mavi ton")), ("canli", ("canli", "renkli", "doygun")), ("soluk", ("soluk", "mat", "pastel"))]
    for k, words in presets:
        if _has(t, *words):
            s["renk"]["hazir"] = k
            done.append(f"renk: {k.replace('_', ' ')}")
            break
    if _has(t, "renk") and _has(t, "normal", "sifirla", "dogal"):
        s["renk"].update({"hazir": "yok", "parlaklik": 0, "kontrast": 1, "doygunluk": 1, "sicaklik": 6500})
        done.append("renkler doğal")
    if _has(t, "parlak", "aydinlik"):
        s["renk"]["parlaklik"] = min(0.3, s["renk"]["parlaklik"] + 0.06)
        done.append("daha parlak")
    if _has(t, "karanlik", "koyu"):
        s["renk"]["parlaklik"] = max(-0.3, s["renk"]["parlaklik"] - 0.06)
        done.append("daha koyu")
    if _has(t, "kontrast"):
        s["renk"]["kontrast"] = 1.0 if neg else min(2, s["renk"]["kontrast"] + 0.15)
        done.append("kontrast ayarlandı")
    if _has(t, "vinyet", "kenarlar karanlik"):
        s["renk"]["vinyet"] = not neg
        done.append("vinyet " + ("kapalı" if neg else "açık"))

    # Efektler
    fx = [("zoom_vurus", ("zoom", "yakinlas")), ("titreme", ("titreme", "sarsinti", "shake")),
          ("rgb_kayma", ("rgb", "kromatik", "chromatic")), ("parlama", ("glow", "parlama", "isilti")),
          ("film_grenli", ("gren", "grain", "kumlu")), ("sinema_seridi", ("serit", "bant", "letterbox"))]
    for k, words in fx:
        if _has(t, *words) and not (k == "zoom_vurus" and "zoom gecis" in t):
            s["efektler"][k] = not neg
            done.append(f"{k.replace('_', ' ')} " + ("kapalı" if neg else "açık"))
    if _has(t, "efekt") and _has(t, "hepsini kapat", "tum efekt", "butun efekt") and neg:
        for k in s["efektler"]:
            s["efektler"][k] = False
        done.append("tüm efektler kapalı")

    # Altyazı
    if _has(t, "altyazi", "subtitle", "caption", "yaziya dok"):
        s["altyazi"]["aktif"] = not neg
        done.append("otomatik altyazı " + ("kapalı" if neg else "açık"))
        if _has(t, "kelime kelime", "tek kelime"):
            s["altyazi"]["mod"] = "kelime"
        elif _has(t, "cumle", "satir"):
            s["altyazi"]["mod"] = "cumle"
        for k, w in (("ust", ("ustte", "uste", "yukari")), ("orta", ("ortada", "ortaya")), ("alt", ("altta", "alta", "asagi"))):
            if _has(t, *w):
                s["altyazi"]["konum"] = k
        for name in ("sari", "kirmizi", "yesil", "turuncu", "pembe", "mor"):
            if _has(t, name):
                s["altyazi"]["vurgu"] = name
        if _has(t, "kucuk harf"):
            s["altyazi"]["buyuk_harf"] = False
        elif _has(t, "buyuk harf"):
            s["altyazi"]["buyuk_harf"] = True

    # Ses
    if _has(t, "sesi kapat", "orijinal sesi kapat", "sessiz", "sadece muzik"):
        s["ses"]["orijinal_ses"] = False
        done.append("orijinal ses kapalı")
    elif _has(t, "sesi ac", "orijinal ses"):
        s["ses"]["orijinal_ses"] = True
        done.append("orijinal ses açık")

    # Seçim
    if _has(t, "sirayla", "sirali", "kronolojik"):
        s["klip_secimi"] = "sirali"
        done.append("klipler sıralı")
    elif _has(t, "rastgele", "karistir"):
        s["klip_secimi"] = "rastgele"
        done.append("klipler rastgele")
    elif _has(t, "en hareketli", "aksiyon"):
        s["klip_secimi"] = "hareket"
        done.append("en hareketli anlar")

    render = _has(t, "editle", "edit yap", "videoyu yap", "uygula", "render", "olustur", "basla", "hazirla")
    if done:
        reply = "Tamam: " + ", ".join(done) + "."
    elif render:
        reply = "Tamam, mevcut stille editliyorum."
    else:
        reply = ("Bu komutu tam anlayamadım. Örnek: \"daha hızlı kes, flash geçiş, siyah beyaz, 15 saniye, "
                 "yazı 'YAZ 2026' altta, editle\". (Ayarlardan Claude API anahtarı eklersen serbest konuşabilirsin.)")
    return s, reply, render

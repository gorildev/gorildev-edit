"""Video Düzenle modu için Türkçe komut çözücü (API anahtarı olmadan çalışır).

Örnekler: "ilk 3 saniyeyi sil", "10 ile 15 saniye arasını çıkar", "2 kat hızlandır", "sağa döndür",
"9:16 yap", "siyah beyaz yap", "sesi kapat", "müzik ekle", "başa 'Merhaba' yazısı ekle", "kaydet".
"""
import copy
import re
from pathlib import Path

from . import editor, edit_extra, cikartma
from .local_ai import _norm, _has

NUM = r"(\d+(?:[.,]\d+)?)"
# "1:05", "1 dk 5 sn", "1 dakika", "5 sn", "5. saniye", "5"
TIME = r"(\d+:\d{1,2}(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:dk|dakika)(?:\s*\d+(?:[.,]\d+)?\s*(?:sn|saniye|san)?)?|\d+(?:[.,]\d+)?)"


def _num(s):
    return float(s.replace(",", "."))


def _time(s):
    s = s.strip()
    if ":" in s:
        m, sec = s.split(":", 1)
        return int(m) * 60 + _num(sec)
    m = re.match(r"(\d+(?:[.,]\d+)?)\s*(?:dk|dakika)(?:\s*(\d+(?:[.,]\d+)?))?", s)
    if m:
        return _num(m[1]) * 60 + (_num(m[2]) if m[2] else 0)
    return _num(re.match(r"\d+(?:[.,]\d+)?", s)[0])


def _range(t):
    """'10 ile 15 arası', '10-15', '10. saniyeden 15. saniyeye', '0:10 - 0:20' gibi aralıkları bulur."""
    sep = (r"\.?\s*(?:sn|saniye|san)?(?:'?(?:den|dan|ten|tan|inci|nci|uncu|ncu))?\s*"
           r"(?:ile|ve|-|–|dan|den|ten|tan|'?(?:den|dan|ten|tan)|ila)\s*")
    m = re.search(TIME + sep + TIME + r"\.?\s*(?:sn|saniye|san)?\S*\s*(?:ye|ya|e|a|'?ye|'?ya|'?e|'?a)?\s*(?:kadar|arasi|arasin|arasindaki|araligi)?", t)
    if m:
        a, b = _time(m[1]), _time(m[2])
        if b > a:
            return a, b
    return None


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


COLOR_WORDS = {"beyaz": "beyaz", "sari": "sari", "kirmizi": "kirmizi", "mavi": "#2E9BFF", "yesil": "yesil",
               "siyah": "siyah", "turuncu": "turuncu", "pembe": "pembe", "mor": "mor"}


ORDINAL = {"birinci": 0, "ilk": 0, "ikinci": 1, "ucuncu": 2, "dorduncu": 3, "besinci": 4, "altinci": 5,
           "yedinci": 6, "sekizinci": 7, "dokuzuncu": 8, "onuncu": 9}
CLIPW = r"(?:klip|klib|video|parca|sahne)\w*"
TRANS_WORDS = ((("fade", "solarak", "yumusak", "erime"), "fade"), (("flash", "flas", "beyaz", "parlama"), "flash"),
               (("zoom", "yakinlasarak"), "zoom"), (("kaydirma", "kayarak", "slide", "whip", "kaydir"), "kaydirma"),
               (("karartma", "siyaha", "kararak"), "karartma"), (("glitch", "bozulma"), "glitch"),
               (("duz kesme", "kesme gecis", "gecisleri kaldir", "gecis olmasin", "gecissiz", "gecisi kaldir"), "kesme"))


def _clip_refs(t, s, n):
    """Komutta geçen klip numaralarını bulur ve komuttan çıkarır. Dönüş: (indeksler, temizlenmiş metin)."""
    refs = []

    def take(i, m):
        nonlocal t
        if 0 <= i < n:
            refs.append(i)
        t = t[:m.start()] + " " + t[m.end():]
    while True:
        m = (re.search(r"(\d+)\s*\.?\s*(?:ve|ile|,)\s*(\d+)\s*\.?\s*" + CLIPW, t))
        if not m:
            break
        refs += [i for i in (int(m[1]) - 1, int(m[2]) - 1) if 0 <= i < n]
        t = t[:m.start()] + " " + t[m.end():]
    while True:
        m = re.search(r"(\d+)\s*\.?\s*(?:'?(?:inci|nci|uncu|ncu|nci))?\s*" + CLIPW, t)
        if not m:
            break
        take(int(m[1]) - 1, m)
    while True:
        m = re.search(r"\b(" + "|".join(ORDINAL) + r")\s+" + CLIPW, t)
        if not m:
            break
        take(ORDINAL[m[1]], m)
    while True:
        m = re.search(r"\b(?:son|sonuncu|en son)\s+" + CLIPW, t)
        if not m:
            break
        take(n - 1, m)
    return refs, t


def _stem_in(t, path):
    st = _norm(Path(path).stem)
    if len(st) < 3:
        return False
    variants = {st, st.replace("_", " "), st.replace("-", " ")}
    return any(v in t for v in variants)


def parse(command, st, dur_of, music_files, videos=(), secili=0, gorseller=(), simdi=None):
    """Komutu duruma uygular. Dönüş: (yeni_durum, cevap, eylem) — eylem: None / 'onizle' / 'kaydet' / 'geri' / 'ileri'.

    dur_of(yol) -> klibin kaynak süresi. videos: projeye eklenebilecek videolar (veri klasörüne göre yol).
    secili: arayüzde seçili klibin sırası (zaman komutları başka klip belirtilmezse ona uygulanır).
    """
    s = copy.deepcopy(st)
    raw = cikartma.emoji_kelime(command.strip())
    t0 = _norm(raw)
    done = []
    action = None

    if re.fullmatch(r"\s*(geri al|geri|undo)\s*[.!]*", t0) or (
            re.search(r"(?:^|\s)geri al\s*[.!]*$", t0) and len(t0.split()) <= 5
            and not _has(t0, "kesim", "kirp", "yazi", "hiz", "renk", "efekt", "filtre")):
        return s, "Son değişikliği geri aldım.", "geri"
    if re.fullmatch(r"\s*(ileri al|yinele|redo)\s*[.!]*", t0):
        return s, "Geri aldığımı tekrar uyguladım.", "ileri"
    if _has(t0, "her seyi sifirla", "hepsini sifirla", "tumunu sifirla", "bastan basla", "orijinale don", "orijinal hal"):
        fresh = copy.deepcopy(editor.DEFAULT)
        fresh["klipler"] = [editor.normalize_clip(c["yol"]) for c in s["klipler"]]
        return fresh, "Tüm düzenlemeleri sıfırladım (klipler duruyor, ayarları orijinal haline döndü).", None

    quoted = re.search(r"[\"“”'‘’«](.+?)[\"“”'‘’»]", raw)
    text_mode = quoted and _has(t0, "yazi", "metin", "baslik", "text", "yaz") \
        and not _has(t0, "kapak", "thumbnail", "balon", "emoji", "cikartma", "sticker", "altyazi", "alt yazi")
    scan = _norm(raw.replace(quoted.group(0), " ")) if quoted else t0   # tırnak içi metin komut sayılmasın

    clips = s["klipler"]
    n = len(clips)
    refs, t = _clip_refs(scan, s, n)
    ref = refs[0] if refs else None
    it = edit_extra.intents(t, bool(text_mode))
    new_any = any(it[k] for k in it if k not in ("quality", "multi"))
    sound_new = any(it[k] for k in ("sfx", "sfx_rm", "voice", "voice_rm", "norm", "duck", "gecis_sesi", "sil"))
    neg = _has(t, "kapat", "kaldir", "istemiyorum", "olmasin", "iptal", "geri al", "sifirla", "cikar", "sil")
    cut_words = ("sil", "kes", "cikar", "at ", "at.", "atla", "kaldir", "gitsin", "olmasin")
    is_cut = _has(t, *cut_words) or t.rstrip().endswith(" at")
    has_time = bool(re.search(r"\d", t))

    def label(i):
        return f"{i + 1}. klip ({Path(clips[i]['yol']).name})"

    # ------------------------------------------------ klip ekleme / çıkarma / sıralama
    add_verb = _has(t, "ekle", "koy", "birlestir", "ardina", "arkasina", "pesine", "getir", "yanina")
    if add_verb and not text_mode and not (it["layer"] or it["logo"] or it["sfx"] or it["vfx"] or it["gecis_sesi"]
                                           or it["cikartma"] or it["sablon"] or it["ilerleme"] or it["kapak"]
                                           or it["muzik_lib"] or it["rampa"] or it["hook"] or it["sansur"]
                                           or it["dondur"] or it["bol"] or it["lut"] or it["takip"] or it["kuyruk"]):
        pos = n
        g0 = clips[1]["gecis"] if n > 1 else "kesme"       # yeni klipler mevcut geçişi alsın

        def newclip(v):
            c = editor.normalize_clip(v)
            c["gecis"] = g0
            return c
        mp = re.search(r"(\d+)\s*\.?\s*" + CLIPW + r"\s*(?:ten|tan|den|dan)?\s*(?:sonra|sonrasina|arkasina|ardina)", scan)
        mb = re.search(r"(\d+)\s*\.?\s*" + CLIPW + r"\s*(?:ten|tan|den|dan)?\s*(?:once|oncesine|onune)", scan)
        if _has(t, "basa", "en basa", "bastan", "onune", "en one"):
            pos = 0
        elif mp:
            pos = min(n, int(mp[1]))
        elif mb:
            pos = max(0, int(mb[1]) - 1)
        if _has(t, "tum videolari", "butun videolari", "hepsini birlestir", "videolari birlestir", "hepsini ekle",
                "tum ham", "butun ham", "hepsini bir video"):
            have = {c["yol"] for c in clips}
            new = [v for v in videos if "2_Ham_Videolar" in v and v not in have]
            for k, v in enumerate(new):
                clips.insert(pos + k, newclip(v))
            done.append(f"{len(new)} video eklendi" if new else "eklenecek yeni ham video yok")
        else:
            found = [v for v in videos if _stem_in(scan, v)]
            # aynı adlı ham ve çıktı varsa ham videoyu tercih et
            found.sort(key=lambda v: "2_Ham_Videolar" not in v)
            seen, pick = set(), []
            for v in found:
                if Path(v).stem not in seen:
                    seen.add(Path(v).stem)
                    pick.append(v)
            for k, v in enumerate(pick):
                clips.insert(pos + k, newclip(v))
                done.append(f"{Path(v).name} {'başa' if pos == 0 else ('sona' if pos + k == len(clips) - 1 else f'{pos + k + 1}. sıraya')} eklendi")
        n = len(clips)

    if refs and not done:
        if len(refs) >= 2 and _has(t, "yer", "degistir", "takas"):
            a, b = refs[0], refs[1]
            clips[a], clips[b] = clips[b], clips[a]
            done.append(f"{a + 1}. ve {b + 1}. klibin yeri değişti")
        elif _has(t, "kopyala", "cogalt", "tekrarla", "iki kere", "2 kere", "bir daha"):
            clips.insert(ref + 1, {**copy.deepcopy(clips[ref]), "id": editor.new_id()})
            done.append(f"{label(ref)} kopyalandı")
        elif _has(t, "basa al", "en basa", "basa tasi", "one al", "basa koy"):
            clips.insert(0, clips.pop(ref))
            done.append(f"{ref + 1}. klip başa alındı")
        elif _has(t, "sona al", "en sona", "sona tasi", "sona koy", "arkaya al"):
            clips.append(clips.pop(ref))
            done.append(f"{ref + 1}. klip sona alındı")
        elif re.search(r"(\d+)\s*\.?\s*(?:siraya|sira)", t):
            to = int(re.search(r"(\d+)\s*\.?\s*(?:siraya|sira)", t)[1]) - 1
            to = max(0, min(n - 1, to))
            clips.insert(to, clips.pop(ref))
            done.append(f"{ref + 1}. klip {to + 1}. sıraya taşındı")
        elif is_cut and not has_time and not new_any and not _has(t, "ses", "gecis", "hiz", "renk", "yazi", "muzik"):
            for i in sorted(set(refs), reverse=True):
                gone = clips.pop(i)
                done.append(f"{i + 1}. klip ({Path(gone['yol']).name}) çıkarıldı")
            n = len(clips)
            refs, ref = [], None
            if not clips:
                done.append("projede klip kalmadı, soldan video ekle")
    n = len(clips)

    # ------------------------------------------------ geçişler
    if n > 1 and _has(t, "gecis", "arasina", "aralarina", "klipler arasi", "gecisler"):
        kind = None
        for words, k in TRANS_WORDS:
            if _has(t, *words):
                kind = k
                break
        if it["vfx"] and _has(t, "efekt", "ani zoom", "punch", "zoom vurus", "vurus zoom", "hizli zoom", "beyaz flas",
                              "flas ver", "flas at", "sallan") or it["sfx"] or it["gecis_sesi"]:   # "geçişlere zoom efekti" -> efekt
            kind = None
        sec = re.search(NUM + r"\s*(?:sn|saniye)", t)
        if kind or sec:
            if len(refs) >= 2:                   # "2. ile 3. klip arası" -> 3. klibe giriş
                targets = [max(refs[0], refs[1])]
            elif refs:                           # "3. klibe flash geçiş" -> 3. klibe giriş
                targets = [ref if ref > 0 else 1]
            else:
                targets = list(range(1, n))
            for i in targets:
                if i < n:
                    if kind:
                        clips[i]["gecis"] = kind
                    if sec:
                        clips[i]["gecis_suresi"] = _clip(_num(sec[1]), 0.1, 2)
            where = "tüm klipler arasına" if len(targets) == n - 1 else ", ".join(f"{i}→{i + 1}" for i in targets)
            done.append(f"geçiş ({editor.GECIS_AD[kind] if kind else 'süre'}{f' {_num(sec[1]):g} sn' if sec else ''}): {where}")

    # ------------------------------------------------ zaman: kırpma / silme (klibe göre)
    keep_words = ("kalsin", "birak", "tut", "sadece", "yalnizca", "sakla", "al ")
    if not text_mode and n and not (done and not has_time) and not new_any:
        m_first = re.search(r"(?:ilk|bastaki|bastan|basindan|basindaki|bastan itibaren)\s+" + TIME + r"\s*(?:sn|saniye|san)?", t)
        m_last = re.search(r"(?:son|sondaki|sondan|sonundaki|sonundan)\s+" + TIME + r"\s*(?:sn|saniye|san)?", t)
        rng = _range(t)
        m_len = re.search(TIME + r"\s*(?:sn|saniye|san|dk|dakika)\S*\s*(?:ya|ye|a|e)?\s*(?:kisalt|olsun|yap|uzunlugunda|lik yap|lik olsun)", t)
        sel = ref if ref is not None else min(max(0, secili), n - 1)
        pre = f"{sel + 1}. klip: " if n > 1 else ""

        def bounds(c):
            d = dur_of(c["yol"])
            b = c["kes"]["bas"]
            return b, (c["kes"]["son"] if c["kes"]["son"] > b else d), d
        if rng and _has(t, *keep_words) and not _has(t, "sil", "cikar", "at "):
            clips[sel]["kes"] = {"bas": rng[0], "son": rng[1]}
            done.append(f"{pre}sadece {rng[0]:g}–{rng[1]:g} sn arası kaldı")
        elif rng and is_cut:
            clips[sel]["silinenler"].append([rng[0], rng[1]])
            done.append(f"{pre}{rng[0]:g}–{rng[1]:g} sn arası çıkarıldı")
        elif m_first and is_cut:
            i = ref if ref is not None else 0
            c, v = clips[i], _time(m_first[1])
            b, e, _ = bounds(c)
            c["kes"]["bas"] = round(min(b + v, max(b, e - 0.2)), 3)
            done.append(f"{f'{i + 1}. klip: ' if n > 1 else ''}baştan {v:g} sn kesildi")
        elif m_last and is_cut:
            i = ref if ref is not None else n - 1
            c, v = clips[i], _time(m_last[1])
            b, e, d = bounds(c)
            if d:
                c["kes"]["son"] = round(max(b + 0.2, e - v), 3)
                done.append(f"{f'{i + 1}. klip: ' if n > 1 else ''}sondan {v:g} sn kesildi")
        elif m_len and not _has(t, "hiz", "yazi"):
            v = _time(m_len[1])
            durs = [dur_of(c["yol"]) for c in clips]
            excess = editor.output_duration(s, durs) - v
            if excess <= 0.01:
                done.append(f"video zaten {editor.output_duration(s, durs):.1f} sn, kısaltmaya gerek yok")
            for i in range(n - 1, -1, -1):          # fazlalığı sondaki kliplerden kes
                if excess <= 0.01:
                    break
                c = clips[i]
                b, e, _ = bounds(c)
                L = editor.clip_length(c, durs[i])
                cut = min(excess, max(0.0, L - 0.3))
                if cut > 0:
                    c["kes"]["son"] = round(e - cut * c["hiz"], 3)
                    excess -= cut
            if not done or not done[-1].startswith("video zaten"):
                done.append(f"video {v:g} sn'ye kısaltıldı")
        m_from = re.search(TIME + r"\.?\s*(?:sn|saniye|san)?\S*\s*(?:den|dan|ten|tan)\s+(?:sonrasi|sonrasini|sonrasindaki|itibaren)", t)
        m_until = re.search(TIME + r"\.?\s*(?:sn|saniye|san)?\S*\s*(?:ye|ya|e|a)?\s*kadar(?:ki|ini|ı)?", t)
        if not done and m_from and is_cut:
            clips[sel]["kes"]["son"] = _time(m_from[1])
            done.append(f"{pre}{_time(m_from[1]):g}. saniyeden sonrası kesildi")
        elif not done and m_until and is_cut and not rng:
            clips[sel]["kes"]["bas"] = _time(m_until[1])
            done.append(f"{pre}{_time(m_until[1]):g}. saniyeye kadarki kısım kesildi")
        if _has(t, "kesimleri sifirla", "kirpmayi geri", "kirpmayi kaldir", "tamamini geri", "kesimleri kaldir", "kesimleri geri"):
            for i in (refs or range(n)):
                clips[i]["kes"], clips[i]["silinenler"] = {"bas": 0.0, "son": 0.0}, []
            done.append("kesimler geri alındı")

    targets = refs or list(range(n))           # hız / ters: klip belirtilmezse hepsine
    tpre = (", ".join(f"{i + 1}." for i in refs) + " klip: ") if refs and n > 1 else ""
    spd_verb = _has(t, "hiz", "hizlandir", "yavaslat", "agir cekim", "slow", "hizli", "yavas")
    if n and spd_verb and not _has(t, "kes", "tempo", "rampa", "gittikce", "giderek") and not refs:
        # "5-8 arası yavaşlat", "2. saniyeden sonra yavaşlat", "4. saniyeye kadar hızlandır": yalnız o bölüm
        durs = [dur_of(c["yol"]) for c in clips]
        _lay, total = editor.layout(s, durs)
        rs = _range(t)
        if not rs:
            m2 = re.search(TIME + r"\s*\.?\s*(?:sn|saniye|san)?\S*?'?(?:den|dan|ten|tan)\s+(?:sonra|itibaren)", t)
            m3 = re.search(TIME + r"\s*\.?\s*(?:sn|saniye|san)?\S*?'?(?:ye|ya|e|a)\s+kadar", t)
            rs = (_time(m2[1]), total) if m2 else (0.0, _time(m3[1])) if m3 else None
        if rs:
            a_, b_ = max(0.0, rs[0]), min(total, rs[1])
            try:
                st2 = s
                if b_ < total - 0.2:
                    st2, _ = editor.split_at(st2, durs, b_)
                    durs = [dur_of(c["yol"]) for c in st2["klipler"]]
                if a_ > 0.2:
                    st2, _ = editor.split_at(st2, durs, a_)
                    durs = [dur_of(c["yol"]) for c in st2["klipler"]]
                ci = editor.locate(st2, durs, (a_ + b_) / 2)[0]
                s["klipler"] = st2["klipler"]
                clips = s["klipler"]
                n = len(clips)
                targets = [ci]
                tpre = f"{editor._t(a_)}–{editor._t(b_)} arası: "
            except RuntimeError:
                pass

    # ------------------------------------------------ hız
    m = re.search(NUM + r"\s*(?:kat|x)\b", t) or re.search(r"\bx\s*" + NUM, t)
    m_pct = re.search(r"%\s*" + NUM, t)
    if n and _has(t, "hiz", "hizlandir", "yavaslat", "agir cekim", "slow", "hizli", "yavas") and not _has(t, "kes", "tempo") \
            and not (it["vfx"] or it["kb"] or it["quality"] or it["beat"] or it["ozet"] or it["rampa"] or it["rampa_rm"]
                     or it["sablon"]):
        for i in targets:
            c = clips[i]
            if _has(t, "normal hiz", "hizi sifirla", "hizi normal", "normal hizda"):
                c["hiz"] = 1.0
            elif m:
                k = _num(m[1])
                c["hiz"] = 1 / k if _has(t, "yavas", "agir") and k > 1 else k
            elif m_pct and _has(t, "yavas", "agir"):
                c["hiz"] = 1 - _num(m_pct[1]) / 100
            elif m_pct:
                c["hiz"] = 1 + _num(m_pct[1]) / 100
            elif _has(t, "agir cekim", "slow"):
                c["hiz"] = 0.5
            elif _has(t, "yavaslat", "yavas", "dusur", "azalt"):
                c["hiz"] = c["hiz"] * 0.75
            elif _has(t, "hizlandir", "hizli", "artir", "arttir", "yukselt"):
                c["hiz"] = c["hiz"] * 1.5
            c["hiz"] = round(_clip(c["hiz"], 0.25, 4), 3)
        done.append(f"{tpre}hız ×{clips[targets[0]]['hiz']:g}")

    # ------------------------------------------------ yön
    if n and _has(t, "tersten", "geriye dogru", "ters oynat", "tersine", "ters cevir", "reverse", "geri sar"):
        on = not (neg and not _has(t, "cevir"))
        for i in targets:
            clips[i]["ters"] = on
        done.append(f"{tpre}tersten oynatma " + ("açık" if on else "kapalı"))
    if _has(t, "dondur", "cevir") and not _has(t, "ters cevir", "yaziya", "tersine") and not it["dondur"]:
        deg = re.search(r"(90|180|270)\s*(?:derece)?", t)
        if _has(t, "duzelt", "sifirla", "eski haline", "duz yap"):
            s["dondur"] = 0
            done.append("döndürme sıfırlandı")
        elif deg or _has(t, "saga", "sola", "dondur"):
            v = int(deg[1]) if deg else 90
            if _has(t, "sola", "saat yonunun tersi"):
                v = -v
            s["dondur"] = (s["dondur"] + v) % 360
            done.append(f"döndürüldü ({s['dondur']}°)")
    if _has(t, "ayna", "yatay cevir", "aynala", "flip"):
        s["aynala"] = not neg
        done.append("aynalama " + ("açık" if s["aynala"] else "kapalı"))
    if _has(t, "bas asagi", "dikey cevir", "alt ust", "ust alt", "tepetaklak"):
        s["dikey_cevir"] = not neg
        done.append("baş aşağı " + ("açık" if s["dikey_cevir"] else "kapalı"))

    # ------------------------------------------------ format
    fmt = None
    if re.search(r"(?<![\d:])9\s*[:/x]\s*16(?!\d)", t) or _has(t, "dikey yap", "dikey format", "tiktok", "reels", "shorts", "hikaye", "story"):
        fmt = "9:16"
    elif re.search(r"(?<![\d:])16\s*[:/x]\s*9(?!\d)", t) or _has(t, "yatay yap", "yatay format", "youtube", "genis ekran"):
        fmt = "16:9"
    elif re.search(r"(?<![\d:])1\s*[:/x]\s*1(?![\d.,])", t) or _has(t, "kare yap", "kare format", "kare olsun", "kare video"):
        fmt = "1:1"
    elif re.search(r"(?<![\d:])4\s*[:/x]\s*5(?!\d)", t):
        fmt = "4:5"
    elif _has(t, "orijinal boyut", "orijinal oran", "formati sifirla", "formati kaldir"):
        fmt = "orijinal"
    if fmt:
        s["format"]["oran"] = fmt
        done.append(f"format {fmt}")
    if _has(t, "bulanik arka", "bulanik kenar", "blur arka", "arka plani bulanik", "arkasi bulanik"):
        s["format"]["dolgu"] = "bulanik"
        done.append("bulanık arka plan")
    elif _has(t, "siyah bant", "siyah kenar", "siyah serit", "siyah dolgu", "kenarlar siyah") and not it["sansur"]:
        s["format"]["dolgu"] = "siyah"
        done.append("siyah kenarlar")
    elif _has(t, "kirparak", "tam ekran", "doldur", "ekrani kapla", "kenar kalmasin"):
        s["format"]["dolgu"] = "kirp"
        done.append("ekranı dolduracak şekilde kırpıldı")

    # ------------------------------------------------ yakınlaştır / sabitle
    if it["kb"] or "zoom_vurus" in it["vfx"]:
        pass
    elif _has(t, "yakinlastir", "zoom yap", "zoom ekle", "yakin cek"):
        zp = re.search(r"%\s*" + NUM, t) or re.search(NUM + r"\s*(?:kat|x)", t)
        if zp:
            v = _num(zp[1])
            s["yakinlastir"] = 1 + v / 100 if "%" in zp[0] else v
        else:
            s["yakinlastir"] = s["yakinlastir"] * 1.25
        s["yakinlastir"] = round(_clip(s["yakinlastir"], 1, 3), 3)
        done.append(f"yakınlaştırma ×{s['yakinlastir']:g}")
    elif _has(t, "uzaklastir", "zoomu kaldir", "zoom kaldir", "yakinlastirmayi kaldir"):
        s["yakinlastir"] = 1.0
        done.append("yakınlaştırma kaldırıldı")
    if _has(t, "sabitle", "titremeyi", "titreme azalt", "stabil", "sarsintiyi"):
        s["sabitle"] = not (neg and not _has(t, "titremeyi", "sarsintiyi"))
        done.append("görüntü sabitleme " + ("açık" if s["sabitle"] else "kapalı"))

    # ------------------------------------------------ renk
    r = s["renk"]
    filt = None
    for words, key in ((("siyah beyaz", "siyah-beyaz", "siyahbeyaz", "renksiz", "gri ton"), "siyah_beyaz"),
                       (("sepya", "eski fotograf"), "sepya"), (("sinematik", "film gibi", "sinema"), "sinematik"),
                       (("sicak ton", "sicak renk", "sicak yap", "sicak filtre"), "sicak"),
                       (("soguk ton", "soguk renk", "soguk yap", "soguk filtre"), "soguk"),
                       (("vintage", "retro", "nostaljik"), "vintage"), (("canli", "renkleri canlandir", "renkli yap"), "canli"),
                       (("soluk", "mat renk", "pastel"), "soluk"), (("dramatik", "dram", "karanlik hava"), "dram")):
        w = next((w for w in words if _has(t, w)), None)
        if w and _has(t, *(f"{w} {x}" for x in ("muzi", "sarki", "parca", "ses", "efekt", "fon"))):
            continue                                  # "dramatik ses efekti", "retro müzik": renk filtresi değil
        if w:
            filt = key
            break
    if filt == "siyah_beyaz" and "siyah_beyaz" in it["vfx"]:
        filt = None
    if filt and not (neg and _has(t, "filtre")):
        r["filtre"] = filt
        done.append(f"filtre: {filt.replace('_', ' ')}")
    if _has(t, "filtreyi kaldir", "filtre kaldir", "filtre olmasin", "filtresiz"):
        r["filtre"] = "yok"
        done.append("filtre kaldırıldı")
    if _has(t, "renkleri sifirla", "renk ayarini sifirla", "dogal renk", "renkleri eski"):
        s["renk"] = copy.deepcopy(editor.DEFAULT["renk"])
        r = s["renk"]
        done.append("renkler sıfırlandı")
    more = _has(t, "artir", "arttir", "yukselt", "fazla", "daha")
    less = _has(t, "azalt", "dusur", "az ")
    if _has(t, "parlak", "aydinlat", "aydinlik", "acik yap", "isik"):
        r["parlaklik"] = round(_clip(r["parlaklik"] + (-0.07 if less else 0.07), -0.5, 0.5), 3)
        done.append(f"parlaklık {r['parlaklik']:+.2f}")
    elif _has(t, "karart", "koyulastir", "daha koyu", "karanlik yap"):
        r["parlaklik"] = round(_clip(r["parlaklik"] - 0.07, -0.5, 0.5), 3)
        done.append(f"parlaklık {r['parlaklik']:+.2f}")
    if _has(t, "kontrast"):
        r["kontrast"] = round(_clip(r["kontrast"] * (0.85 if less else 1.15), 0.3, 2.5), 3)
        done.append(f"kontrast ×{r['kontrast']:g}")
    if _has(t, "doygunluk", "renkleri artir", "renkleri azalt", "renkleri kis"):
        r["doygunluk"] = round(_clip(r["doygunluk"] * (0.75 if less or _has(t, "kis") else 1.25), 0, 3), 3)
        done.append(f"doygunluk ×{r['doygunluk']:g}")
    if _has(t, "daha sicak", "sicaklastir", "turuncu ton"):
        r["sicaklik"] = int(_clip(r["sicaklik"] - 1000, 2000, 12000))
        done.append("ton ısıtıldı")
    elif _has(t, "daha soguk", "sogut", "mavi ton"):
        r["sicaklik"] = int(_clip(r["sicaklik"] + 1200, 2000, 12000))
        done.append("ton soğutuldu")
    if _has(t, "keskin", "netlestir", "net yap") and not it["netlik"]:
        r["keskinlik"] = 0.0 if neg else round(_clip(r["keskinlik"] + 0.6, 0, 2), 2)
        done.append("keskinlik " + ("kapalı" if neg else f"{r['keskinlik']:g}"))
    if _has(t, "vinyet", "kenarlari karart"):
        r["vinyet"] = not neg
        done.append("vinyet " + ("açık" if r["vinyet"] else "kapalı"))

    # ------------------------------------------------ ses
    a = s["ses"]
    if _has(t, "ses", "sesi", "sesini", "sessiz", "volume") and not _has(t, "muzik", "muzig", "sarki", "altyazi", "seslendir") \
            and not sound_new and not it["layer"]:
        pct = re.search(r"%\s*" + NUM, t) or re.search(NUM + r"\s*%", t)
        mute = _has(t, "sesi kapat", "sesini kapat", "sessiz", "sesi sil", "sesini sil", "sesi kaldir", "sesini kaldir",
                    "sesi kes", "sesini kes", "sesi at", "sesini at", "sesi olmasin", "sessize")
        unmute = _has(t, "sesi ac", "sesini ac", "sesi geri", "sesini geri")
        if refs and (mute or unmute):
            for i in refs:
                clips[i]["sessiz"] = mute
            done.append(f"{tpre}ses {'kapatıldı' if mute else 'açıldı'}")
        elif mute:
            a["sessiz"] = True
            done.append("orijinal ses kapatıldı")
        elif unmute:
            a["sessiz"] = False
            done.append("ses açıldı")
        elif pct:
            a["seviye"], a["sessiz"] = round(_clip(_num(pct[1]) / 100, 0, 4), 2), False
            done.append(f"ses %{round(a['seviye'] * 100)}")
        elif _has(t, "yukselt", "artir", "arttir", "ac ", "daha yuksek", "guclendir"):
            a["seviye"], a["sessiz"] = round(_clip(a["seviye"] * 1.5, 0, 4), 2), False
            done.append(f"ses %{round(a['seviye'] * 100)}")
        elif _has(t, "azalt", "kis", "dusur", "alcalt"):
            a["seviye"] = round(_clip(a["seviye"] * 0.6, 0, 4), 2)
            done.append(f"ses %{round(a['seviye'] * 100)}")
    if _has(t, "gurultu", "cizirti", "ugultu", "ruzgar sesi", "arka plan sesi"):
        a["gurultu_azalt"] = not (_has(t, "kapat") and not _has(t, "azalt", "temizle", "sil", "kaldir"))
        done.append("gürültü azaltma " + ("açık" if a["gurultu_azalt"] else "kapalı"))

    # ------------------------------------------------ müzik
    if _has(t, "muzik", "muzig", "sarki", "fon muzigi") and not (it["beat"] or it["duck"] or it["sfx"] or it["muzik_lib"]
                                                               or it["sablon"] or it["cikartma"]):
        mu = s["muzik"]
        if _has(t, "kaldir", "sil", "istemiyorum", "olmasin", "cikar", "kapat"):
            mu["dosya"] = ""
            done.append("müzik kaldırıldı")
        else:
            chosen = None
            for f in music_files:
                stem = _norm(f.stem)
                if stem and stem in t:
                    chosen = f
            if not chosen and not mu["dosya"] and music_files:
                chosen = music_files[0]
            if chosen:
                mu["dosya"] = str(chosen)
                done.append(f"müzik: {chosen.name}")
            elif not music_files and not mu["dosya"]:
                mu["dosya"] = "kutuphane:lofi"
                done.append("müzik: 🎼 Lo-fi (hazır kütüphaneden; kendi şarkını Müzik klasörüne koyabilirsin)")
            pct = re.search(r"%\s*" + NUM, t)
            if pct:
                mu["seviye"] = round(_clip(_num(pct[1]) / 100, 0, 2), 2)
            elif _has(t, "kis", "azalt", "alcak", "dusur"):
                mu["seviye"] = round(_clip(mu["seviye"] * 0.6, 0, 2), 2)
            elif _has(t, "yukselt", "artir", "daha yuksek", "ac "):
                mu["seviye"] = round(_clip(mu["seviye"] * 1.5, 0, 2), 2)
            if mu["dosya"] and (pct or _has(t, "kis", "azalt", "yukselt", "artir")):
                done.append(f"müzik sesi %{round(mu['seviye'] * 100)}")

    # ------------------------------------------------ yazı
    if text_mode:
        y = {"metin": quoted.group(1), "bas": 0.0, "son": 0.0, "konum": "orta", "boyut": 80, "renk": "beyaz"}
        rng = _range(t)
        at = re.search(TIME + r"\.?\s*(?:sn|saniye|san)\S*", t)
        dur_m = re.search(TIME + r"\s*(?:sn|saniye|san)\s*(?:boyunca|sure|kalsin)", t)
        if rng:
            y["bas"], y["son"] = rng
        elif _has(t, "basta", "basa", "baslangic", "acilis"):
            y["son"] = 3.0
        elif _has(t, "sonda", "sona", "bitis", "kapanis") and n:
            tot = editor.output_duration(s, [dur_of(c["yol"]) for c in clips])
            y["bas"] = max(0.0, round(tot - 3, 2))
        elif at:
            y["bas"] = _time(at[1])
            y["son"] = y["bas"] + (_time(dur_m[1]) if dur_m else 3.0)
        for k, w in (("ust", ("ustte", "uste", "yukari", "ust kisim")), ("alt", ("altta", "alta", "asagi", "alt kisim")),
                     ("orta", ("ortada", "ortaya"))):
            if _has(t, *w):
                y["konum"] = k
        corner = next((k for w, k in edit_extra.TEXT_POS if _has(t, w) and k not in ("ust", "alt", "orta")), None)
        if corner and not _has(t, "kayarak", "kaysin", "gelsin"):
            y["konum"] = corner
        for w, c in COLOR_WORDS.items():
            if _has(t, w + " renk", w + " yazi", w + " ile", w + " olsun", w + " renkli"):
                y["renk"] = c
        if _has(t, "buyuk"):
            y["boyut"] = 120
        elif _has(t, "kucuk"):
            y["boyut"] = 55
        edit_extra.text_extras(t, y)
        s["yazilar"].append(y)
        when = f"{y['bas']:g}–{y['son']:g} sn" if y["son"] else ("baştan sona" if not y["bas"] else f"{y['bas']:g}. sn'den sona")
        done.append(f'yazı eklendi: "{y["metin"]}" ({when})')
    elif _has(t, "yazilari sil", "yazilari kaldir", "yazi kaldir", "yaziyi sil", "yaziyi kaldir", "metni sil", "metni kaldir"):
        s["yazilar"] = s["yazilar"][:-1] if _has(t, "yaziyi", "metni", "son yazi") else []
        done.append("yazı kaldırıldı")

    # ------------------------------------------------ solma
    if _has(t, "solma", "fade", "kararak", "yavasca acil", "yavasca bit", "kararsin", "kararma", "acilis efekti") \
            and not _has(t, "gecis", "arasina", "aralarina", "klipler arasi") and not text_mode and not new_any:
        sec = re.search(NUM + r"\s*(?:sn|saniye)", t)
        v = _num(sec[1]) if sec else 1.0
        if neg and not _has(t, "ekle"):
            s["solma"] = {"giris": 0.0, "cikis": 0.0}
            done.append("solma kaldırıldı")
        else:
            start = _has(t, "basa", "basta", "giris", "acilis", "acil", "fade in", "baslangic")
            end = _has(t, "sona", "sonda", "cikis", "bitis", "bit", "fade out", "kararak", "kararsin")
            if not start and not end:
                start = end = True
            if start:
                s["solma"]["giris"] = v
            if end:
                s["solma"]["cikis"] = v
            done.append(f"solma: {'giriş ' if start else ''}{'çıkış ' if end else ''}{v:g} sn")

    # ------------------------------------------------ altyazı
    if _has(t, "altyazi", "alt yazi") and quoted and _has(t, "yerine", "duzelt", "olarak", "yap", "degistir", "sil"):
        qs = re.findall(r"[\"“”'‘’«](.+?)[\"“”'‘’»]", raw)
        fx = s["altyazi"]["duzeltmeler"]
        if len(qs) >= 2:
            eski, yeni = (qs[0], qs[1])
            fx.append({"eski": eski, "yeni": yeni})
            done.append(f'altyazı düzeltmesi: "{eski}" → "{yeni}"')
        elif _has(t, "sil", "kaldir", "cikar"):
            fx.append({"eski": qs[0], "yeni": ""})
            done.append(f'altyazıdan "{qs[0]}" silinecek')
    elif _has(t, "altyazi", "alt yazi") and it["srt"]:
        c = None
    elif _has(t, "altyazi", "alt yazi"):
        c = s["altyazi"]
        stil = next((k for w, k in ((("kutulu", "capcut", "kutu"), "kutu"), (("neon", "parlayan"), "neon"),
                                    (("sade", "duz", "golgeli"), "sade"), (("klasik", "konturlu", "normal stil"), "klasik"))
                     if _has(t, *w)), None)
        emo = _has(t, "emoji")
        if (stil or emo) and not _has(t, "kapat", "kaldir", "sil", "istemiyorum") or (emo and _has(t, "ekle")):
            c["aktif"] = True
            if stil:
                c["stil"] = stil
            if emo:
                c["emoji"] = True
            done.append("altyazı stili: " + (editor.ALTYAZI_STIL_AD[stil] if stil else editor.ALTYAZI_STIL_AD[c["stil"]])
                        + (" + otomatik emoji" if emo else ""))
            c = None
        elif emo and _has(t, "kapat", "kaldir", "sil", "istemiyorum"):
            c["emoji"] = False
            done.append("altyazı emojileri kapatıldı")
            c = None
    if _has(t, "altyazi", "alt yazi") and not (quoted and _has(t, "yerine", "duzelt", "olarak", "yap", "degistir", "sil")) and c is not None:
        c = s["altyazi"]
        c["aktif"] = not neg or _has(t, "ekle")
        if _has(t, "kelime kelime", "tek kelime"):
            c["mod"] = "kelime"
        elif _has(t, "cumle", "satir"):
            c["mod"] = "cumle"
        elif _has(t, "grup", "uc kelime", "3 kelime"):
            c["mod"] = "grup"
        for k, w in (("ust", ("ustte", "uste", "yukari")), ("orta", ("ortada", "ortaya")), ("alt", ("altta", "alta", "asagi"))):
            if _has(t, *w):
                c["konum"] = k
        if _has(t, "ingilizce"):
            c["dil"] = "en"
        elif _has(t, "turkce"):
            c["dil"] = "tr"
        done.append("altyazı " + ("açık" if c["aktif"] else "kapalı"))

    # ------------------------------------------------ 3.3: akıllı kurgu, efektler, katmanlar...
    extra_action = edit_extra.apply(it, t, scan, raw, s, refs, n, dur_of, music_files, videos, gorseller, simdi,
                                    bool(text_mode), done)

    # ------------------------------------------------ eylem
    if extra_action:
        action = extra_action
    elif _has(t, "kaydet", "disa aktar", "export", "bitir", "render", "videoyu olustur", "indir", "cikti al", "tamamla", "son halini"):
        action = "kaydet"
    elif _has(t, "onizle", "onizleme", "goster", "bakayim", "nasil oldu"):
        action = "onizle"

    if done:
        reply = "Tamam: " + ", ".join(done) + "."
    elif action == "kaydet":
        reply = "Videoyu kaydediyorum."
    elif action == "kapak":
        reply = "Kapak resmi hazırlanıyor: videodaki en iyi kareyi seçip başlığı yazıyorum."
    elif action == "srt":
        reply = "Altyazı dosyası (.srt) hazırlanıyor; Çıktılar klasörüne kaydedeceğim."
    elif action == "kuyruk":
        reply = "Video kaydetme sırasına eklendi. Sıradaki işler bitince otomatik kaydedilecek."
    elif action == "kaydet_hepsi":
        reply = "Videoyu 9:16, 16:9 ve 1:1 formatlarında kaydediyorum."
    elif action == "onizle":
        reply = "Önizleme hazırlanıyor."
    else:
        reply = ("Bunu anlayamadım 🤔 Şöyle deneyebilirsin:\n"
                 "• \"ilk 3 saniyeyi sil\", \"10 ile 15 arasını çıkar\", \"sadece 5-20 arası kalsın\"\n"
                 "• \"2 kat hızlandır\", \"ağır çekim yap\", \"tersten oynat\"\n"
                 "• \"sağa döndür\", \"aynala\", \"9:16 yap\", \"bulanık arka plan\"\n"
                 "• \"siyah beyaz yap\", \"daha parlak\", \"sinematik filtre\"\n"
                 "• \"sesi kapat\", \"müzik ekle\", \"gürültüyü azalt\"\n"
                 "• \"başa 'Merhaba' yazısı ekle\", \"altyazı ekle\", \"sona solma ekle\"\n"
                 "• Birden fazla video: \"b_roll'u sona ekle\", \"tüm videoları birleştir\", \"2. klibi sil\",\n"
                 "  \"1. ve 3. klibin yerini değiştir\", \"klipler arasına fade geçiş koy\", \"2. klibi 2 kat hızlandır\"\n"
                 "• Akıllı kurgu: \"boşlukları sil\", \"30 saniyelik özet çıkar\", \"müziğin ritmine göre kes\"\n"
                 "• Ses efektleri: \"3. saniyeye boom ekle\", \"her geçişe whoosh koy\", \"5 ile 7 arasına bip koy\",\n"
                 "  \"sesimi robot yap\", \"sesi dengele\", \"konuşunca müziği kıs\" (liste: \"hangi ses efektleri var\")\n"
                 "• Efektler: \"4. saniyede glitch\", \"geçişlere zoom efekti\", \"eski film efekti\", \"yavaş yakınlaş\"\n"
                 "• Katman: \"yeşil ekran ekle\", \"b_roll'u sağ üst köşeye koy\", \"logo ekle\"\n"
                 "• Yazı: \"başa daktilo ile 'Merhaba' yazısı\", \"yazıları neon yap\"\n"
                 "• Kurgu: \"burada ikiye böl\", \"kareyi 2 saniye dondur\", \"hook ekle\", \"akıllı kadraj\"\n"
                 "• \"yüzü bulanıklaştır\", \"podcast sesi yap\", \"teal orange lut\", \"renkleri eşitle\", \"altyazıyı srt indir\", \"sıraya ekle\"\n"
                 "• \"önizle\", \"kaydet\", \"yüksek kalitede kaydet\", \"tüm formatlarda kaydet\"")
    return s, reply, action

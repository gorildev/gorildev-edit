"""Yerel asistanın komut anlama katmanı (Claude anahtarı yokken).

Kural tabanlı ayrıştırıcının (edit_commands.parse) önüne konur ve onu şu yollarla daha anlayışlı yapar:
  * tırnaksız yazı komutları: "2. saniyeye MERHABA yazısı ekle", "ekrana abone ol yaz" → '"MERHABA" yazısı'
  * birden çok komut tek mesajda: "müzik ekle, sonra 5. saniyeye boom koy. ardından siyah beyaz yap"
  * yazım hataları: "bulanklaştır", "hizlandr", "altyazi ekel" → sözlükteki en yakın kelime
  * hiçbiri işe yaramazsa: en yakın örnek komutlar ("bunu mu demek istedin?")
"""
import difflib
import re
from pathlib import Path

from .local_ai import _norm

FAIL = "Bunu anlayamadım"

# ------------------------------------------------------------------ sözlük (ayrıştırıcının bildiği kelimeler)
_VOCAB = None
_KAYNAK = ("edit_commands.py", "edit_extra.py", "local_ai.py", "sfx.py", "muzik.py", "cikartma.py", "sablonlar.py", "lut.py",
           "editor.py")
_EK = """sansur bulanik bulaniklastir pikselle gizle kapat hizlandir yavaslat agir cekim tersten dondur aynala kirp kes sil
cikar ekle koy yaz yazi baslik altyazi muzik sarki ses sesi efekt gecis filtre renk parlak parlaklik kontrast doygunluk
siyah beyaz sinematik zoom yakinlas uzaklas solma kararma flas glitch titreme sallanma logo katman yesil ekran emoji
cikartma kalp ates yildiz kaydet onizle disa aktar format dikey yatay kare video klip birlestir bol dondur hook ozet
bosluk sessizlik gurultu netlik podcast robot telefon yanki kis kis ac kapat saniye dakika basa sona basta sonda orta
ust alt sag sol kose neon kutu golge kontur daktilo pop zipla salla kay buyut kucult buyuk kucuk kirmizi sari mavi yesil
turuncu mor pembe adam adama adami kadin kadina cocuk kiz oglan arkadas kisi insan yuzu yuzune araba plaka
telefon ekran masa kagit para kart isim numara adres silah sigara""".split()


def _vocab():
    global _VOCAB
    if _VOCAB is not None:
        return _VOCAB
    words = set(_EK)
    here = Path(__file__).parent
    for f in _KAYNAK:
        try:
            src = (here / f).read_text(encoding="utf-8")
        except OSError:
            continue
        for lit in re.findall(r'"([a-z0-9 \'\-]{3,40})"', src):
            for w in lit.split():
                if len(w) >= 3 and w.isalpha():
                    words.add(w)
    _VOCAB = sorted(words)
    return _VOCAB


def fix_typos(t):
    """Normalleştirilmiş metindeki sözlük dışı kelimeleri en yakın bilinen kelimeyle değiştirir. Dönüş: (metin, değişenler)."""
    V = _vocab()
    vs = set(V)
    out, changed = [], []
    for w in t.split():
        core = w.strip(".,!?;:'\"")
        if (len(core) < 4 or not core.isalpha() or core in vs
                or any(core.startswith(v) for v in V if len(v) >= 4 and v[0] == core[0])):   # ekli hali: "hizlandirsana"
            out.append(w)
            continue
        m = difflib.get_close_matches(core, V, n=1, cutoff=0.8)
        if m and m[0] != core:
            out.append(w.replace(core, m[0]))
            changed.append((core, m[0]))
        else:
            out.append(w)
    return " ".join(out), changed


# ------------------------------------------------------------------ tırnaksız yazı
_YAZI_KW = re.compile(r"^(yaz[ıi]s[ıi]n?[ıi]?|yaz[ıi]|başl[ıi]ğ[ıi]|başl[ıi]k|metni|metin|yazs[ıi]n|yazd[ıi]r|yaz)$", re.I)
_CTRL = re.compile(
    r"^(\d+([.,]\d+)?\.?|\d+\.?(sn|saniye\w*)|sn|saniye\w*|dakika\w*|başa|sona|başta|sonda|başında|sonunda|ekrana|ekranda|"
    r"ortaya|ortada|üste|üstte|üstüne|alta|altta|altına|sağa|sola|sağ|sol|sağda|solda|köşeye|köşede|üst|alt|orta|videoya|"
    r"videonun|videoda|en|bir|şu|bu|ile|ve|da|de|renkte|renkli|renk|büyük|küçük|dev|kocaman|kalın|neon|kutulu|gölgeli|"
    r"konturlu|daktilo|daktiloyla|pop|zıplayan|kayan|sallanan|beyaz|siyah|kırmızı|sarı|mavi|yeşil|turuncu|mor|pembe|"
    r"altın|gri|lütfen|hemen|şimdi|burada|buraya|anına|anda|sonra|önce|arası|arasına|kadar|boyunca|klibe|klibin|"
    r"\d+\.?\s*kli\w*|kli\w*|ilk|son|yeni|bi|diye|olarak|şekilde|harflerle|harfle)$", re.I)
_VERB_AFTER = re.compile(r"^(ekle|koy|yaz|olsun|göster|çıksın|çıkar|gelsin|yerleştir|bas|ekleyelim|ekler\w*|koyar\w*|"
                         r"yazsın|yazdır|yap)\b", re.I)


def quote_text(raw):
    """'2. saniyeye MERHABA yazısı ekle' → '2. saniyeye "MERHABA" yazısı ekle'. Değişmediyse aynı metni döndürür."""
    if re.search(r"[\"“”«»]|'[^']+'", raw):
        return raw
    t = _norm(raw)
    if not re.search(r"\b(yazi\w*|yaz|yazsin|yazdir|baslik\w*|basligi|metni?)\b", t) or re.search(r"alt ?yazi", t):
        return raw
    # "yazı ekle: Merhaba", "şunu yaz: Merhaba"
    m = re.search(r"(?:yaz[ıi]s[ıi]n?[ıi]?|yaz[ıi]|başl[ıi]k|metin|yaz)\s*(?:ekle|koy|olsun)?\s*:\s*(.+)$", raw, re.I)
    if m and m.group(1).strip():
        return raw[:m.start(1)] + f'"{m.group(1).strip()}"'
    toks = raw.split()
    for i, tok in enumerate(toks):
        core = tok.strip(".,!?;:")
        if not _YAZI_KW.match(core):
            continue
        low = core.lower()
        if low == "yaz" and i + 1 < len(toks) and _norm(toks[i + 1]) .startswith(("muzi", "tatil", "mevsim", "aksam", "sicag")):
            continue                                   # "yaz müziği": mevsim
        j = i
        while j > 0 and not _CTRL.match(toks[j - 1].strip(".,!?;:")):
            j -= 1
        body = toks[j:i]
        while body and body[-1].lower() in ("diye", "şeklinde", "olarak"):
            body = body[:-1]
        if not body:
            continue
        txt = " ".join(body).strip(" ,.")
        if not txt or len(txt) > 80:
            continue
        return " ".join(toks[:j] + [f'"{txt}"'] + toks[j + len(body):])
    return raw


# ------------------------------------------------------------------ farklı söyleyişleri tanıdık kalıba çevir
_TR_LOW = str.maketrans("İIŞĞÜÖÇ", "iışğüöç")
_SN = r"(\d+(?:[.,]\d+)?)\s*\.?\s*(?:saniye|sn|saniy)\w*"


def _denorm(out, raw):
    """Normalize edilmiş kelimeleri kullanıcının yazdığı (Türkçe harfli) hâline geri çevirir."""
    back = {_norm(w): w.translate(_TR_LOW).lower() for w in raw.split()}
    return " ".join(back.get(w, w) for w in out.split())


def rephrase(raw):
    """'yazı ekle merhaba' → 'yazı ekle: merhaba'; 'kesme yap 3. saniyede' → '3. saniyede ikiye böl';
    'kutu koy yüzüne' → 'yüzüne sansür koy'. Tanımadığı metni aynen döndürür."""
    r = raw.strip()
    low = _norm(r)
    # klibi böl: "kesme yap 3. saniyede", "3. saniyede kes", "3.5 sn'de böl", "3. saniyeden ikiye ayır"
    m = (re.fullmatch(r"(?:bir |bi )?(?:kesme|kesim|bolme)\s+(?:yap|koy|ekle|at)\s+" + _SN + r"(?:de|da|te|ta|den|dan)?", low)
         or re.fullmatch(_SN + r"(?:de|da|te|ta|den|dan)\s+(?:bir |bi )?(?:kes|bol|ayir|kesme yap|kesim yap|bolme yap|ikiye ayir)", low)
         or re.fullmatch(r"(?:kes|bol)\s+" + _SN + r"(?:de|da|te|ta|den|dan)", low))
    if m:
        return f"{m.group(1).replace(',', '.')}. saniyede ikiye böl"
    # yazı: "yazı ekle merhaba", "3. saniyede yazı koy selam millet", "başlık yaz Yeni Video"
    if not re.search(r"[\"“”«»:]", r):
        m = re.match(r"^(.*?)(?<!\w)(yaz[ıi]|metin|başl[ıi]k|baslik)\s+(ekle|koy|yaz|yazd[ıi]r|bas)\s+(.+)$", r, re.I)
        if m and not re.search(r"alt\s*$", m.group(1), re.I):
            rest = m.group(4).strip()
            first = rest.split()[0].strip(".,!?")
            if not _CTRL.match(first) and not _VERB_AFTER.match(first):
                return f"{m.group(1)}{m.group(2)} {m.group(3)}: {rest}"
    # sansür kutusu: "kutu koy yüzüne", "yüzüne siyah kutu koy", "plakaya kutu at"
    from .edit_extra import SANSUR_NESNE
    m = re.fullmatch(r"((?:siyah|bulanik|pikselli|bulanık)\s+)?(?:kutu|bant|sansur)\s+(?:koy|ekle|at|yap)\s+(.+)", low)
    if m and any(w in m.group(2) for w in SANSUR_NESNE):
        return _denorm(f"{m.group(2)} {(m.group(1) or '').replace('bulanık', 'bulanik')}sansür koy", r)
    m = re.fullmatch(r"(.+?)\s+(siyah|pikselli|bulanik)\s+(?:bant|bantla|kutu|kutuyla|sansur|sansurle)\s*(?:kapat|gizle|ort|koy|yap)?", low)
    if m and any(re.search(r"\b" + w, m.group(1)) for w in SANSUR_NESNE if w not in ("kutu", "kutuyu")):
        return _denorm(f"{m.group(1)} {m.group(2)} sansür koy", r)
    if (re.search(r"\bkutu(?:su)?\s+(?:koy|ekle|at|yerlestir|yap)\b", low) and not re.search(r"yazi|altyazi|metin|baslik", low)
            and any(re.search(r"\b" + w, low) for w in SANSUR_NESNE if w not in ("kutu", "kutuyu"))):
        return re.sub(r"\b[Kk]utu(su)?(?=\s+(?:koy|ekle|at|yerleştir|yerlestir|yap)\b)", "sansür", r)
    return raw


# ------------------------------------------------------------------ bölme
_STRONG = re.compile(r"(?<!\d)[.!?;]+\s+|\n+|\s*,?\s+(?:ardından|ayrıca|bir de|ondan sonra|daha sonra|sonrasında)\s+|"
                     r"\s*(?:,|\bve)\s+sonra\s+", re.I)
_WEAK = re.compile(r"\s*,\s*|\s+ve\s+(?!\d)", re.I)


def _split(cmd, rx):
    parts = [p.strip(" .,;") for p in rx.split(cmd)]
    return [p for p in parts if p and len(p) > 1]


# ------------------------------------------------------------------ genel istekler → somut komutlar
YORUM = [
    (("enerjik", "dinamik", "hareketli", "heyecanli", "coskulu", "canlandir", "daha hizli tempo", "tempolu", "hype"),
     "eğlenceli müzik ekle, geçişlere zoom efekti koy, renkleri canlı yap"),
    (("sakin", "huzurlu", "rahatlatici", "dingin", "yumusak hava", "chill"), "lofi müzik ekle, sıcak renk yap"),
    (("profesyonel", "kaliteli", "daha iyi", "guzellestir", "guzel yap", "iyilestir", "toparla", "duzgun yap"),
     "gürültüyü azalt, sesi dengele, sinematik filtre"),
    (("korkunc", "korku", "gerilimli", "urkutucu", "karanlik yap", "gizemli"), "gerilim müziği ekle, dramatik filtre, vinyet ekle"),
    (("nostaljik", "eski zaman", "eskimis", "eski gibi", "retro gorunum", "eski video"), "eski film efekti"),
    (("komik yap", "komik olsun", "eglenceli yap", "eglenceli olsun", "guldur"), "komik şablonu uygula"),
    (("viral", "tiktok gibi", "reels gibi", "shorts gibi", "tiktoklik"), "tiktok şablonu uygula"),
    (("kisalt", "daha kisa", "uzun olmus", "sikici kisimlari", "gereksiz yerleri"), "boşlukları sil"),
    (("sesim kotu", "ses kotu", "sesi duzelt", "sesi iyilestir", "sesimi duzelt", "net duyulsun", "ses net"), "podcast sesi yap"),
    (("romantik", "duygusal yap", "duygusal olsun", "huzunlu yap"), "duygusal müzik ekle, sıcak renk yap"),
    (("epik", "destansi", "efsane yap", "film fragmani"), "epik müzik ekle, sinematik filtre"),
    (("yaz havasi", "tatil havasi", "plaj havasi"), "tropikal müzik ekle, renkleri canlı yap"),
    (("oyun videosu", "gaming", "oyun gibi"), "8-bit oyun müziği ekle, renkleri canlı yap"),
]


def interpret(t):
    """Normalleştirilmiş genel istek → somut komut (yoksa None)."""
    for words, cmd in YORUM:
        if any(w in t for w in words):
            return cmd
    return None


# ------------------------------------------------------------------ öneriler
ORNEKLER = [
    "ilk 3 saniyeyi sil", "10 ile 15 arasını çıkar", "2 kat hızlandır", "ağır çekim yap", "tersten oynat", "sağa döndür",
    "aynala", "9:16 yap", "bulanık arka plan", "siyah beyaz yap", "daha parlak yap", "sinematik filtre", "sesi kapat",
    "müzik ekle", "lofi müzik ekle", "gürültüyü azalt", "başa 'Merhaba' yazısı ekle", "altyazı ekle", "sona solma ekle",
    "boşlukları sil", "30 saniyelik özet çıkar", "3. saniyeye boom ekle", "her geçişe whoosh koy", "5 ile 7 arasına bip koy",
    "sesimi robot yap", "konuşunca müziği kıs", "4. saniyede glitch", "eski film efekti", "yeşil ekran ekle", "logo ekle",
    "yüzü bulanıklaştır", "plakayı pikselle", "elindeki ürüne sansür koy", "podcast sesi yap", "teal orange lut",
    "renkleri eşitle", "kareyi 2 saniye dondur", "burada ikiye böl", "hook ekle", "akıllı kadraj", "kapak resmi yap",
    "altyazıyı srt indir", "önizle", "kaydet", "tüm formatlarda kaydet", "2. saniyede kalp emojisi koy",
    "abone ol animasyonu ekle", "geri sayım ekle", "ilerleme çubuğu ekle", "müziğin ritmine göre kes", "geri al",
]


def suggest(cmd, n=3):
    t = _norm(cmd)
    scored = []
    for ex in ORNEKLER:
        e = _norm(ex)
        r = difflib.SequenceMatcher(None, t, e).ratio()
        common = len(set(t.split()) & set(e.split()))
        scored.append((r + 0.15 * common, ex))
    scored.sort(reverse=True)
    return [ex for sc, ex in scored[:n] if sc > 0.3]


# ------------------------------------------------------------------ ana giriş
# ------------------------------------------------------------------ yalnız isteneni yap
_DOLGU = re.compile(r"(?<!\S)(l[üu]tfen|abi|abicim|abic[iı]m|kanka|kanki|hocam|karde[şs]im|reis|kral|bi zahmet|bir zahmet|"
                    r"rica etsem|rica ederim|ya(?!\s+d[ae]\b)|yaa+|be)(?=[\s.,!?]|$)[,]?", re.I)


def strip_filler(cmd):
    """'lütfen', 'abi', 'kanka' gibi hitap/dolgu kelimelerini atar (tırnak içine dokunmaz): başka komut sanılmasınlar."""
    if re.search(r"[\"“”«»]", cmd):
        return cmd
    out = re.sub(r"\s+", " ", _DOLGU.sub(" ", cmd)).strip(" ,")
    return out or cmd


_SANSUR_FIIL = re.compile(r"(sans[uü]r\w*|bulan[iı]k\w*|pikselle\w*|gizle\w*|kapat\w*|karala\w*|mozaik\w*|siyah bant\w*|"
                          r"maskele\w*|ört\w*|sakla\w*)", re.I)
_FIIL = re.compile(r"^(ekle|koy|yap|yavasla\w*|hizlandir\w*|kes|kesin|sil|kaldir|cikar|ac|ver|olsun|degistir|yaz|"
                   r"ayarla|getir|uygula|kisalt|uzat|dondur|cevir|ters\w*|kirp|bol|parlat|karart|buyut|kucult|"
                   r"\w+(?:sana|sene|lat|let|landir|lendir|lastir|lestir))$")
_ZAMAN_TOK = re.compile(r"^(\d[\d.,:]*\.?\w*|sn|saniye\w*|dakika\w*|dk|aras[ıi]\w*|ile|ila|-|–|kadar|videodaki|videoda|"
                        r"video|videonun|t[üu]m|b[üu]t[üu]n|boyunca|ba[şs]tan|sona|ba[şs]ta|sonda|ilk|son|her|yerde|s[üu]rekli|"
                        r"sonra|[öo]nce|itibaren)$", re.I)


_TIP_TOK = re.compile(r"^(siyah|bulanik|pikselli|piksel|mozaik|mozaikli|bant|bantla|bantli)$")


def _mask_objects(cmd):
    """Sansür komutundaki nesne adlarını geçici adla değiştirir: "kamerayı sansürle" kamera sesi, "davulu sansürle"
    davul sesi, "silahı sansürle" silme komutu, "dramayı sansürle" dram filtresi eklemesin.
    Dönüş: (maskeli komut, {geçici ad: gerçek ad}, önceki ayrı komut) ya da (None, None, None)."""
    from .edit_extra import _censor_names
    if re.search(r"[\"“”«»]", cmd):
        return None, None, None
    m = _SANSUR_FIIL.search(cmd)
    if not m or m.start() == 0:
        return None, None, None
    head, tail = cmd[:m.start()], cmd[m.start():]
    pieces = re.split(r"(\s+ve\s+|\s*,\s*)", head)
    names, k, cut = {}, 0, 0
    for j in range(len(pieces) - 1, -1, -2):          # sondan başa: sansür fiiline bitişik parçalar nesnedir
        toks = pieces[j].split()
        if not toks:
            continue
        if any(_FIIL.match(_norm(x).strip(".,!?")) for x in toks):
            cut = j + 1                               # "videoyu yavaşlat ve yüzü sansürle": öncesi ayrı komut
            break
        objs = [x for x in toks if not _ZAMAN_TOK.match(x.strip(".,")) and not _TIP_TOK.match(_norm(x).strip(".,"))]
        if not objs:
            continue
        if all(re.match(r"^(videoyu|videoya|goruntuyu|goruntuye|her seyi|hepsini|tamamini|ekrani)$", _norm(x).strip(".,"))
               for x in objs):
            if names:
                break
            return None, None, None                   # "videoyu bulanıklaştır": nesne değil, tüm görüntü
        ph = "qqx" + "abcdefgh"[k % 8]
        k += 1
        names[ph] = _censor_names(" ".join(objs) + " sansürle", 1)[0]
        keep, put = [], False
        for x in toks:
            if _ZAMAN_TOK.match(x.strip(".,")) or _TIP_TOK.match(_norm(x).strip(".,")):
                keep.append(x)
            elif not put:
                keep.append(ph)
                put = True
        pieces[j] = " ".join(keep)
    if not names:
        return None, None, None
    prefix = "".join(pieces[:cut]).strip(" ,")
    rest = "".join(pieces[cut + 1 if cut else 0:]).strip()
    return rest + " " + tail, names, prefix


def parse(command, st, dur_of, music_files, videos=(), secili=0, gorseller=(), simdi=None):
    """edit_commands.parse ile aynı imza ve dönüş: (yeni_durum, cevap, eylem)."""
    from .edit_commands import parse as base

    def run0(cmd, state):
        return base(cmd, state, dur_of, music_files, videos, secili, gorseller, simdi)

    def run(cmd, state):
        cmd = strip_filler(cmd)
        masked, names, prefix = _mask_objects(cmd)
        if masked:
            pre = run(prefix, state) if prefix else None
            miss = ""
            if pre and (pre[1].startswith(FAIL) or pre[2] in ("geri", "ileri")):
                pre, miss = None, f"\nŞunu anlayamadım: “{prefix}”" + _hint(prefix)
            r = run0(masked, pre[0] if pre else state)
            if not r[1].startswith(FAIL):
                new, reply = r[0], r[1]
                if pre:
                    reply = pre[1].rstrip(".") + ", " + _clean(r[1]) + "."
                reply += miss
                for ph, real in names.items():
                    reply = reply.replace(ph, real)
                    for b in new.get("sansurler", []):
                        if isinstance(b.get("ad"), str) and ph in b["ad"]:
                            b["ad"] = b["ad"].replace(ph, real)
                            b["ad"] = re.sub(r"\s+(siyah|bulan[ıi]k|pikselli|piksel|mozaik\w*|bant\w*)\b", "", b["ad"]).strip()
                reply = re.sub(r"(: [^.:]+?)\s+(siyah|bulan[ıi]k|pikselli|piksel)(?=\.)", r"\1", reply)
                return new, reply, r[2]
        return run0(cmd, state)

    def ok(res):
        return not res[1].startswith(FAIL) or res[2] is not None

    def attempt(cmd, state):
        """Tek parça: olduğu gibi → tırnaksız yazı → yazım düzeltme. Dönüş: (sonuç ya da None, not)."""
        rp = rephrase(strip_filler(cmd))
        if rp != strip_filler(cmd):
            r = run(quote_text(rp), state)
            if ok(r):
                return r, ""
        r = run(cmd, state)
        if ok(r):
            return r, ""
        q = quote_text(cmd)
        if q != cmd:
            r = run(q, state)
            if ok(r):
                return r, ""
        fixed, ch = fix_typos(_norm(q))
        if ch:
            r = run(fixed, state)
            if ok(r):
                return r, "(" + ", ".join(f"“{a}” → “{b}”" for a, b in ch) + " diye anladım)"
        g = interpret(_norm(q)) or (interpret(fixed) if ch else None)
        if g:
            sub = []
            state2 = state
            for c in _split(g, _WEAK):
                r = run(c, state2)
                if ok(r):
                    state2 = r[0]
                    sub.append(_clean(r[1]))
            if sub:
                return (state2, "Tamam: " + "; ".join(sub) + ".", None), f"(“{cmd}” isteğini böyle yorumladım: {g})"
        return None, ""

    if re.fullmatch(r"\s*(neler yapabilirsin|ne yapabilirsin|yardim|yardim et|komutlar|komut listesi|ornek komutlar|"
                    r"neler yapabiliyorsun|nasil kullanilir)\s*[?.!]*", _norm(command)):
        help_ = run("qqzz", st)[1]
        return st, "İşte yapabildiklerimden örnekler 👇" + help_[help_.find("\n"):], None
    # 1) tek parça olarak dene (tırnaklı yazı önce: "başa 'X' yazısı, sonra..." bölünmesin diye tırnaklar korunur)
    raw = command.strip()
    q = quote_text(raw)
    parts = _split(q, _STRONG) if not re.search(r"[\"“”«»]", q) or q.count('"') % 2 == 0 else [q]
    if len(parts) <= 1:
        r, note = attempt(q, st)
        if r:
            return r[0], r[1] + (" " + note if note else ""), r[2]
        parts = _split(q, _WEAK)          # "müzik ekle ve siyah beyaz yap" gibi zayıf bağlaçlar
        if len(parts) <= 1:
            return _fail(raw, st, run)
    # 2) parça parça uygula
    state, replies, action, failed = st, [], None, []
    for p in parts:
        r, note = attempt(p, state)
        if not r:
            sub = _split(p, _WEAK)
            if len(sub) > 1:
                for sp in sub:
                    r2, n2 = attempt(sp, state)
                    if r2 and r2[2] not in ("geri", "ileri"):
                        state = r2[0]
                        replies.append(_clean(r2[1]) + (" " + n2 if n2 else ""))
                        action = r2[2] or action
                    else:
                        failed.append(sp)
                continue
            failed.append(p)
            continue
        if r[2] in ("geri", "ileri") and len(parts) > 1:
            failed.append(p)
            continue
        state = r[0]
        replies.append(_clean(r[1]) + (" " + note if note else ""))
        action = r[2] or action
    if not replies:
        return _fail(raw, st, run)
    msg = "Tamam: " + "; ".join(x for x in replies if x) + "."
    if failed:
        msg += "\nŞunu anlayamadım: " + " / ".join(f"“{f}”" for f in failed) + _hint(failed[0])
    return state, msg.replace("..", "."), action


def _clean(reply):
    r = reply.strip()
    if r.startswith("Tamam: "):
        r = r[7:]
    return r.rstrip(".")


def _hint(cmd):
    s = suggest(cmd)
    return (" — bunu mu demek istedin: " + ", ".join(f"“{x}”" for x in s) + "?") if s else ""


def _fail(raw, st, run):
    from . import ai
    s = suggest(raw)
    msg = "Bunu tam anlayamadım 🤔"
    if s:
        msg += " Bunu mu demek istedin?\n" + "\n".join(f"• {x}" for x in s)
    msg += ("\n\nİstediğini daha kısa parçalara bölerek yazabilirsin (ör. \"müzik ekle, sonra 5. saniyeye boom koy\")."
            " Tüm örnekler için \"neler yapabilirsin\" yaz.")
    if not ai.available():
        msg += (" Ayarlar'a Claude API anahtarı eklersen her türlü serbest cümleyi (\"videoyu daha enerjik yap\", "
                "\"şuradaki adamın yüzünü kapat\") anlarım.")
    return st, msg, None

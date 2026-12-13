"""Uygulamanın içindeki yapay zeka: referans videoları görür, komutları anlar.

Claude API anahtarı varsa Claude kullanılır; yoksa yerel (kural tabanlı) Türkçe komut
çözücü devreye girer.
"""
import base64
import json
from pathlib import Path

from . import media
from .config import MODEL, api_key
from .local_ai import parse_command
from .style import json_schema, normalize, deep_merge

SYSTEM = """Sen bir masaüstü video edit uygulamasının içindeki edit asistanısın (CapCut şablonu + After Effects efektleri gibi).
Uygulama, bir edit stilini JSON olarak tutar ve FFmpeg ile ham videolara uygular. Senin işin bu stil JSON'unu üretmek ya da güncellemek.

Alanlar:
- en_boy: çıktı oranı. hedef_sure: saniye (0 = otomatik, müzik/videolar kadar).
- klip_min / klip_max: her planın saniye cinsinden süre aralığı. Hızlı/enerjik edit = 0.3-0.9, sakin = 2-5.
- ritme_kes + vurus_basina_kesim: müzik varsa kesimler vuruşlara oturur; 1 = her vuruşta kesim.
- klip_secimi: hareket (en hareketli anlar), sirali (videonun akış sırası), rastgele.
- hiz: oynatma hızı. agir_cekim: bazı planlar yavaş çekim.
- gecis: kesme (düz kesim), fade, flash (beyaz parlama), zoom, kaydirma (whip/slide), glitch, karartma (siyaha), karisik (her kesimde farklı). gecis_suresi saniye.
- renk.hazir: yok, sinematik, sicak, soguk, siyah_beyaz, vintage, canli, soluk; ayrıca parlaklik (-0.4..0.4), kontrast (0.4..2.5), doygunluk (0..3), sicaklik Kelvin (düşük=sıcak/turuncu, yüksek=soğuk/mavi, nötr 6500), vinyet.
- efektler: zoom_vurus (kesimde zoom darbesi), titreme (kamera sarsıntısı), rgb_kayma (kromatik ayrışma), parlama (glow), film_grenli, sinema_seridi (üst-alt siyah bant).
- yazi: ekranda sabit metin (başlık).
- altyazi: konuşmadan otomatik altyazı. aktif, mod (kelime: tek tek, grup: 3 kelime + söylenen kelime vurgulu, cumle: satır satır), konum, boyut, renk, vurgu (vurgu rengi; isim ya da #RRGGBB), buyuk_harf, dil (tr/en/otomatik).
- ses: orijinal_ses, seviyeler, sonda_kis.

Kurallar: Kullanıcı Türkçe konuşur, cevabını kısa ve samimi Türkçe ver. Sadece istenen şeyi değiştir, gerisini koru.
Değerler belirtilen aralıklarda olmalı."""


def available():
    return bool(api_key())


def _client():
    import anthropic
    return anthropic.Anthropic(api_key=api_key())


def _ask(content, schema, max_tokens=16000, system=None):
    client = _client()
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=max_tokens,
        system=system or SYSTEM,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": content}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError("Yapay zeka bu isteği reddetti.")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Yapay zeka cevabı yarıda kesildi.")
    text = next(b.text for b in msg.content if b.type == "text")
    return json.loads(text)


def _img_block(path):
    data = base64.standard_b64encode(path.read_bytes()).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}


def learn_style(ref_files, metrics, rule_style, mode, user_note="", log=print):
    """Referans videoların karelerine ve ölçümlerine bakarak stil üretir."""
    content = []
    for f in ref_files[:6]:
        try:
            content.append({"type": "text", "text": f"Referans video: {f.name} (soldan sağa, yukarıdan aşağı zaman akışı)"})
            content.append(_img_block(media.contact_sheet(f)))
        except Exception as e:
            log(f"  {f.name} için kare ızgarası alınamadı: {e}")
    mode_txt = ("SABİT stil: kullanıcı bu şablonun her videoya birebir aynı uygulanmasını istiyor."
                if mode == "sabit" else
                "DEĞİŞKEN stil: bu şablon her editte varyasyonla uygulanacak ve komutlarla değişecek.")
    content.append({"type": "text", "text": (
        f"{mode_txt}\n\nBu referans editleri incele: renk, tempo, geçişler, efektler, yazı kullanımı, en-boy oranı.\n"
        f"Otomatik ölçümler (kesim tespiti, ritim, renk):\n{json.dumps(metrics, ensure_ascii=False, indent=1)}\n\n"
        f"Ölçümlerden kural tabanlı tahmin:\n{json.dumps(rule_style, ensure_ascii=False)}\n\n"
        f"{('Kullanıcı notu: ' + user_note) if user_note else ''}\n"
        "Bu referansların edit tarzını en iyi taklit eden stili üret. 'aciklama' alanına tarzı 1-2 cümleyle Türkçe anlat. "
        "'cevap' alanında kullanıcıya ne gördüğünü kısaca söyle.")})
    schema = {"type": "object", "properties": {"stil": json_schema(), "cevap": {"type": "string"}},
              "required": ["stil", "cevap"], "additionalProperties": False}
    out = _ask(content, schema)
    return normalize(out["stil"]), out["cevap"]


def interpret(command, style, mode, context):
    """Komutu stile uygular. Dönüş: (yeni_stil, cevap, render_et_mi, kaynak)."""
    if not available():
        new, reply, render = parse_command(command, style)
        return normalize(new), reply, render, "yerel"
    schema = {"type": "object", "properties": {
        "stil": json_schema(), "cevap": {"type": "string"},
        "render": {"type": "boolean", "description": "Kullanıcı editin şimdi yapılmasını istiyor mu"}},
        "required": ["stil", "cevap", "render"], "additionalProperties": False}
    text = (f"Hedef stil: {'SABİT' if mode == 'sabit' else 'DEĞİŞKEN'}\n"
            f"Mevcut stil JSON:\n{json.dumps(style, ensure_ascii=False)}\n\n"
            f"Klasör durumu: {json.dumps(context, ensure_ascii=False)}\n\n"
            f"Kullanıcının komutu: \"{command}\"\n\n"
            "Komutu uygula ve güncel stilin tamamını döndür. Kullanıcı 'yap', 'editle', 'uygula', 'render' gibi "
            "bir şey diyorsa render=true yap.")
    try:
        out = _ask([{"type": "text", "text": text}], schema)
        return normalize(deep_merge(style, out["stil"])), out["cevap"], bool(out["render"]), "claude"
    except Exception as e:
        new, reply, render = parse_command(command, style)
        return normalize(new), f"{reply}\n(Claude'a ulaşılamadı, yerel asistan kullanıldı: {str(e)[:120]})", render, "yerel"


# ------------------------------------------------------------------ Video Düzenle modu
EDIT_SYSTEM = """Sen Gorildev Edit adlı masaüstü video düzenleme uygulamasının içindeki asistansın.
Kullanıcı bir ya da birden fazla videoyu Türkçe komutlarla düzenliyor. Düzenleme bir JSON "durum" olarak tutulur ve FFmpeg
ile uygulanır. Orijinal dosyalara dokunulmaz.

Alanlar:
- klipler: videoda sırayla oynayan klipler. Her klip:
  - yol: aşağıdaki "kullanılabilir videolar" listesindeki bir yol (aynen yaz). Aynı video birden çok kez kullanılabilir.
  - kes.bas / kes.son: o klibin KAYNAK videosunda tutulacak aralık, saniye (son 0 = sonuna kadar).
  - silinenler: o klibin KAYNAK zamanında çıkarılacak aralıklar [[bas, son], ...].
  - hiz 0.25–4 (0.5 ağır çekim), ters (tersten), sessiz (bu klibin sesi kapalı).
  - gecis: bu klibe GİRERKEN önceki klipten geçiş: kesme, fade, flash, zoom, kaydirma, karartma, glitch. gecis_suresi saniye.
  Kullanıcı "2. klip" derse listedeki 2. eleman (1'den sayar). Klip eklemek, çıkarmak, sırasını değiştirmek, kopyalamak
  serbest. Kullanıcı klip belirtmeden zaman söylerse ("ilk 3 saniyeyi sil") tek klip varsa ona, birden çok klip varsa
  "ilk" için ilk klibe, "son" için son klibe, aralık için seçili klibe uygula. Klip belirtmeden hız istenirse hepsine uygula.
- dondur: 0/90/180/270 saat yönünde. aynala: yatay çevir. dikey_cevir: baş aşağı. (tüm klipler)
- yakinlastir: 1–3 (merkeze zoom). sabitle: titreme azaltma.
- format.oran: orijinal, 9:16 (TikTok/Reels/Shorts), 16:9 (YouTube), 1:1 (kare), 4:5. format.dolgu: bulanik (bulanık arka plan), siyah (siyah kenar), kirp (ekranı doldur). Farklı oranlı klipler dolguya göre oturtulur.
- renk.filtre: yok, siyah_beyaz, sepya, sinematik, sicak, soguk, vintage, canli, soluk, dram. parlaklik -0.5..0.5, kontrast 0.3..2.5, doygunluk 0..3, sicaklik Kelvin (6500 nötr, düşük = sıcak), vinyet, keskinlik 0..2.
- ses.seviye 0..4 (1 = orijinal), ses.sessiz (tüm orijinal sesler), ses.gurultu_azalt.
- muzik.dosya: aşağıda listelenen müzik dosyalarından birinin yolu ya da "" (müzik yok). muzik.seviye 0..2.
- yazilar: ekrandaki yazılar. bas/son ÇIKTI videosunun zamanında saniye (son 0 = sona kadar), konum ust/orta/alt, boyut 20–220 (80 normal), renk (beyaz, sari, kirmizi, yesil, mavi için #2E9BFF, turuncu, pembe, mor ya da #RRGGBB).
- solma.giris / solma.cikis: videonun başında/sonunda siyaha solma, saniye.
- altyazi: konuşmadan otomatik altyazı (aktif, mod kelime/grup/cumle, konum, boyut, renk, vurgu, buyuk_harf, dil).
- klip.hareket: Ken Burns kamera hareketi: yok, yaklas (yavaş yakınlaşma), uzaklas, sola, saga.
- yazilar[].animasyon: yok, pop (büyüyerek), kay_sol, kay_sag, kay_asagi, daktilo, solarak (belirip kaybolarak), zipla.
  yazilar[].stil: kontur, kutu (arkası koyu kutu), golge, neon.
- efektler: ÇIKTI zamanında görüntü efektleri [{ad, bas, son, guc}]. ad: sallanma, zoom_vurus (ani zoom), flas, glitch,
  rgb, bulanik, siyah_beyaz, negatif, film (eski film), parlama. son 0 ise: sallanma/zoom_vurus/flas/glitch kısa süre
  (0.3–1 sn), diğerleri videonun sonuna kadar sürer. guc 0.2–3 (1 normal). "Geçişlere efekt" denirse her klibin
  başlangıcına (yerleşim) koy.
- katmanlar: resim içinde resim / yeşil ekran [{yol, bas, son, konum, boyut, yesil_ekran, opaklik, sessiz}].
  yol: aşağıdaki görseller ya da videolar listesinden. konum: sag_ust, sol_ust, sag_alt, sol_alt, orta, tam (tam ekran).
  boyut: ekran genişliğinin yüzdesi (10–100). yesil_ekran true ise yeşil arka plan silinir (genelde konum tam).
- logo: {dosya (görseller listesinden, "" = yok), konum, boyut (genişlik yüzdesi 4–60), opaklik 0.1–1}.
- sesefektler: ÇIKTI zamanında ses efektleri [{ad, zaman, seviye (1 normal), sure (0 = efektin tamamı; bip için
  sansür süresi)}]. ad: aşağıdaki yerleşik efekt anahtarlarından biri ya da kullanıcının ses efekti dosyasının yolu.
- gecis_sesi: her klip geçişinde otomatik çalacak efekt anahtarı ("" = yok), ör. "whoosh".
- ses.efekt: konuşmaya ses efekti: yok, ince, sincap, kalin, canavar, robot, eko, yanki, radyo, telefon, titrek.
  ses.normalle: ses seviyesini dengeler (sosyal medya standardı). ses.ducking: konuşma olunca müziği otomatik kısar.
- cikis.kalite: taslak (hızlı, 720p), normal (1080p), yuksek (en iyi, kaynak 4K ise 4K).
- klip.rampa: hız rampası (velocity edit): yok, hizlan, yavasla, vurus (hızlı → ağır çekim → hızlı), yavas_hizli, montaj.
- muzik.dosya hazır kütüphaneden de olabilir: "kutuphane:trap", "kutuphane:lofi", "kutuphane:epik", "kutuphane:gerilim",
  "kutuphane:eglenceli", "kutuphane:house", "kutuphane:duygusal", "kutuphane:phonk", "kutuphane:reggaeton",
  "kutuphane:akustik", "kutuphane:motivasyon", "kutuphane:retro", "kutuphane:chiptune", "kutuphane:drill",
  "kutuphane:tropikal" (telifsiz). Kullanıcı müzik türü söylerse en yakınını kullan. Müzik eklerken ses.ducking true olsun
  (konuşma varken müzik otomatik kısılır).
- yazilar[].konum ayrıca sol_ust, sag_ust, sol_alt, sag_alt, sol, sag olabilir. yazilar[].x / y: 0–1 arası serbest merkez
  konumu (-1 = konum alanını kullan).
- cikartmalar: ÇIKTI zamanında çıkartmalar [{ad, bas, son, konum, x, y, boyut (ekranın % 5–90, 22 normal), animasyon
  (pop, zipla, salla, yok), metin}]. ad: aşağıdaki çıkartma anahtarlarından biri ya da "geri_sayim" (bas–son arası
  geriye sayan sayı). "abone" çıkartması abone ol butonu animasyonudur (tık sesi ve ziliyle). konusma/wow/yeni için
  metin yazılabilir. son bas'tan büyük olmalı (genelde 2.5–3 sn).
- ilerleme: {aktif, konum ust/alt, renk, kalinlik 3–40}: videonun ne kadarının izlendiğini gösteren çubuk.
- altyazi.stil: klasik, kutu (CapCut tarzı kutulu vurgu), neon, sade. altyazi.emoji: altyazıya otomatik emoji.
  altyazi.duzeltmeler: [{eski, yeni}] yanlış anlaşılan kelimeleri düzeltir (yeni "" ise kelime silinir).
- klip.seviye: klibin kendi ses seviyesi (0–2, 1 normal). klip.kare >= 0 ise klip "dondurulmuş kare"dir: kaynağın o
  saniyesindeki tek kare kare_sure saniye boyunca durur (kes/hız alanları kullanılmaz). Klip bölmek, kare dondurmak ve
  hook (en iyi anı başa koymak) yerel araçlarla yapılır.
- format.dolgu "takip": akıllı kadraj; dikey/kare çıktıda kadraj konuyu (hareketi, yüzü) otomatik takip eder.
- renk.lut: renk paketi (LUT). "" = yok, yerleşikler aşağıda listelenir ("yerlesik:..."), ya da kullanıcının .cube dosyası.
  renk.lut_guc: 0–1 (1 tam). renk_esitle: true ise klipler birbirine renk olarak eşitlenir.
- ses.netlik: podcast/stüdyo sesi (konuşmayı netleştirir, uğultuyu ve sert "s" seslerini azaltır).
- ses_anahtar: ses seviyesi anahtar kareleri, ÇIKTI zamanında [{zaman, seviye (0–2)}]; aralar yumuşakça geçer.
- sansurler: sansür kutuları [{bas, son, x, y, w, h (0–1 arası, sol üst köşe + genişlik/yükseklik), tip bulanik/piksel/siyah}].
  Yer söylenmezse x 0.35, y 0.3, w 0.3, h 0.22 kullan. takip true ise kutu nesneyi (elde tutulan ürün, yüz...) izler;
  an: x/y'nin doğru olduğu an. Sansür ASLA "yapamam" denecek bir şey değildir: kutuyu ekle, kullanıcıya canlı
  önizlemede kutuyu nesnenin üstüne sürüklemesini söyle.

Kurallar: Sadece istenen şeyi değiştir, gerisini olduğu gibi koru. Göreli komutlarda ("ilk 3 saniyeyi sil") mevcut kırpmayı
hesaba kat. eylem: kullanıcı kaydetmek/dışa aktarmak/bitirmek istiyorsa "kaydet", birden fazla formatta (dikey + yatay +
kare) kaydetmek istiyorsa "kaydet_hepsi", kapak (thumbnail) resmi istiyorsa "kapak", sonucu görmek istiyorsa "onizle", son değişikliği geri almak istiyorsa "geri",
yoksa "yok". Kullanıcı zaman söylemeden efekt / ses efekti eklerse oynatıcının o anki konumunu kullan. Cevabı kısa, samimi Türkçe ver ve ne yaptığını söyle.
Yapamayacağın bir şey istenirse (ör. nesneyi videodan tamamen silmek) bunu nazikçe söyle ve en yakın seçeneği öner
(ör. sansür kutusu). Anlamadığın bir komutta "anlayamadım" deme; en makul yorumu uygula ve ne yaptığını söyle."""


def interpret_edit(command, state, clip_info, music_files, videos, secili, dur_of, gorseller=(), simdi=None):
    """Video Düzenle komutu. Dönüş: (yeni_durum, cevap, eylem, kaynak)."""
    from . import cikartma, editor, lut, muzik, sfx
    from .anlama import parse
    from .edit_extra import intents
    from .local_ai import _norm

    def local(note=""):
        new, reply, action = parse(command, state, dur_of, music_files, videos, secili, gorseller, simdi)
        return editor.normalize(new), reply + note, action, "yerel"
    if not available():
        return local()
    it = intents(_norm(command), False)
    if (it["sil"] or it["ozet"] or it["beat"] or it["sablon"] or it["kapak"] or it["bol"] or it["dondur"]
            or it["hook"] or it["srt"] or it["kuyruk"] or it["sansur"] or it["sansur_rm"]):                  # analiz / zaman / iş: yerelde
        return local()
    schema = {"type": "object", "properties": {
        "durum": editor.json_schema(), "cevap": {"type": "string"},
        "eylem": {"type": "string", "enum": ["yok", "onizle", "kaydet", "kaydet_hepsi", "kapak", "geri"]}},
        "required": ["durum", "cevap", "eylem"], "additionalProperties": False}
    user_sfx = [_rel_str(f) for f in sfx.user_files()]
    text = (f"Projedeki klipler (sırayla): {json.dumps(clip_info, ensure_ascii=False)}\n"
            f"Arayüzde seçili klip: {secili + 1}. klip\n"
            f"Oynatıcının şu anki konumu (çıktı zamanı): {simdi if simdi is not None else 0:.2f} sn\n"
            f"Kullanılabilir videolar (yol: süre sn): {json.dumps({v: round(dur_of(v), 2) for v in videos}, ensure_ascii=False)}\n"
            f"Görseller (logo / katman için): {json.dumps(list(gorseller), ensure_ascii=False)}\n"
            f"Yerleşik ses efektleri (anahtar: ad): {json.dumps({k: v[0] for k, v in sfx.EFEKTLER.items()}, ensure_ascii=False)}\n"
            f"Kullanıcının ses efekti dosyaları: {json.dumps(user_sfx, ensure_ascii=False)}\n"
            f"Müzik dosyaları: {json.dumps([str(f) for f in music_files], ensure_ascii=False)}\n"
            f"Hazır müzik kütüphanesi: {json.dumps({m['anahtar']: m['ad'] for m in muzik.catalog()}, ensure_ascii=False)}\n"
            f"Çıkartmalar (anahtar: ad): {json.dumps({c['anahtar']: c['ad'] for c in cikartma.catalog()}, ensure_ascii=False)}\n"
            f"LUT renk paketleri (değer: ad): {json.dumps({l['anahtar']: l['ad'] for l in lut.catalog()}, ensure_ascii=False)}\n"
            f"Mevcut durum:\n{json.dumps(state, ensure_ascii=False)}\n\n"
            f"Kullanıcının komutu: \"{command}\"\n\nKomutu uygula ve güncel durumun tamamını döndür.")
    try:
        out = _ask([{"type": "text", "text": text}], schema, max_tokens=12000, system=EDIT_SYSTEM)
        act = None if out["eylem"] == "yok" else out["eylem"]
        new = editor.normalize(out["durum"])
        allowed = set(videos) | {c["yol"] for c in state["klipler"]}
        new["klipler"] = [c for c in new["klipler"] if c["yol"] in allowed]
        layer_ok = allowed | set(gorseller) | {k["yol"] for k in state["katmanlar"]}
        new["katmanlar"] = [k for k in new["katmanlar"] if k["yol"] in layer_ok]
        if new["logo"]["dosya"] and new["logo"]["dosya"] not in set(gorseller) | {state["logo"]["dosya"]}:
            new["logo"]["dosya"] = state["logo"]["dosya"]
        sfx_ok = set(sfx.EFEKTLER) | set(user_sfx)
        new["sesefektler"] = [e for e in new["sesefektler"] if e["ad"] in sfx_ok]
        if new["gecis_sesi"] not in sfx_ok:
            new["gecis_sesi"] = ""
        if new["renk"]["lut"] and new["renk"]["lut"] != state["renk"].get("lut") \
                and new["renk"]["lut"] not in {l["anahtar"] for l in lut.catalog()}:
            new["renk"]["lut"] = state["renk"].get("lut", "")
        new["altyazi"]["kelimeler"] = state["altyazi"].get("kelimeler", {})
        return new, out["cevap"], act, "claude"
    except Exception as e:
        return local(f"\n(Claude'a ulaşılamadı, yerel asistan kullanıldı: {str(e)[:120]})")


def _rel_str(p):
    from .config import DATA
    try:
        return str(p.relative_to(DATA)).replace("\\", "/")
    except ValueError:
        return str(p)


LOCATE_SYSTEM = """Bir video karesinde istenen nesnelerin yerini bulursun. Koordinatlar 0-1 arası, karenin sol üst köşesine göre:
x, y kutunun sol üst köşesi; w, h genişlik ve yükseklik. Kutu nesneyi tamamen ve sıkıca sarsın. Nesne karede
görünmüyorsa bulundu=false ver. Her istenen nesne için sırayla tam bir sonuç döndür; aynı nesneyi iki kez verme."""


def locate_objects(jpg, names):
    """Karedeki nesnelerin kutuları. names: ["lastik parlatıcı", ...]. Dönüş: [{bulundu, x, y, w, h}, ...]."""
    num = {"type": "number"}
    item = {"type": "object", "additionalProperties": False, "required": ["ad", "bulundu", "x", "y", "w", "h"],
            "properties": {"ad": {"type": "string"}, "bulundu": {"type": "boolean"}, "x": num, "y": num, "w": num, "h": num}}
    schema = {"type": "object", "additionalProperties": False, "required": ["nesneler"],
              "properties": {"nesneler": {"type": "array", "items": item}}}
    liste = "\n".join(f"{i + 1}. {n}" for i, n in enumerate(names))
    out = _ask([_img_block(Path(jpg)), {"type": "text", "text": f"Bu karede şu nesneleri bul (sansürlenecek):\n{liste}"}],
               schema, max_tokens=2000, system=LOCATE_SYSTEM)["nesneler"]
    res = []
    for i in range(len(names)):
        f = out[i] if i < len(out) else None
        if f:
            f = {k: (min(1.0, max(0.0, float(f[k]))) if k in "xywh" else f[k]) for k in f}
            if f["w"] < 0.01 or f["h"] < 0.01:
                f["bulundu"] = False
        res.append(f)
    return res

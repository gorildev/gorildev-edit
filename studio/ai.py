"""Uygulamanın içindeki yapay zeka: referans videoları görür, komutları anlar.

Claude API anahtarı varsa Claude kullanılır; yoksa yerel (kural tabanlı) Türkçe komut
çözücü devreye girer.
"""
import base64
import json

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

Kurallar: Sadece istenen şeyi değiştir, gerisini olduğu gibi koru. Göreli komutlarda ("ilk 3 saniyeyi sil") mevcut kırpmayı
hesaba kat. eylem: kullanıcı kaydetmek/dışa aktarmak/bitirmek istiyorsa "kaydet", sonucu görmek istiyorsa "onizle", son
değişikliği geri almak istiyorsa "geri", yoksa "yok". Cevabı kısa, samimi Türkçe ver ve ne yaptığını söyle.
Yapamayacağın bir şey istenirse (ör. nesne silme) bunu nazikçe söyle ve en yakın seçeneği öner."""


def interpret_edit(command, state, clip_info, music_files, videos, secili, dur_of):
    """Video Düzenle komutu. Dönüş: (yeni_durum, cevap, eylem, kaynak)."""
    from . import editor
    from .edit_commands import parse
    if not available():
        new, reply, action = parse(command, state, dur_of, music_files, videos, secili)
        return editor.normalize(new), reply, action, "yerel"
    schema = {"type": "object", "properties": {
        "durum": editor.json_schema(), "cevap": {"type": "string"},
        "eylem": {"type": "string", "enum": ["yok", "onizle", "kaydet", "geri"]}},
        "required": ["durum", "cevap", "eylem"], "additionalProperties": False}
    text = (f"Projedeki klipler (sırayla): {json.dumps(clip_info, ensure_ascii=False)}\n"
            f"Arayüzde seçili klip: {secili + 1}. klip\n"
            f"Kullanılabilir videolar (yol: süre sn): {json.dumps({v: round(dur_of(v), 2) for v in videos}, ensure_ascii=False)}\n"
            f"Müzik dosyaları: {json.dumps([str(f) for f in music_files], ensure_ascii=False)}\n"
            f"Mevcut durum:\n{json.dumps(state, ensure_ascii=False)}\n\n"
            f"Kullanıcının komutu: \"{command}\"\n\nKomutu uygula ve güncel durumun tamamını döndür.")
    try:
        out = _ask([{"type": "text", "text": text}], schema, max_tokens=12000, system=EDIT_SYSTEM)
        act = None if out["eylem"] == "yok" else out["eylem"]
        new = editor.normalize(out["durum"])
        allowed = set(videos) | {c["yol"] for c in state["klipler"]}
        new["klipler"] = [c for c in new["klipler"] if c["yol"] in allowed]
        return new, out["cevap"], act, "claude"
    except Exception as e:
        new, reply, action = parse(command, state, dur_of, music_files, videos, secili)
        return (editor.normalize(new), f"{reply}\n(Claude'a ulaşılamadı, yerel asistan kullanıldı: {str(e)[:120]})",
                action, "yerel")

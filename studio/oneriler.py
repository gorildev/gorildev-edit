"""Öneri motoru: videoyu inceler, ne yapılabileceğini ÖNERİR; hiçbir şeyi kendiliğinden değiştirmez.

Kullanıcı önerileri tek tek seçer / düzenler, onaylayınca `*_uygula` fonksiyonları yalnızca seçilenleri uygular.
- sessizlik: konuşmadaki boşluklar (eşik ayarlı, nefes payı bırakır)
- ritim: müziğin vuruşları, güçlü vuruşlar, drop'lar ve videodaki sahne değişimleri
- ruzo: Instagram / TikTok için hazır paket (fade, kesim kararması, altyazı, hook + başlık, kapak)
"""
import copy
import importlib.util
import json
import re

import numpy as np

from . import editor, media, muzik, smart
from .config import DATA, load_settings, save_settings


# ------------------------------------------------------------------ yardımcılar
def _durs(st, dur_of):
    return [dur_of(c["yol"]) for c in st["klipler"]]


def _out_time(st, durs, lay, ci, src):
    m = editor.map_time(st["klipler"][ci], durs[ci], src)
    return None if m is None else lay[ci]["bas"] + m


def _clip_by_id(st, cid):
    return next((i for i, c in enumerate(st["klipler"]) if c["id"] == cid), None)


# ------------------------------------------------------------------ sessizlik
def sessizlik(st, dur_of, esik=0.5, min_sure=0.45, nefes=0.15):
    """Konuşmadaki sessiz yerler (çıktı zamanında). esik 0-1: büyüdükçe daha çok yer 'sessiz' sayılır.
    nefes: her boşluğun iki yanında bırakılan doğal nefes payı (sn). Hiçbir şey silinmez, sadece liste döner."""
    durs = _durs(st, dur_of)
    lay, _ = editor.layout(st, durs)
    out = []
    for ci, c in enumerate(st["klipler"]):
        if c["kare"] >= 0 or c["sessiz"]:
            continue
        p = editor.clip_path(c)
        if not p.is_file() or not media.probe(p).get("has_audio"):
            continue
        db = smart._loudness(p)
        if len(db) < 10:
            continue
        floor, speech = np.percentile(db, 10), np.percentile(db, 90)
        if speech - floor < 6:
            continue
        thr = floor + (speech - floor) * (0.12 + 0.36 * max(0.0, min(1.0, esik)))
        quiet = np.convolve((db < thr).astype(float), np.ones(5) / 5, mode="same") > 0.6
        H = smart.HOP
        keep = editor.keep_segments(c, durs[ci])
        i, n = 0, len(quiet)
        while i < n:
            if not quiet[i]:
                i += 1
                continue
            j = i
            while j < n and quiet[j]:
                j += 1
            if (j - i) * H < min_sure:
                i = j
                continue
            a, b = i * H + (nefes if i > 0 else 0), j * H - (nefes if j < n else 0)
            i = j
            if b - a < 0.1:
                continue
            for s0, e0 in keep:                      # yalnızca videoda kalan kısımlar
                aa, bb = max(a, s0), min(b, e0)
                if bb - aa < 0.1:
                    continue
                oa = _out_time(st, durs, lay, ci, aa)
                ob = _out_time(st, durs, lay, ci, max(aa, bb - 0.01))
                if oa is None or ob is None:
                    continue
                oa, ob = sorted((oa, ob))
                out.append({"id": f"{c['id']}@{aa:.2f}", "ci": ci, "klip": c["id"], "a": round(aa, 3), "b": round(bb, 3),
                            "bas": round(oa, 2), "son": round(ob + 0.01, 2), "sure": round(bb - aa, 2)})
    out.sort(key=lambda x: x["bas"])
    return out


def sessizlik_uygula(st, secilen):
    """Sadece kullanıcının onayladığı boşlukları siler: [{"klip", "a", "b"}]."""
    s = copy.deepcopy(st)
    n, kaz = 0, 0.0
    for x in secilen:
        ci = _clip_by_id(s, x.get("klip"))
        if ci is None:
            continue
        a, b = float(x["a"]), float(x["b"])
        if b - a < 0.05:
            continue
        s["klipler"][ci]["silinenler"].append([a, b])
        s["klipler"][ci] = editor.normalize_clip(s["klipler"][ci])
        n += 1
        kaz += b - a
    return s, n, round(kaz, 1)


# ------------------------------------------------------------------ müzik ritmi + sahneler
def _music_path(st):
    f = st["muzik"]["dosya"]
    if not f:
        return None
    if f.startswith(muzik.PREFIX):
        try:
            return muzik.path(f[len(muzik.PREFIX):])
        except KeyError:
            return None
    p = DATA / f
    return p if p.is_file() else None


def _beat_strength(path, beats):
    a = media.read_audio(path, sr=11025, max_seconds=400)
    if a is None or not beats:
        return [0.0] * len(beats)
    sr = 11025
    out = []
    for t in beats:
        i = int(t * sr)
        seg = a[max(0, i - 200): i + 1500]
        # düşük frekans ağırlıklı enerji (kick)
        lo = np.convolve(seg, np.ones(24) / 24, mode="same") if len(seg) > 30 else seg
        out.append(float(np.sqrt((lo ** 2).mean())) if len(lo) else 0.0)
    m = max(out) or 1.0
    return [round(x / m, 3) for x in out]


def _drops(beats, strength):
    """Enerjinin birden sıçradığı vuruşlar (drop): önceki 8 vuruşun ortalaması ile sonraki 4 vuruş karşılaştırılır."""
    out = []
    for k in range(8, len(beats) - 4):
        before = np.mean(strength[k - 8:k])
        after = np.mean(strength[k:k + 4])
        if after > 0.55 and after > before * 1.55:
            if not out or beats[k] - out[-1] > 8:
                out.append(beats[k])
    return out


def _scene_changes(st, durs, lay):
    """Klip içindeki sahne değişimleri (görüntünün birden değiştiği anlar), çıktı zamanında."""
    out = []
    for ci, c in enumerate(st["klipler"]):
        if c["kare"] >= 0:
            continue
        p = editor.clip_path(c)
        if not p.is_file():
            continue
        try:
            fr = media.read_frames(p, fps=4.0, w=48, h=48, max_seconds=600)
        except Exception:
            continue
        if fr is None or len(fr) < 4:
            continue
        f = np.asarray(fr, np.float32)
        d = np.abs(np.diff(f, axis=0)).reshape(len(f) - 1, -1).mean(axis=1)
        if not len(d):
            continue
        thr = max(18.0, float(np.median(d)) * 4)
        last = -9.0
        for k, v in enumerate(d):
            t = (k + 1) / 4.0
            if v > thr and t - last > 1.5:
                o = _out_time(st, durs, lay, ci, t)
                if o is not None and 0.5 < o - lay[ci]["bas"] < lay[ci]["uzunluk"] - 0.5:
                    out.append({"zaman": round(o, 2), "guc": round(float(v / thr), 2), "ci": ci})
                last = t
    return out


def ritim(st, dur_of):
    """Müzik ritmi ve sahne analizi. Dönüş: {"bpm", "vuruslar", "guclu", "droplar", "sahneler", "kesimler", "oneriler"}.
    Vuruşlar çıktı zamanındadır (müziğin videodaki başlangıcı ve kaçıncı saniyeden başladığı hesaba katılır)."""
    durs = _durs(st, dur_of)
    lay, total = editor.layout(st, durs)
    kes = [round(l["bas"], 2) for l in lay[1:]]
    res = {"bpm": 0, "vuruslar": [], "guclu": [], "droplar": [], "sahneler": _scene_changes(st, durs, lay),
           "kesimler": kes, "oneriler": [], "muzik": bool(st["muzik"]["dosya"])}
    mp = _music_path(st)
    if mp is None:
        return res
    bpm, beats = media.detect_beats(mp, max_seconds=400)
    if not beats:
        return res
    strength = _beat_strength(mp, beats)
    drops_src = _drops(beats, strength)
    m = st["muzik"]
    tlen = media.probe(mp).get("duration") or (beats[-1] + 1)
    giris, son = m["giris"], (m["son"] or total)

    def to_out(bt):                                   # müzik döngüye girer: her turda tekrar
        res_ = []
        span = tlen - m["bas"]
        if span <= 0.5:
            return res_
        k = 0
        while True:
            o = giris + (bt - m["bas"]) + k * span
            if o > min(son, total) + 1e-3:
                break
            if bt >= m["bas"] and o >= giris:
                res_.append(round(o, 3))
            k += 1
            if k > 50:
                break
        return res_

    vur, guc = [], []
    for bt, sg in zip(beats, strength):
        for o in to_out(bt):
            vur.append(o)
            guc.append(sg)
    order = np.argsort(vur)
    vur = [vur[i] for i in order]
    guc = [guc[i] for i in order]
    droplar = sorted(o for d in drops_src for o in to_out(d))
    thr = float(np.percentile(guc, 75)) if guc else 1
    guclu = [t for t, g in zip(vur, guc) if g >= thr]
    res.update(bpm=round(bpm, 1), vuruslar=vur, guc=guc, guclu=guclu, droplar=droplar)
    beat_len = 60.0 / bpm if bpm else 0.5

    def near(t, pool, tol):
        if not pool:
            return None
        k = int(np.argmin([abs(p - t) for p in pool]))
        return pool[k] if abs(pool[k] - t) <= tol else None

    ons = []
    # 1) var olan kesimleri en yakın vuruşa oturt
    for i, l in enumerate(lay[1:], start=1):
        t = l["bas"]
        b = near(t, vur, min(0.4, beat_len * 0.6))
        if b is not None and abs(b - t) > 0.04:
            ons.append({"id": f"kay:{st['klipler'][i]['id']}", "tur": "kesim_ritme", "ci": i, "klip": st["klipler"][i]["id"],
                        "zaman": round(t, 2), "hedef": round(b, 2),
                        "metin": f"{i}→{i + 1}. klip kesimini vuruşa oturt ({t:.2f} → {b:.2f} sn)"})
    # 2) güçlü vuruşa denk gelen kesimlere geçiş
    for i, l in enumerate(lay[1:], start=1):
        t = l["bas"]
        if near(t, droplar, beat_len):
            g = "flash"
        elif near(t, guclu, beat_len * 0.5):
            g = "zoom"
        else:
            continue
        if st["klipler"][i]["gecis"] == g:
            continue
        ons.append({"id": f"gec:{st['klipler'][i]['id']}", "tur": "gecis", "ci": i, "klip": st["klipler"][i]["id"],
                    "zaman": round(t, 2), "gecis": g, "sure": round(min(0.5, max(0.15, beat_len / 2)), 2),
                    "metin": f"{t:.1f}. sn kesimine {editor.GECIS_AD[g]} geçiş (güçlü vuruş)"})
    # 3) drop anlarına vuruş efekti
    for d in droplar:
        if any(abs(e["bas"] - d) < 0.3 for e in st["efektler"]):
            continue
        ons.append({"id": f"drop:{d:.2f}", "tur": "efekt", "zaman": round(d, 2), "efekt": "zoom_vurus",
                    "metin": f"{d:.1f}. sn drop: ani zoom vuruşu"})
    # 4) sahne değişimlerini vuruşa göre böl
    for sc in res["sahneler"]:
        b = near(sc["zaman"], vur, beat_len * 0.5)
        if b is not None:
            ons.append({"id": f"bol:{b:.2f}", "tur": "bol", "zaman": round(b, 2),
                        "metin": f"{b:.1f}. sn: sahne değişiyor, vuruşta böl (sonra ayrı düzenlersin)"})
    # 5) en güçlü kısmı en önemli sahneyle eşle: müziği ilk drop'u videonun en çarpıcı anına gelecek şekilde başlat
    if drops_src:
        try:
            best = smart.find_hook(st, dur_of, 2.0)
        except Exception:
            best = None
        if best:
            tgt = _out_time(st, durs, lay, best["ci"], best["a"])
            if tgt is not None and tgt > 0.5:
                d0 = next((d for d in drops_src if d - tgt >= 0), None)
                if d0 is not None:
                    nb = round(d0 - (tgt - giris), 2)
                    if nb >= 0 and abs(nb - m["bas"]) > 0.3:
                        ons.append({"id": "muzik_bas", "tur": "muzik_bas", "bas": nb, "zaman": round(tgt, 2),
                                    "metin": f"Müziğin drop'u videonun en çarpıcı anına ({tgt:.1f}. sn) gelsin: "
                                             f"parça {nb:.1f}. saniyesinden başlasın"})
    if m["fade_cikis"] < 1.0:
        ons.append({"id": "muzik_son", "tur": "muzik_son", "fade": 2.0, "metin": "Müzik videonun sonunda 2 sn'de yumuşakça bitsin"})
    res["oneriler"] = ons
    return res


def ritim_uygula(st, dur_of, secilen):
    """Seçilen ritim önerilerini ve kullanıcının seçtiği vuruşları uygular. Kesimi kaydırma ve bölme
    görüntünün sırasını bozmaz; yazı / efekt gibi öğeler çağıranda (app._remap) kareleriyle birlikte taşınır."""
    s = copy.deepcopy(st)
    done = []
    later = []
    for x in secilen:
        t = x.get("tur")
        if t == "gecis":
            ci = _clip_by_id(s, x.get("klip"))
            if ci:
                g = x.get("gecis") if x.get("gecis") in editor.GECISLER else "flash"
                s["klipler"][ci]["gecis"] = g
                s["klipler"][ci]["gecis_suresi"] = float(x.get("sure") or 0.3)
                done.append(f"{ci + 1}. klibe {editor.GECIS_AD[g]} geçiş")
        elif t in ("bol", "kesim_ritme", "gecis_ekle"):
            later.append(x)
    # zaman değiştirenler: sondan başa
    for x in sorted(later, key=lambda x: -float(x.get("zaman", 0))):
        durs = _durs(s, dur_of)
        t = x["tur"]
        try:
            if t in ("bol", "gecis_ekle"):
                s, ci = editor.split_at(s, durs, float(x.get("hedef", x["zaman"])))
                s = editor.normalize(s)
                if t == "gecis_ekle":
                    g = x.get("gecis") if x.get("gecis") in editor.GECISLER else "flash"
                    s["klipler"][ci + 1]["gecis"] = g
                    s["klipler"][ci + 1]["gecis_suresi"] = float(x.get("sure") or 0.3)
                    done.append(f"{float(x['zaman']):.1f}. sn vuruşunda {editor.GECIS_AD[g]} geçiş")
                else:
                    done.append(f"{float(x.get('hedef', x['zaman'])):.1f}. sn vuruşunda bölündü")
            elif t == "kesim_ritme":
                ci = _clip_by_id(s, x.get("klip"))
                if not ci:
                    continue
                delta = float(x["hedef"]) - float(x["zaman"])
                p = s["klipler"][ci - 1]
                if p["kare"] >= 0:
                    p["kare_sure"] = round(max(0.3, p["kare_sure"] + delta), 2)
                else:
                    d = durs[ci - 1]
                    end = p["kes"]["son"] if p["kes"]["son"] > p["kes"]["bas"] else d
                    new_end = round(min(d, max(p["kes"]["bas"] + 0.2, end + delta * p["hiz"])), 3)
                    if p["ters"]:
                        p["kes"]["bas"] = round(max(0.0, p["kes"]["bas"] - delta * p["hiz"]), 3)
                    else:
                        p["kes"]["son"] = 0.0 if new_end >= d - 0.01 else new_end
                done.append(f"{ci}→{ci + 1}. klip kesimi vuruşa oturdu")
        except RuntimeError as e:
            done.append(str(e).rstrip("."))
    # klipler değişti: yazı / sansür / efektler görüntüyle birlikte kaysın (müzik vuruşları sabit kalır)
    s, _ = editor.remap_overlays(editor.normalize(st), editor.normalize(s), dur_of)
    for x in secilen:
        t = x.get("tur")
        if t == "efekt":
            z = float(x["zaman"])
            ad = x.get("efekt") if x.get("efekt") in editor.EFEKTLER else "zoom_vurus"
            s["efektler"].append({"ad": ad, "bas": round(z, 2), "son": round(z + 0.5, 2), "guc": 1.0})
            done.append(f"{z:.1f}. sn {editor.EFEKT_AD.get(ad, ad).lower()}")
        elif t == "muzik_bas":
            s["muzik"]["bas"] = float(x["bas"])
            done.append(f"müzik {float(x['bas']):.1f}. saniyesinden başlıyor")
        elif t == "muzik_son":
            s["muzik"]["fade_cikis"] = float(x.get("fade") or 2.0)
            done.append("müzik sonda yumuşak bitiyor")
    return editor.normalize(s), done


# ------------------------------------------------------------------ RÜZO SPECIAL
RUZO_VARSAYILAN = {
    "fade_giris": 0.4, "fade_cikis": 0.6, "ses_giris": 0.3, "ses_cikis": 0.8,
    "kesim_gecis": "karartma", "kesim_sure": 0.25,
    "altyazi_stil": "hormozi", "altyazi_mod": "grup", "altyazi_giris": "pop", "altyazi_cikis": "solarak",
    "altyazi_konum": "orta", "hook_sure": 2.5, "baslik_stil": "etiket", "baslik_renk": "sari",
    "kapak_renk": "sari", "oran": "9:16",
}


def ruzo_ayar(yeni=None):
    """Rüzo varsayılanları (Ayarlar'da saklanır, bir sonraki videoda da aynı gelir)."""
    cur = {**RUZO_VARSAYILAN, **(load_settings().get("ruzo") or {})}
    if yeni:
        for k, v in yeni.items():
            if k in RUZO_VARSAYILAN and type(v) in (int, float, str) and (
                    isinstance(v, str) == isinstance(RUZO_VARSAYILAN[k], str)):
                cur[k] = v
        save_settings({"ruzo": cur})
    return cur


_SABLON_BASLIK = ["Sonuna kadar izle 👀", "Bunu kimse beklemiyordu", "Bu anı kaçırma!", "İnanamayacaksın…",
                  "Bunu görmen lazım", "Bekle ve gör 🔥"]


def _transcript(st, ci, a, b):
    """Kaynaktaki a–b arasında söylenenler (altyazı motoru kuruluysa; değilse boş)."""
    if not importlib.util.find_spec("faster_whisper"):
        return ""
    try:
        from . import captions
        c = st["klipler"][ci]
        ws = captions.transcribe(editor.clip_path(c), st["altyazi"]["dil"], lambda m: None)
        return " ".join(w["w"] for w in ws if a - 0.3 <= w["s"] <= b + 0.3).strip()
    except Exception:
        return ""


def hook_basligi(st, best, ad=""):
    """Hook için kısa, merak uyandıran başlık: yapay zeka varsa ondan, yoksa konuşmadan / hazır kalıplardan."""
    said = _transcript(st, best["ci"], best["a"], best["b"]) if best else ""
    from . import ai
    if ai.available():
        try:
            r = ai._ask(
                "Instagram Reels / TikTok videosunun ilk 3 saniyesine yazılacak, merak uyandıran, en fazla 6 kelimelik "
                f"Türkçe bir hook başlığı yaz. Dosya adı: {ad or '-'}. Videonun en çarpıcı anında söylenen: "
                f"{said or '(konuşma yok)'}. Emoji en fazla bir tane. Tırnak kullanma.",
                {"type": "object", "properties": {"baslik": {"type": "string"}}, "required": ["baslik"],
                 "additionalProperties": False}, max_tokens=300)
            t = str(r.get("baslik") or "").strip().strip('"“”')
            if 2 <= len(t) <= 60:
                return t
        except Exception:
            pass
    if said:
        words = said.split()
        t = " ".join(words[:6])
        t = (t + "…") if len(words) > 6 else t
        return t[:1].upper() + t[1:]
    k = int(sum(ord(ch) for ch in (ad or "x"))) % len(_SABLON_BASLIK)
    return _SABLON_BASLIK[k]


def ruzo_analiz(st, dur_of, ayar=None):
    """Rüzo önerileri. Hiçbir şey uygulanmaz; her öneri `secili` ve düzenlenebilir alanlarla döner."""
    a = {**ruzo_ayar(), **(ayar or {})}
    durs = _durs(st, dur_of)
    lay, total = editor.layout(st, durs)
    ons = []
    ons.append({"id": "fade", "tur": "fade", "secili": True, "giris": a["fade_giris"], "cikis": a["fade_cikis"],
                "ses_giris": a["ses_giris"], "ses_cikis": a["ses_cikis"],
                "metin": "Videonun başında / sonunda görüntü ve ses yumuşakça açılıp kapansın (ayrı ayrı ayarlanır)"})
    for i, l in enumerate(lay[1:], start=1):
        c = st["klipler"][i]
        if c["hook"]:
            continue
        ons.append({"id": f"kesim:{c['id']}", "tur": "kesim", "secili": True, "ci": i, "klip": c["id"],
                    "zaman": round(l["bas"], 2), "gecis": a["kesim_gecis"], "sure": a["kesim_sure"],
                    "metin": f"{l['bas']:.1f}. sn kesiminde kısa kararma geçişi"})
    has_audio = any(media.probe(editor.clip_path(c)).get("has_audio") for c in st["klipler"]
                    if editor.clip_path(c).is_file() and c["kare"] < 0)
    if has_audio:
        ons.append({"id": "altyazi", "tur": "altyazi", "secili": True, "stil": a["altyazi_stil"], "mod": a["altyazi_mod"],
                    "giris": a["altyazi_giris"], "cikis": a["altyazi_cikis"], "konum": a["altyazi_konum"],
                    "metin": "Otomatik altyazı (giriş / çıkış animasyonlu); satırları sonra tek tek silebilir, düzenleyebilirsin"})
    best = None
    if not any(c["hook"] for c in st["klipler"]):
        try:
            cands = smart.find_hook(st, dur_of, float(a["hook_sure"]), top=4)
        except Exception:
            cands = []
        if cands:
            best = cands[0]
            alt = []
            for c in cands:
                o = _out_time(st, durs, lay, c["ci"], c["a"])
                alt.append({"ci": c["ci"], "klip": st["klipler"][c["ci"]]["id"], "a": c["a"], "b": c["b"],
                            "zaman": round(o, 2) if o is not None else None})
            ons.append({"id": "hook", "tur": "hook", "secili": True, **alt[0], "adaylar": alt,
                        "metin": f"En çarpıcı an ({alt[0]['zaman']}. sn civarı, {c['b'] - c['a']:.1f} sn) videonun başına "
                                 f"kopyalansın; orijinal video olduğu gibi devam eder"})
    ad = st["klipler"][0]["yol"].rsplit("/", 1)[-1].rsplit(".", 1)[0] if st["klipler"] else ""
    title = hook_basligi(st, best, ad)
    ons.append({"id": "baslik", "tur": "baslik", "secili": True, "metin_yazi": title, "stil": a["baslik_stil"],
                "renk": a["baslik_renk"], "bas": 0.0, "son": float(a["hook_sure"]),
                "metin": "Hook başlığı (ilk saniyelerde ekranda)"})
    ons.append({"id": "kapak", "tur": "kapak", "secili": True, "baslik": title, "renk": a["kapak_renk"],
                "metin": "Reels kapağı (9:16, başlıklı) — Çıktılar klasörüne kaydedilir"})
    return {"oneriler": ons, "ayar": a, "sure": total}


def ruzo_uygula(st, dur_of, secilen):
    """Onaylanan Rüzo önerilerini uygular. Dönüş: (yeni durum, yapılanlar, kapak isteği ya da None)."""
    s = copy.deepcopy(st)
    done, kapak = [], None
    by = {x.get("tur"): x for x in secilen}
    for x in secilen:
        t = x.get("tur")
        if t == "fade":
            sl = s["solma"]
            for k_src, k in (("giris", "giris"), ("cikis", "cikis"), ("ses_giris", "ses_giris"), ("ses_cikis", "ses_cikis")):
                sl[k] = max(0.0, min(10.0, float(x.get(k_src) or 0)))
            done.append("görüntü ve ses fade giriş / çıkış")
        elif t == "kesim":
            ci = _clip_by_id(s, x.get("klip"))
            if ci:
                g = x.get("gecis") if x.get("gecis") in editor.GECISLER else "karartma"
                s["klipler"][ci]["gecis"] = g
                s["klipler"][ci]["gecis_suresi"] = max(0.1, min(2.0, float(x.get("sure") or 0.25)))
        elif t == "altyazi":
            al = s["altyazi"]
            al["aktif"] = True
            for k in ("stil", "mod", "giris", "cikis", "konum"):
                if x.get(k):
                    al[k] = x[k]
            done.append("animasyonlu altyazı")
        elif t == "kapak":
            kapak = {"baslik": str(x.get("baslik") or "")[:80], "renk": x.get("renk") or "sari"}
    n_kes = sum(1 for x in secilen if x.get("tur") == "kesim")
    if n_kes:
        done.append(f"{n_kes} kesimde kararma geçişi")
    h = by.get("hook")
    hook_len = 0.0
    if h:
        ci = _clip_by_id(s, h.get("klip"))
        if ci is not None:
            best = {"ci": ci, "a": float(h["a"]), "b": float(h["b"])}
            s = editor.normalize(smart.insert_hook(s, best, gecis="flash", gecis_suresi=0.25))
            hook_len = best["b"] - best["a"]
            done.append(f"hook: en çarpıcı {hook_len:.1f} sn başa kopyalandı")
    # başa eklenen kısım ve geçişler yüzünden kayan öğeleri karelerine taşı
    s, _ = editor.remap_overlays(editor.normalize(st), editor.normalize(s), dur_of)
    b = by.get("baslik")
    if b and str(b.get("metin_yazi") or "").strip():
        son = float(b.get("son") or 0) or (hook_len or 2.5)
        s["yazilar"].append({"metin": str(b["metin_yazi"]).strip()[:120], "bas": float(b.get("bas") or 0), "son": son,
                             "konum": "ust", "boyut": 86, "renk": b.get("renk") or "sari",
                             "stil": b.get("stil") or "etiket", "animasyon": "pop", "cikis": "solarak",
                             "font": "arial_black"})
        done.append("hook başlığı")
    return editor.normalize(s), done, kapak

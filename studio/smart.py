"""Akıllı kurgu: sessiz yerleri silme, en iyi anlardan kısa video çıkarma, müziğin ritmine göre kesme.

Hepsi düzenleme durumunu (klipler) değiştirir; sonuç her zaman elle düzenlenebilir ve geri alınabilir.
"""
import copy

import numpy as np

from . import editor, media
from .config import CACHE

SR = 8000
HOP = 0.03                                  # 30 ms pencereler


def _loudness(path):
    """30 ms pencerelerde ses seviyesi (dB). Önbelleğe alınır."""
    ck = CACHE / f"loud_{media._cache_key(path, HOP)}.npy"
    if ck.exists():
        return np.load(ck)
    a = media.read_audio(path, sr=SR)
    if a is None:
        db = np.zeros(0, np.float32)
    else:
        h = int(SR * HOP)
        n = len(a) // h
        fr = a[: n * h].reshape(n, h)
        db = (20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-6)).astype(np.float32)
    ck.parent.mkdir(parents=True, exist_ok=True)
    np.save(ck, db)
    return db


def silences(path, min_len=0.45, pad=0.12, strength=1.0):
    """Kaynak videodaki sessiz aralıklar [[bas, son], ...] (kenarlarda `pad` sn nefes payı bırakılır).

    Eşik videonun kendi ses düzeyine göre belirlenir: arka plan gürültüsü ile konuşma arasında bir yer.
    strength > 1 daha agresif (daha kısa boşlukları da siler).
    """
    db = _loudness(path)
    if len(db) < 10:
        return []
    floor, speech = np.percentile(db, 10), np.percentile(db, 90)
    if speech - floor < 8:                     # neredeyse hiç dinamik yok (müzik / sürekli gürültü)
        return []
    thr = floor + (speech - floor) * (0.28 if strength <= 1 else 0.36)
    quiet = db < thr
    # tek tük pencere sıçramalarını yumuşat
    k = 5
    sm = np.convolve(quiet.astype(float), np.ones(k) / k, mode="same") > 0.6
    out, i, n = [], 0, len(sm)
    min_len = min_len / max(0.5, strength)
    while i < n:
        if sm[i]:
            j = i
            while j < n and sm[j]:
                j += 1
            a, b = i * HOP, j * HOP
            if b - a >= min_len:
                a2 = a + (pad if i > 0 else 0)
                b2 = b - (pad if j < n else 0)
                if b2 - a2 > 0.1:
                    out.append([round(a2, 3), round(b2, 3)])
            i = j
        else:
            i += 1
    return out


def remove_silences(st, idxs, dur_of, strength=1.0):
    """Seçili kliplerde sessiz yerleri `silinenler`e ekler. Dönüş: (yeni durum, kazanılan sn, bulunan aralık sayısı)."""
    s = copy.deepcopy(st)
    before = editor.output_duration(s, [dur_of(c["yol"]) for c in s["klipler"]])
    count = 0
    for i in idxs:
        c = s["klipler"][i]
        p = editor.clip_path(c)
        if not p.is_file():
            continue
        info = media.probe(p)
        if not info.get("has_audio"):
            continue
        keep = editor.keep_segments(c, info["duration"])
        for a, b in silences(p, strength=strength):
            # yalnızca klibin tutulan kısmına denk gelenler
            if any(a < e and b > s0 for s0, e in keep):
                c["silinenler"].append([a, b])
                count += 1
        s["klipler"][i] = editor.normalize_clip(c)
    after = editor.output_duration(s, [dur_of(c["yol"]) for c in s["klipler"]])
    return s, round(before - after, 1), count


def _scores(path, step=0.5):
    """Her `step` saniye için ilgi puanı: hareket + ses enerjisi + konuşma."""
    info = media.probe(path)
    dur = info["duration"]
    n = max(1, int(dur / step))
    mot = np.zeros(n)
    try:
        mc = media.motion_curve(path, fps=4.0)
        for i in range(n):
            seg = mc[int(i * step * 4): int((i + 1) * step * 4)]
            mot[i] = seg.mean() if len(seg) else 0
    except Exception:
        pass
    aud = np.zeros(n)
    if info.get("has_audio"):
        db = _loudness(path)
        per = max(1, int(step / HOP))
        for i in range(n):
            seg = db[i * per:(i + 1) * per]
            aud[i] = seg.mean() if len(seg) else -90
        aud = np.clip((aud - np.percentile(aud, 15)) / 30.0, 0, 1.5)

    def nz(x):
        r = x.max() - x.min()
        return (x - x.min()) / r if r > 1e-9 else np.zeros_like(x)
    score = 0.55 * nz(mot) + 0.45 * nz(aud) if info.get("has_audio") else nz(mot)
    return score, step


def highlights(st, target, dur_of, seg=None, keep_order=True):
    """Projedeki kliplerden en ilgi çekici anları seçip yaklaşık `target` saniyelik yeni bir klip listesi kurar."""
    clips = st["klipler"]
    if not clips:
        return st, 0
    seg = seg or float(np.clip(target / 7, 1.5, 4.0))
    cands = []
    for ci, c in enumerate(clips):
        p = editor.clip_path(c)
        if not p.is_file():
            continue
        d = dur_of(c["yol"])
        sc, step = _scores(p)
        win = max(1, int(round(seg / step)))
        for s0, e0 in editor.keep_segments(c, d):
            a = s0
            while a + seg * 0.6 <= e0:
                b = min(e0, a + seg)
                i0, i1 = int(a / step), max(int(a / step) + 1, int(b / step))
                val = float(sc[i0:i1].mean()) if i1 <= len(sc) else float(sc[i0:].mean() if i0 < len(sc) else 0)
                cands.append({"ci": ci, "a": round(a, 2), "b": round(b, 2), "v": val})
                a += seg / 2
    if not cands:
        return st, 0
    cands.sort(key=lambda x: -x["v"])
    pick, total = [], 0.0
    for c in cands:
        if total >= target:
            break
        hz = clips[c["ci"]]["hiz"]
        if any(p["ci"] == c["ci"] and c["a"] < p["b"] and c["b"] > p["a"] for p in pick):
            continue
        pick.append(c)
        total += (c["b"] - c["a"]) / hz
    if keep_order:
        pick.sort(key=lambda x: (x["ci"], x["a"]))
    g0 = clips[1]["gecis"] if len(clips) > 1 else "kesme"
    new = []
    for k, p in enumerate(pick):
        src = clips[p["ci"]]
        c = editor.normalize_clip({**copy.deepcopy(src), "kes": {"bas": p["a"], "son": p["b"]}, "silinenler": []})
        c["gecis"] = g0 if k else "kesme"
        new.append(c)
    s = copy.deepcopy(st)
    s["klipler"] = new
    return s, round(total, 1)


def beat_cut(st, music_path, dur_of, target=None, every=2):
    """Müziğin vuruşlarına denk gelen kesimlerle hızlı bir montaj kurar."""
    bpm, beats = media.detect_beats(music_path)
    if len(beats) < 4:
        return None, 0, 0
    cur = editor.output_duration(st, [dur_of(c["yol"]) for c in st["klipler"]])
    mdur = media.probe(music_path)["duration"]
    target = min(target or min(cur, 45.0), mdur)
    cuts = [0.0] + [b for b in beats[every::every] if b <= target + 0.01]
    if cuts[-1] < target - 0.3 and len(cuts) > 1:
        cuts.append(target)
    lens = [round(b - a, 3) for a, b in zip(cuts, cuts[1:]) if b - a > 0.2]
    if not lens:
        return None, 0, 0
    # en iyi anlardan sırayla doldur
    base, _ = highlights(st, sum(lens) * 1.6, dur_of, seg=float(np.median(lens)), keep_order=False)
    pool = base["klipler"] or st["klipler"]
    new = []
    for k, L in enumerate(lens):
        src = copy.deepcopy(pool[k % len(pool)])
        a = src["kes"]["bas"] + (k // len(pool)) * L * src["hiz"]       # tekrar kullanılırsa ileri kaydır
        d = dur_of(src["yol"])
        if a + L * src["hiz"] > d:
            a = max(0.0, d - L * src["hiz"])
        src["kes"] = {"bas": round(a, 3), "son": round(a + L * src["hiz"], 3)}
        src["silinenler"], src["gecis"] = [], "kesme"
        new.append(editor.normalize_clip(src))
    s = copy.deepcopy(st)
    s["klipler"] = new
    return s, round(bpm), len(new)


def hook(st, dur_of, sure=2.5):
    """Videonun en çarpıcı `sure` saniyesini bulup başa ekler (izleyiciyi ilk saniyede yakalamak için).

    Dönüş: (yeni durum, {"ci", "a", "b"}) ya da (durum, None).
    """
    best = find_hook(st, dur_of, sure)
    if not best:
        return st, None
    return insert_hook(st, best), best


def insert_hook(st, best, gecis="flash", gecis_suresi=0.3):
    """Seçilen anı (klip `ci`, kaynakta a–b) videonun başına kopyalar; orijinal video olduğu gibi kalır."""
    s = copy.deepcopy(st)
    src = s["klipler"][best["ci"]]
    h = editor.normalize_clip({**copy.deepcopy(src), "kes": {"bas": best["a"], "son": best["b"]}, "silinenler": [],
                               "rampa": "yok", "hareket": "yok", "gecis": "kesme", "id": editor.new_id(), "hook": True})
    s["klipler"].insert(0, h)
    s["klipler"][1]["gecis"] = gecis
    s["klipler"][1]["gecis_suresi"] = gecis_suresi
    return s


def find_hook(st, dur_of, sure=2.5, top=1):
    """En çarpıcı `sure` saniyelik an: {"ci", "a", "b", "v"} (top > 1 ise birbiriyle çakışmayan adaylar listesi)."""
    clips = st["klipler"]
    cands = []
    best = None
    for ci, c in enumerate(clips):
        if c.get("kare", -1) >= 0:
            continue
        p = editor.clip_path(c)
        if not p.is_file():
            continue
        d = dur_of(c["yol"])
        try:
            sc, step = _scores(p, step=0.25)
        except Exception:
            continue
        win = max(1, int(round(sure / step)))
        for s0, e0 in editor.keep_segments(c, d):
            if e0 - s0 < sure * 0.8:
                continue
            i0, i1 = int(s0 / step), max(int(s0 / step), int((e0 - sure) / step))
            for i in range(i0, i1 + 1):
                seg = sc[i:i + win]
                if not len(seg):
                    continue
                val = float(seg.mean()) + 0.35 * float(seg.max())
                # ilk saniyeler zaten başta: oradan seçmenin anlamı yok
                if ci == 0 and i * step < 1.0:
                    val *= 0.6
                a = round(i * step, 2)
                cands.append({"ci": ci, "a": a, "b": round(min(e0, a + sure), 2), "v": round(val, 4)})
                if best is None or val > best["v"]:
                    best = cands[-1]
    if top <= 1:
        return best
    out = []
    for c in sorted(cands, key=lambda c: -c["v"]):
        if all(c["ci"] != o["ci"] or c["b"] <= o["a"] or c["a"] >= o["b"] for o in out):
            out.append(c)
        if len(out) >= top:
            break
    return out

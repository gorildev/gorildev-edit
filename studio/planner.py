"""Stil + ham videolar -> kurgu planı (timeline). Plan sonradan elle düzenlenebilir."""
import random
from pathlib import Path

import numpy as np

from . import media

VARIABLE_TRANSITIONS = ["fade", "flash", "zoom", "kaydirma", "glitch", "karartma", "kesme"]
MOTION_FPS = 4.0


# ------------------------------------------------------------------ kaynaklar
def load_sources(files):
    out = {}
    for f in files:
        f = Path(f)
        info = media.probe(f)
        if not info["has_video"] or info["duration"] < 0.3:
            continue
        out[f.name] = {"path": f, "info": info, "curve": media.motion_curve(f, MOTION_FPS), "pointer": 0.0}
    if not out:
        raise RuntimeError("Ham videolar klasöründe kullanılabilir video yok.")
    return out


def _cut_lengths(style, total, beats, rng, variable):
    lo, hi = style["klip_min"], style["klip_max"]
    lens = []
    if style["ritme_kes"] and len(beats) > 4:
        step = style["vurus_basina_kesim"]
        pts, i = [0.0], 0
        b = [x for x in beats if x > 0.05]
        while i < len(b) and pts[-1] < total:
            k = step
            if variable and rng.random() < 0.3:
                k = max(1, step + rng.choice([-1, 1]) * max(1, step // 2))
            i += k
            if i - 1 >= len(b):
                break
            t = b[i - 1]
            if t - pts[-1] < lo * 0.6:
                continue
            pts.append(min(t, total))
        if pts[-1] < total - 0.3:
            pts.append(total)
        lens = list(np.diff(pts))
    if not lens:
        t = 0.0
        while t < total - 0.05:
            d = rng.uniform(lo, hi)
            if total - (t + d) < lo * 0.5:
                d = total - t
            lens.append(min(d, total - t))
            t += d
    return [float(x) for x in lens if x > 0.08]


def _used_windows(plan, name, skip=None):
    return [(c["baslangic"], c["baslangic"] + c["sure"] * c["hiz"])
            for j, c in enumerate(plan["klipler"]) if c.get("kaynak") == name and j != skip]


def _pick_window(src, need, used, rng, mode):
    """Kaynak içinde `need` saniyelik pencere seç; `used` aralıklarından kaçın."""
    curve, dur = src["curve"], src["info"]["duration"]
    if need >= dur - 0.05:
        return 0.0
    if mode == "sirali":
        start = src["pointer"]
        if start + need > dur:
            start = 0.0
        return start
    n = max(1, int(need * MOTION_FPS))
    cands = np.arange(0, max(1, len(curve) - n + 1))
    if mode == "hareket":
        csum = np.concatenate([[0], np.cumsum(curve)])
        scores = (csum[np.minimum(cands + n, len(curve))] - csum[cands]) / n + 1e-4
    else:
        scores = np.ones(len(cands))
    for a, b in used:
        overlap = np.maximum(0, np.minimum(cands / MOTION_FPS + need, b) - np.maximum(cands / MOTION_FPS, a))
        scores = scores * np.where(overlap > 0, 0.05, 1.0)
    scores = scores * (1 + 0.35 * np.array([rng.random() for _ in cands]))
    return min(float(cands[int(np.argmax(scores))]) / MOTION_FPS, max(0.0, dur - need - 0.02))


def _fill(clip, src, plan, rng, mode, skip=None):
    """Bir slotun içeriğini (kaynak, başlangıç, hız) seçer; slot süresi sabit kalır."""
    dur = src["info"]["duration"]
    speed = clip.get("hiz_hedef", clip["hiz"])
    need = clip["sure"] * speed
    if need > dur:
        speed = max(0.25, dur / clip["sure"])
        need = clip["sure"] * speed
    start = _pick_window(src, need, _used_windows(plan, src["path"].name, skip), rng, mode)
    start = max(0.0, min(start, dur - need - 0.02))
    src["pointer"] = start + need
    clip.update({"kaynak": src["path"].name, "yol": str(src["path"]), "baslangic": round(start, 3),
                 "hiz": round(speed, 3)})


def recompute(plan):
    t = 0.0
    for i, c in enumerate(plan["klipler"]):
        if i == 0:
            c["gecis"], c["gecis_suresi"] = "kesme", 0.0
        c["cikis_bas"] = round(max(0.0, t - c["gecis_suresi"]), 3)
        t = c["cikis_bas"] + c["sure"]
    plan["toplam"] = round(t, 3)
    return plan


# ------------------------------------------------------------------ plan oluşturma
def build_plan(style, raw_files, music_file=None, mode="sabit", seed=None, log=print):
    variable = mode == "degisken"
    if seed is None:
        seed = 12345 if not variable else random.randrange(1 << 30)
    rng = random.Random(seed)
    sources = load_sources(raw_files)

    beats, bpm, music_dur = [], 0.0, 0.0
    if music_file:
        music_dur = media.probe(music_file)["duration"]
        bpm, beats = media.detect_beats(music_file)
        log(f"Müzik: {Path(music_file).name} · {bpm:.0f} BPM · {len(beats)} vuruş")

    total_src = sum(s["info"]["duration"] for s in sources.values()) / style["hiz"]
    total = style["hedef_sure"] or (min(music_dur, 60) if music_dur else min(total_src, 60))
    if music_dur:
        total = min(total, music_dur)
    total = max(1.0, min(total, total_src * 1.5))

    lens = _cut_lengths(style, total, beats, rng, variable)
    names = list(sources)
    if variable or style["klip_secimi"] == "rastgele":
        rng.shuffle(names)

    plan = {"mod": mode, "tohum": seed, "bpm": round(bpm, 1), "vuruslar": beats[:400],
            "muzik": str(music_file) if music_file else None,
            "muzik_adi": Path(music_file).name if music_file else None, "klipler": [], "altyazi": None}
    for i, L in enumerate(lens):
        src = sources[names[i % len(names)]]
        speed = style["hiz"]
        if style["agir_cekim"] and (rng.random() < (0.35 if variable else 0.0) or (not variable and i % 4 == 3)):
            speed *= 0.5
        trans = style["gecis"]
        if trans == "karisik":
            trans = rng.choice(VARIABLE_TRANSITIONS)
        elif variable and rng.random() < 0.25:
            trans = rng.choice(VARIABLE_TRANSITIONS)
        if i == 0:
            trans = "kesme"
        tdur = 0.0 if trans == "kesme" else min(style["gecis_suresi"], L * 0.45)
        fx = {"zoom_vurus": style["efektler"]["zoom_vurus"], "titreme": style["efektler"]["titreme"]}
        if variable:
            fx["zoom_vurus"] = fx["zoom_vurus"] and rng.random() < 0.7
            fx["titreme"] = fx["titreme"] and rng.random() < 0.6
        clip = {"sure": round(L + tdur, 3), "hiz": speed, "hiz_hedef": speed, "gecis": trans,
                "gecis_suresi": round(tdur, 3), "efekt": fx, "kilit": False}
        plan["klipler"].append(clip)
        _fill(clip, src, plan, rng, style["klip_secimi"], skip=i)
    return recompute(plan)


# ------------------------------------------------------------------ düzenleme
def reroll(plan, idx_list, raw_files, style, prefer_other_source=True, seed=None):
    """Verilen slotlara yeni içerik seç (süre/geçiş aynı kalır)."""
    rng = random.Random(seed)
    sources = load_sources(raw_files)
    names = list(sources)
    for i in idx_list:
        c = plan["klipler"][i]
        choices = [n for n in names if n != c.get("kaynak")] if prefer_other_source and len(names) > 1 else names
        src = sources[rng.choice(choices)]
        mode = "rastgele" if style["klip_secimi"] == "sirali" else style["klip_secimi"]
        _fill(c, src, plan, rng, mode, skip=i)
    return recompute(plan)


def reroll_unlocked(plan, raw_files, style, seed=None):
    idx = [i for i, c in enumerate(plan["klipler"]) if not c.get("kilit")]
    return reroll(plan, idx, raw_files, style, prefer_other_source=False, seed=seed)


CONTENT_KEYS = ("kaynak", "yol", "baslangic", "hiz", "hiz_hedef", "efekt", "kilit")


def swap(plan, a, b):
    """İki slotun içeriğini değiştir (zamanlama/geçiş yerinde kalır, ritim bozulmaz)."""
    ca, cb = plan["klipler"][a], plan["klipler"][b]
    for k in CONTENT_KEYS:
        ca[k], cb[k] = cb.get(k), ca.get(k)
    for c in (ca, cb):
        _fit(c)
    return recompute(plan)


def _fit(c):
    """Klip kaynağın sonunu aşıyorsa başlangıç/hızı düzelt."""
    dur = media.probe(Path(c["yol"]))["duration"]
    need = c["sure"] * c["hiz"]
    if need > dur:
        c["hiz"] = round(max(0.25, dur / c["sure"]), 3)
        need = c["sure"] * c["hiz"]
    c["baslangic"] = round(max(0.0, min(c["baslangic"], dur - need - 0.02)), 3)


def update_clip(plan, i, changes, raw_files, style):
    c = plan["klipler"][i]
    if "kaynak" in changes and changes["kaynak"] != c["kaynak"]:
        f = next((f for f in raw_files if Path(f).name == changes["kaynak"]), None)
        if not f:
            raise RuntimeError("Kaynak video bulunamadı.")
        c["kaynak"], c["yol"] = Path(f).name, str(f)
    for k, typ in (("baslangic", float), ("hiz", float), ("sure", float), ("kilit", bool)):
        if k in changes:
            c[k] = typ(changes[k])
    if "hiz" in changes:
        c["hiz"] = max(0.25, min(4.0, c["hiz"]))
        c["hiz_hedef"] = c["hiz"]
    if "sure" in changes:
        c["sure"] = max(0.2, min(30.0, c["sure"]))
    if "gecis" in changes and i > 0:
        c["gecis"] = changes["gecis"]
        if c["gecis"] == "kesme":
            c["gecis_suresi"] = 0.0
        elif c["gecis_suresi"] <= 0:
            c["gecis_suresi"] = min(style["gecis_suresi"], c["sure"] * 0.45)
    if "efekt" in changes:
        c["efekt"].update({k: bool(v) for k, v in changes["efekt"].items()})
    _fit(c)
    return recompute(plan)


def move(plan, a, b):
    """Klibi a konumundan b konumuna taşı (slot süreleri de birlikte taşınır)."""
    k = plan["klipler"]
    c = k.pop(a)
    k.insert(b, c)
    return recompute(plan)


def delete_clip(plan, i):
    if len(plan["klipler"]) > 1:
        plan["klipler"].pop(i)
    return recompute(plan)


def duplicate_clip(plan, i):
    import copy
    plan["klipler"].insert(i + 1, copy.deepcopy(plan["klipler"][i]))
    plan["klipler"][i + 1]["kilit"] = False
    return recompute(plan)

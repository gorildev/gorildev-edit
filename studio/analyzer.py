"""Referans editleri inceleyip bir stil (şablon) çıkarır."""
import numpy as np

from . import media
from .style import normalize, DEFAULT_STYLE
import copy

FPS = 10.0


def analyze_video(path, log=print):
    info = media.probe(path)
    fr = media.read_frames(path, fps=FPS, w=64, h=64, max_seconds=120).astype(np.float32) / 255.0
    res = {"dosya": path.name, "sure": round(info["duration"], 2),
           "boyut": f'{info["width"]}x{info["height"]}'}
    if len(fr) < 3:
        return res
    luma = (0.299 * fr[..., 0] + 0.587 * fr[..., 1] + 0.114 * fr[..., 2]).mean(axis=(1, 2))
    mx, mn = fr.max(axis=3), fr.min(axis=3)
    sat = ((mx - mn) / np.maximum(mx, 1e-3)).mean(axis=(1, 2))
    warmth = (fr[..., 0] - fr[..., 2]).mean(axis=(1, 2))

    # Kesim tespiti: renk histogramı farkı + piksel farkı
    hists = []
    for f in fr:
        q = (f * 7.99).astype(np.int32)
        idx = q[..., 0] * 64 + q[..., 1] * 8 + q[..., 2]
        hists.append(np.bincount(idx.ravel(), minlength=512) / idx.size)
    hists = np.array(hists)
    hdiff = 0.5 * np.abs(np.diff(hists, axis=0)).sum(axis=1)
    pdiff = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2, 3))
    score = hdiff + pdiff
    thr = max(0.35, float(np.median(score) * 4))
    cut_idx = [i + 1 for i, v in enumerate(score) if v > thr]
    # birbirine çok yakın kesimleri birleştir
    cuts = []
    for c in cut_idx:
        if not cuts or c - cuts[-1] > 1:
            cuts.append(c)
    cut_times = [c / FPS for c in cuts]
    bounds = [0.0] + cut_times + [len(fr) / FPS]
    shots = np.diff(bounds)
    shots = shots[shots > 0.05]

    flashes = int(sum(1 for i in range(1, len(luma)) if luma[i] > 0.8 and luma[i] - luma[i - 1] > 0.25))
    darks = int(sum(1 for i in range(1, len(luma)) if luma[i] < 0.06 and luma[i - 1] >= 0.06))
    # yumuşak geçiş: art arda 3+ karede orta düzey fark (çapraz geçiş)
    soft = int(np.sum((score[1:-1] > thr * 0.35) & (score[:-2] > thr * 0.35) & (score[2:] > thr * 0.35)
                      & (score[1:-1] < thr)) // 3)
    calm = pdiff[score < thr * 0.5]
    motion = float(np.median(calm)) if len(calm) else float(np.median(pdiff))
    shake = float(np.std(calm)) if len(calm) > 3 else 0.0

    bpm, beats, align = 0.0, [], 0.0
    if info["has_audio"]:
        bpm, beats = media.detect_beats(path, max_seconds=120)
        if beats and cut_times:
            b = np.array(beats)
            align = float(np.mean([np.min(np.abs(b - t)) < 0.09 for t in cut_times]))

    res.update({
        "kesim_sayisi": len(cut_times),
        "ort_plan_suresi": round(float(np.mean(shots)) if len(shots) else res["sure"], 2),
        "plan_p20": round(float(np.percentile(shots, 20)) if len(shots) else 1.0, 2),
        "plan_p80": round(float(np.percentile(shots, 80)) if len(shots) else 2.0, 2),
        "parlaklik": round(float(luma.mean()), 3),
        "kontrast": round(float(luma.std() + fr.std(axis=(1, 2, 3)).mean()), 3),
        "doygunluk": round(float(sat.mean()), 3),
        "sicaklik_farki": round(float(warmth.mean()), 3),
        "flas": flashes, "karartma": darks, "yumusak_gecis": soft,
        "hareket": round(motion, 4), "sarsinti": round(shake, 4),
        "bpm": round(bpm, 1), "ritim_uyumu": round(align, 2),
        "en_boy": round(info["width"] / max(1, info["height"]), 3),
    })
    log(f"  {path.name}: {len(cut_times)} kesim, ort. plan {res['ort_plan_suresi']} sn, bpm {res['bpm']}")
    return res


def _aspect_name(r):
    options = {"9:16": 9 / 16, "16:9": 16 / 9, "1:1": 1.0, "4:5": 0.8}
    return min(options, key=lambda k: abs(options[k] - r))


def metrics_to_style(metrics, base=None):
    """Ölçümlerden kural tabanlı stil tahmini (AI olmadan da çalışır)."""
    s = copy.deepcopy(base or DEFAULT_STYLE)
    m = [x for x in metrics if "ort_plan_suresi" in x]
    if not m:
        return normalize(s)
    avg = lambda k: float(np.mean([x[k] for x in m]))
    s["en_boy"] = _aspect_name(avg("en_boy"))
    s["hedef_sure"] = round(float(np.median([x["sure"] for x in m])), 1)
    s["klip_min"] = round(max(0.2, avg("plan_p20")), 2)
    s["klip_max"] = round(max(s["klip_min"] + 0.2, avg("plan_p80")), 2)
    s["ritme_kes"] = avg("ritim_uyumu") >= 0.35
    if avg("bpm") > 0:
        beat = 60.0 / avg("bpm")
        s["vurus_basina_kesim"] = int(max(1, min(8, round(avg("ort_plan_suresi") / beat))))
    total_cuts = sum(x["kesim_sayisi"] for x in m) or 1
    fl, dk, sf = sum(x["flas"] for x in m), sum(x["karartma"] for x in m), sum(x["yumusak_gecis"] for x in m)
    if fl / total_cuts > 0.15:
        s["gecis"] = "flash"
    elif dk / total_cuts > 0.15:
        s["gecis"] = "karartma"
    elif sf / total_cuts > 0.25:
        s["gecis"] = "fade"
    else:
        s["gecis"] = "kesme"
    r = s["renk"]
    r["parlaklik"] = round(float(np.clip((avg("parlaklik") - 0.45) * 0.4, -0.15, 0.15)), 3)
    r["doygunluk"] = round(float(np.clip(avg("doygunluk") / 0.35, 0.2, 1.8)), 2)
    if avg("doygunluk") < 0.05:
        r["hazir"] = "siyah_beyaz"
    w = avg("sicaklik_farki")
    r["sicaklik"] = int(np.clip(6500 - w * 15000, 3500, 10000))
    r["kontrast"] = round(float(np.clip(avg("kontrast") / 0.45, 0.8, 1.5)), 2)
    fast = avg("ort_plan_suresi") < 1.0
    s["efektler"]["zoom_vurus"] = fast
    s["efektler"]["titreme"] = avg("sarsinti") > 0.05
    s["klip_secimi"] = "hareket" if avg("hareket") > 0.03 else "sirali"
    return normalize(s)


def analyze_folder(files, log=print):
    metrics = []
    for f in files:
        try:
            metrics.append(analyze_video(f, log))
        except Exception as e:
            log(f"  {f.name} okunamadı: {e}")
    return metrics

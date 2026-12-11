"""Kurgu planını FFmpeg ile videoya çevirir."""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from . import media
from .config import FOLDERS, CACHE

XFADE = {"fade": "fade", "flash": "fadewhite", "zoom": "zoomin", "kaydirma": "smoothleft",
         "glitch": "pixelize", "karartma": "fadeblack"}

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}

FONT_CANDIDATES = [
    "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
]


def _esc(path):
    """FFmpeg filtre seçeneği içinde dosya yolu."""
    p = str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    return f"'{p}'"


def _even(x):
    return int(x) // 2 * 2


def output_size(style, plan, preview):
    if style["en_boy"] in SIZES:
        w, h = SIZES[style["en_boy"]]
    else:
        info = media.probe(Path(plan["klipler"][0]["yol"]))
        w, h = info["width"] or 1080, info["height"] or 1920
        scale = min(1.0, 1920 / max(w, h))
        w, h = w * scale, h * scale
    f = 0.5 if preview else 1.0
    return _even(w * f), _even(h * f)


def _atempo(speed):
    parts = []
    s = speed
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


def render_segment(clip, out, W, H, fps, preview):
    src = Path(clip["yol"])
    info = media.probe(src)
    speed, L = clip["hiz"], clip["sure"]
    need = L * speed
    vf = [f"setpts=(PTS-STARTPTS)/{speed:.4f}",
          f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=bicubic", f"crop={W}:{H}", "setsar=1"]
    if clip["efekt"].get("zoom_vurus"):
        z = "(1+0.22*pow(max(0,1-t/0.4),2))"
        vf += [f"scale=w='trunc({W}*{z}/2)*2':h='trunc({H}*{z}/2)*2':eval=frame", f"crop={W}:{H}"]
    if clip["efekt"].get("titreme"):
        m = 0.06
        vf += [f"crop=w={_even(W * (1 - m))}:h={_even(H * (1 - m))}"
               f":x='(iw-ow)/2*(1+0.9*sin(t*31))':y='(ih-oh)/2*(1+0.9*cos(t*23+1))'",
               f"scale={W}:{H}"]
    vf += [f"fps={fps}", "setsar=1", "format=yuv420p"]
    args = ["-ss", f"{clip['baslangic']:.3f}", "-t", f"{need + 0.1:.3f}", "-i", src]
    if info["has_audio"]:
        af = f"asetpts=PTS-STARTPTS,{_atempo(speed)},aresample=44100,apad"
        amap = "0:a:0"
        afilter = ["-af", af]
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        amap, afilter = "1:a", []
    args += ["-vf", ",".join(vf), *afilter, "-map", "0:v:0", "-map", amap, "-t", f"{L:.3f}",
             "-c:v", "libx264", "-preset", "ultrafast" if preview else "veryfast", "-crf", "18",
             "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", out]
    media.run(args)


def _color_filters(style, W):
    r = style["renk"]
    f = []
    p = r["hazir"]
    if p == "sinematik":
        f += ["eq=contrast=1.08:saturation=0.9", "colorbalance=rs=-0.06:bs=0.08:rh=0.07:bh=-0.05"]
    elif p == "sicak":
        f += ["colortemperature=temperature=4600", "eq=saturation=1.1"]
    elif p == "soguk":
        f += ["colortemperature=temperature=9500", "eq=saturation=0.95"]
    elif p == "siyah_beyaz":
        f += ["hue=s=0", "eq=contrast=1.15"]
    elif p == "vintage":
        f += ["curves=preset=vintage", "eq=saturation=0.85"]
    elif p == "canli":
        f += ["eq=saturation=1.45:contrast=1.08"]
    elif p == "soluk":
        f += ["curves=all='0/0.08 1/0.94'", "eq=saturation=0.7"]
    if r["parlaklik"] or r["kontrast"] != 1 or r["doygunluk"] != 1:
        f.append(f"eq=brightness={r['parlaklik']:.3f}:contrast={r['kontrast']:.3f}:saturation={r['doygunluk']:.3f}")
    if r["sicaklik"] != 6500:
        f.append(f"colortemperature=temperature={r['sicaklik']}")
    if r["vinyet"]:
        f.append("vignette=angle=PI/4.5")
    return f


def _find_font():
    for c in FONT_CANDIDATES:
        if Path(c).exists():
            return c
    return None


def build_final_graph(style, plan, n, W, H, has_music, tmp, cap=None):
    clips = plan["klipler"]
    g = []
    # 1) birleştirme + geçişler
    for i in range(n):
        g.append(f"[{i}:v]settb=AVTB,setpts=PTS-STARTPTS,setsar=1[sv{i}]")
    v, a, cur = "[sv0]", "[0:a]", clips[0]["sure"]
    for i in range(1, n):
        c = clips[i]
        td = c["gecis_suresi"]
        if c["gecis"] == "kesme" or td <= 0.01:
            g.append(f"{v}[sv{i}]concat=n=2:v=1:a=0,settb=AVTB[v{i}]")
            g.append(f"{a}[{i}:a]concat=n=2:v=0:a=1[a{i}]")
            cur += c["sure"]
        else:
            off = max(0.0, cur - td)
            g.append(f"{v}[sv{i}]xfade=transition={XFADE[c['gecis']]}:duration={td:.3f}:offset={off:.3f}[v{i}]")
            g.append(f"{a}[{i}:a]acrossfade=d={td:.3f}[a{i}]")
            cur += c["sure"] - td
        v, a = f"[v{i}]", f"[a{i}]"
    total = cur

    # 2) global görünüm (renk, efekt, yazı)
    fx = style["efektler"]
    chain = _color_filters(style, W)
    if fx["rgb_kayma"]:
        s = max(2, W // 180)
        chain.append(f"rgbashift=rh=-{s}:bh={s}:rv={s // 2}")
    if fx["film_grenli"]:
        chain.append("noise=alls=9:allf=t+u")
    g.append(f"{v}{','.join(chain) if chain else 'null'}[vc]")
    v = "[vc]"
    if fx["parlama"]:
        g.append(f"{v}format=gbrp,split[gl1][gl2]")
        g.append(f"[gl2]gblur=sigma={max(4, W // 50)}[gl3]")
        g.append("[gl1][gl3]blend=all_mode=screen:all_opacity=0.35,format=yuv420p[vg]")
        v = "[vg]"
    if cap:  # altyazı katmanı (saydam PNG dizisi)
        idx, y0 = cap
        g.append(f"[{idx}:v]format=rgba,setpts=PTS-STARTPTS,settb=AVTB[capv]")
        g.append(f"{v}[capv]overlay=x=0:y={y0}:eof_action=pass:format=auto[vcap]")
        v = "[vcap]"
    post = []
    if fx["sinema_seridi"]:
        post += ["drawbox=x=0:y=0:w=iw:h=ih*0.11:color=black:t=fill",
                 "drawbox=x=0:y=ih*0.89:w=iw:h=ih*0.11:color=black:t=fill"]
    t = style["yazi"]
    font = _find_font()
    if t["aktif"] and t["metin"].strip() and font:
        tf = Path(tmp) / "yazi.txt"
        tf.write_text(t["metin"], encoding="utf-8")
        size = int(t["boyut"] * W / 1080)
        y = {"ust": "h*0.12", "orta": "(h-text_h)/2", "alt": "h*0.80-text_h"}[t["konum"]]
        post.append(f"drawtext=fontfile={_esc(font)}:textfile={_esc(tf)}:fontsize={size}:fontcolor={t['renk']}"
                    f":borderw={max(2, size // 14)}:bordercolor=black@0.85:x=(w-text_w)/2:y={y}"
                    f":alpha='min(1,t/0.5)'")
    if style["ses"]["sonda_kis"] and total > 2:
        post.append(f"fade=t=out:st={total - 0.6:.3f}:d=0.6")
    post.append("format=yuv420p")
    g.append(f"{v}{','.join(post)}[vout]")

    # 3) ses
    sa = style["ses"]
    orig_lv = sa["orijinal_seviye"] if sa["orijinal_ses"] else 0.0
    fade = f",afade=t=out:st={max(0, total - 1.2):.3f}:d=1.2" if sa["sonda_kis"] and total > 2 else ""
    if has_music:
        g.append(f"[{n}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,aresample=44100,"
                 f"aformat=channel_layouts=stereo,volume={sa['muzik_seviye']:.2f}[mus]")
        if orig_lv > 0:
            g.append(f"{a}volume={orig_lv:.2f}[org]")
            g.append(f"[org][mus]amix=inputs=2:duration=first:normalize=0{fade}[aout]")
        else:
            g.append(f"{a}volume=0[org]")
            g.append(f"[org][mus]amix=inputs=2:duration=first:normalize=0{fade}[aout]")
    else:
        g.append(f"{a}volume={orig_lv:.2f}{fade}[aout]")
    return ";\n".join(g), total


def _safe_name(t):
    t = t.lower().translate(str.maketrans("çğıöşüâîû ", "cgiosuaiu_"))
    return "".join(ch for ch in t if ch.isalnum() or ch in "_-")[:40] or "edit"


def render(style, plan, preview=False, progress=lambda p, m: None, out_name=None, log=print):
    from . import captions
    clips = plan["klipler"]
    W, H = output_size(style, plan, preview)
    fps = style["fps"]
    tmp = tempfile.mkdtemp(prefix="render_", dir=CACHE)
    try:
        segs = []
        for i, c in enumerate(clips):
            progress(5 + 70 * i / len(clips), f"Klip {i + 1}/{len(clips)} hazırlanıyor ({c['kaynak']})")
            out = Path(tmp) / f"seg_{i:03d}.mp4"
            render_segment(c, out, W, H, fps, preview)
            segs.append(out)
        has_music = bool(plan.get("muzik"))
        cap, cap_input = None, []
        if style["altyazi"]["aktif"]:
            if plan.get("altyazi") is None:
                progress(76, "Altyazı için konuşma yazıya dökülüyor...")
                plan["altyazi"] = captions.build(plan, style, log)
            if plan["altyazi"]:
                progress(77, f"Altyazı çiziliyor ({len(plan['altyazi'])} parça)")
                total_est = plan.get("toplam") or sum(c["sure"] for c in clips)
                lst, y0 = captions.render_overlay(plan["altyazi"], style, W, H, fps, total_est, tmp, _find_font())
                cap = (len(segs) + (1 if has_music else 0), y0)
                cap_input = ["-f", "concat", "-safe", "0", "-i", lst]
            else:
                log("Videolarda konuşma bulunamadı, altyazı eklenmedi.")
        progress(78, "Geçişler, renk ve efektler uygulanıyor")
        graph, total = build_final_graph(style, plan, len(segs), W, H, has_music, tmp, cap)
        gfile = Path(tmp) / "graph.txt"
        gfile.write_text(graph, encoding="utf-8")
        args = []
        for s in segs:
            args += ["-i", s]
        if has_music:
            args += ["-i", plan["muzik"]]
        args += cap_input
        stamp = time.strftime("%Y%m%d_%H%M%S")
        name = out_name or f"edit_{_safe_name(style['ad'])}_{stamp}{'_onizleme' if preview else ''}.mp4"
        out = FOLDERS["cikti"] / name
        args += [media.filter_script_option(), gfile, "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
                 "-c:v", "libx264", "-preset", "ultrafast" if preview else "medium",
                 "-crf", "26" if preview else "18", "-r", fps, "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
        try:
            media.run(args)
        except Exception:
            out.unlink(missing_ok=True)
            raise
        (out.with_suffix(".plan.json")).write_text(
            json.dumps({"stil": style, "plan": plan, "stil_id": plan.get("stil_id")}, indent=1, ensure_ascii=False), encoding="utf-8")
        progress(100, f"Bitti: {name}")
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

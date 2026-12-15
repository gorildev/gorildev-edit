"""Ekran kartıyla hızlı video kodlama (NVIDIA NVENC, Intel Quick Sync, AMD AMF, Apple VideoToolbox).

Kullanılabilir kodlayıcı bir kez küçük bir deneme kodlamasıyla bulunur ve önbelleğe yazılır. Ekran kartı
kodlayıcısı render sırasında hata verirse o oturumda kapatılır ve işlemciyle (libx264) devam edilir.
"""
import json
import subprocess
import threading

from . import config, media
from .config import CACHE

ADAY = [("h264_nvenc", "NVIDIA (NVENC)"), ("h264_qsv", "Intel Quick Sync"), ("h264_amf", "AMD (AMF)"),
        ("h264_videotoolbox", "Apple VideoToolbox")]
_lock = threading.Lock()
_found = {}            # ffmpeg yolu -> kodlayıcı adı ya da ""
_failed = set()        # bu oturumda render sırasında çöken kodlayıcılar


def _cache_file():
    return CACHE / "donanim.json"


def _key():
    try:
        p = media.ffmpeg_bin()
        import os
        st = os.stat(p)
        return f"{p}|{st.st_size}|{int(st.st_mtime)}"
    except Exception:
        return ""


def _try(enc):
    cmd = [media.ffmpeg_bin(), "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
           "testsrc2=s=640x360:r=30:d=0.4", "-pix_fmt", "yuv420p", "-c:v", enc, "-f", "null", "-"]
    try:
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25,
                           creationflags=media._NOWIN)
        return r.returncode == 0
    except Exception:
        return False


def detect(force=False):
    """Çalışan ilk donanım kodlayıcısının adı (yoksa "")."""
    key = _key()
    if not key:
        return ""
    with _lock:
        if not force and key in _found:
            return _found[key]
        if not force:
            try:
                d = json.loads(_cache_file().read_text())
                if d.get("anahtar") == key:
                    _found[key] = d.get("kodlayici", "")
                    return _found[key]
            except Exception:
                pass
        try:
            r = subprocess.run([media.ffmpeg_bin(), "-hide_banner", "-encoders"], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=20, creationflags=media._NOWIN)
            listed = r.stdout.decode("utf-8", "replace")
        except Exception:
            listed = ""
        enc = next((e for e, _ in ADAY if f" {e} " in listed and _try(e)), "")
        _found[key] = enc
        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            _cache_file().write_text(json.dumps({"anahtar": key, "kodlayici": enc}))
        except Exception:
            pass
        return enc


_enc_list = {}


def encoder_list():
    """FFmpeg'in derlendiği kodlayıcıların listesi (metin; okunamazsa "")."""
    key = _key()
    if key in _enc_list:
        return _enc_list[key]
    try:
        r = subprocess.run([media.ffmpeg_bin(), "-hide_banner", "-encoders"], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=20, creationflags=media._NOWIN)
        txt = r.stdout.decode("utf-8", "replace")
    except Exception:
        txt = ""
    _enc_list[key] = txt
    return txt


def cpu_args(preset, crf):
    """İşlemciyle kodlama. Bilgisayardaki FFmpeg'de libx264 yoksa (bazı hazır FFmpeg paketlerinde yoktur)
    sırayla libopenh264, Windows Media Foundation ve mpeg4 kullanılır; böylece ekran kartı kapalıyken de kaydedilir."""
    q = int(crf)
    L = encoder_list()
    if not L or " libx264 " in L:
        return ["-c:v", "libx264", "-preset", preset, "-crf", str(q), "-pix_fmt", "yuv420p"]
    rate = "12M" if q <= 18 else "8M" if q <= 21 else "5M" if q <= 24 else "3M"
    if " libopenh264 " in L:
        return ["-c:v", "libopenh264", "-b:v", rate, "-pix_fmt", "yuv420p"]
    if " h264_mf " in L:
        return ["-c:v", "h264_mf", "-b:v", rate, "-pix_fmt", "nv12"]
    return ["-c:v", "mpeg4", "-q:v", "2" if q <= 21 else "4", "-pix_fmt", "yuv420p"]


def mode():
    """Ekran kartıyla kaydetme yalnızca kullanıcı Ayarlar'dan açtıysa ("acik"). Eski "oto" ayarı da kapalı sayılır:
    bazı ekran kartı sürücülerinde kaydetme sonda takılıyordu."""
    return "acik" if config.load_settings().get("donanim") == "acik" else "kapali"


def encoder():
    """Render'da kullanılacak donanım kodlayıcısı ya da None (kapalı / yok / çökmüş)."""
    if mode() != "acik":
        return None
    enc = detect()
    return enc if enc and enc not in _failed else None


def mark_failed(enc):
    _failed.add(enc)


def label(enc):
    return dict(ADAY).get(enc, "")


def info():
    enc = _found.get(_key())
    return {"mod": mode(), "kodlayici": enc, "ad": label(enc) if enc else "",
            "denetlendi": enc is not None}


def video_args(enc, crf, fast):
    """crf: libx264 kalite sayısı (düşük = daha iyi)."""
    q = int(crf)
    if enc == "h264_nvenc":
        return ["-c:v", enc, "-preset", "p2" if fast else "p5", "-rc", "vbr", "-cq", str(q + 1), "-b:v", "0",
                "-pix_fmt", "yuv420p"]
    if enc == "h264_qsv":
        return ["-c:v", enc, "-preset", "veryfast" if fast else "medium", "-global_quality", str(q + 2), "-pix_fmt", "nv12"]
    if enc == "h264_amf":
        return ["-c:v", enc, "-quality", "speed" if fast else "balanced", "-rc", "cqp", "-qp_i", str(q + 1),
                "-qp_p", str(q + 3), "-pix_fmt", "yuv420p"]
    if enc == "h264_videotoolbox":
        return ["-c:v", enc, "-q:v", str(max(35, min(85, 110 - 2 * q))), "-pix_fmt", "yuv420p"]
    return []

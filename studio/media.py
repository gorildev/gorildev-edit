"""FFmpeg yardımcıları: bilgi okuma, kare/ses çekme, ritim bulma, küçük resimler."""
import hashlib
import json
import re
import shutil
import subprocess
import threading
import sys

import numpy as np

from .config import CACHE

_FFMPEG = None
_NOWIN = 0x08000000 if sys.platform == "win32" else 0  # Windows'ta konsol penceresi açma


def _find_ffmpeg():
    p = shutil.which("ffmpeg")
    if not p:
        from . import addons
        if addons.STATUS.get("ffmpeg", {}).get("durum") == "indiriliyor":
            return None   # yarım çıkarılmış dosyayı kullanma
        try:
            import imageio_ffmpeg
            p = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            p = None
    return p


def ffmpeg_ready():
    """FFmpeg beklemeden kullanılabilir mi (indirme sürerken False)."""
    global _FFMPEG
    if not _FFMPEG:
        _FFMPEG = _find_ffmpeg()
    return bool(_FFMPEG)


def ffmpeg_bin():
    global _FFMPEG
    if _FFMPEG:
        return _FFMPEG
    p = _find_ffmpeg()
    if not p:
        from . import addons
        if addons.available("ffmpeg"):
            addons.ensure("ffmpeg")          # ilk kullanımda indir (indirme sürüyorsa bitmesini bekler)
            p = _find_ffmpeg()
    if not p:
        raise RuntimeError("FFmpeg bulunamadı. Kurulum için README dosyasına bakın.")
    _FFMPEG = p
    return p


_SCRIPT_OPT = None


def filter_script_option():
    """FFmpeg 7+ '-/filter_complex dosya', eski sürümler '-filter_complex_script dosya' kullanır."""
    global _SCRIPT_OPT
    if _SCRIPT_OPT is None:
        r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-h", "full"], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, creationflags=_NOWIN)
        _SCRIPT_OPT = "-filter_complex_script" if b"filter_complex_script" in r.stdout else "-/filter_complex"
    return _SCRIPT_OPT


# ---- işlemleri durdurma: çalışan ffmpeg süreçleri ve o anki işin iptal bayrağı
_PROCS = set()
_PROCS_LOCK = threading.Lock()
current = threading.local()            # current.job: bu iş parçacığının işi (app.start_job doldurur)


class Iptal(RuntimeError):
    pass


def check_cancel():
    job = getattr(current, "job", None)
    if job is not None and job.get("iptal"):
        raise Iptal("İşlem durduruldu.")


def popen(cmd, **kw):
    """İzlenen Popen: kill_all() ile durdurulabilir."""
    check_cancel()
    p = subprocess.Popen(cmd, creationflags=_NOWIN, **kw)
    with _PROCS_LOCK:
        _PROCS.add(p)
    return p


def forget(p):
    with _PROCS_LOCK:
        _PROCS.discard(p)


def kill_all():
    with _PROCS_LOCK:
        procs = list(_PROCS)
    for p in procs:
        try:
            p.kill()
        except Exception:
            pass
    return len(procs)


def run(args, capture_stdout=False):
    cmd = [ffmpeg_bin(), "-hide_banner", "-nostdin", "-y", *[str(a) for a in args]]
    p = popen(cmd, stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        out, err_b = p.communicate()
    finally:
        forget(p)
    check_cancel()
    r = subprocess.CompletedProcess(cmd, p.returncode, out, err_b)
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace")[-2500:]
        raise RuntimeError(f"FFmpeg hatası:\n{err}")
    return r.stdout if capture_stdout else None


def _cache_key(path, extra=""):
    st = path.stat()
    return hashlib.md5(f"{path.resolve()}|{st.st_size}|{st.st_mtime}|{extra}".encode()).hexdigest()


def probe(path):
    """ffprobe gerektirmeden ffmpeg çıktısından süre, boyut, fps ve ses bilgisini okur."""
    ck = CACHE / f"probe_{_cache_key(path)}.json"
    if ck.exists():
        return json.loads(ck.read_text())
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-nostdin", "-i", str(path)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=_NOWIN)
    txt = r.stderr.decode("utf-8", "replace")
    info = {"duration": 0.0, "width": 0, "height": 0, "fps": 30.0, "has_audio": False, "has_video": False}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", txt)
    if m:
        info["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    vm = re.search(r"Stream #.*?Video:.*?(\d{2,5})x(\d{2,5})", txt)
    if vm:
        info["has_video"] = True
        info["width"], info["height"] = int(vm[1]), int(vm[2])
        fm = re.search(r"([\d.]+) fps", txt)
        if fm:
            info["fps"] = float(fm[1])
        rot = re.search(r"rotation of (-?[\d.]+)", txt) or re.search(r"rotate\s*:\s*(-?\d+)", txt)
        if rot and abs(float(rot[1])) % 180 == 90:
            info["width"], info["height"] = info["height"], info["width"]
    info["has_audio"] = bool(re.search(r"Stream #.*?Audio:", txt))
    ck.write_text(json.dumps(info))
    return info


def read_frames(path, fps=4.0, w=64, h=64, max_seconds=None):
    """Videodan küçük RGB kareler (n, h, w, 3) uint8."""
    args = []
    if max_seconds:
        args += ["-t", max_seconds]
    args += ["-i", path, "-an", "-vf", f"fps={fps},scale={w}:{h}:flags=area",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = run(args, capture_stdout=True)
    n = len(raw) // (w * h * 3)
    return np.frombuffer(raw[: n * w * h * 3], np.uint8).reshape(n, h, w, 3)


def motion_curve(path, fps=4.0):
    """Saniyede `fps` örnekle hareket yoğunluğu (0-1). Önbelleğe alınır."""
    ck = CACHE / f"motion_{_cache_key(path, fps)}.npy"
    if ck.exists():
        return np.load(ck)
    fr = read_frames(path, fps=fps, w=48, h=48).astype(np.float32)
    if len(fr) < 2:
        curve = np.zeros(max(1, len(fr)), np.float32)
    else:
        d = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2, 3)) / 255.0
        curve = np.concatenate([[d[0]], d]).astype(np.float32)
    np.save(ck, curve)
    return curve


def read_audio(path, sr=11025, max_seconds=None):
    args = []
    if max_seconds:
        args += ["-t", max_seconds]
    args += ["-i", path, "-vn", "-ac", "1", "-ar", sr, "-f", "f32le", "-"]
    try:
        raw = run(args, capture_stdout=True)
    except RuntimeError:
        return None
    a = np.frombuffer(raw, np.float32)
    return a if len(a) > sr // 2 else None


def detect_beats(path, max_seconds=180):
    """Basit ritim tespiti: (bpm, vuruş zamanları listesi). Önbelleğe alınır."""
    ck = CACHE / f"beats_{_cache_key(path)}.json"
    if ck.exists():
        d = json.loads(ck.read_text())
        return d["bpm"], d["beats"]
    sr, hop = 11025, 256
    a = read_audio(path, sr=sr, max_seconds=max_seconds)
    if a is None:
        return 0.0, []
    n = len(a) // hop
    frames = a[: n * hop].reshape(n, hop)
    energy = np.log1p(100 * (frames ** 2).mean(axis=1))
    onset = np.maximum(0, np.diff(energy, prepend=energy[0]))
    onset = onset - np.convolve(onset, np.ones(16) / 16, mode="same")
    onset = np.maximum(onset, 0)
    fps = sr / hop
    bpm, beats = 0.0, []
    if onset.sum() > 0 and n > fps * 3:
        ac = np.correlate(onset, onset, mode="full")[n - 1:]
        lo, hi = int(fps * 60 / 180), int(fps * 60 / 70)
        if hi < len(ac):
            k = lo + int(np.argmax(ac[lo:hi]))
            # parabolik iyileştirme ile kesirli periyot
            y0, y1, y2 = ac[k - 1], ac[k], ac[k + 1]
            den = y0 - 2 * y1 + y2
            lag = k + (0.5 * (y0 - y2) / den if den != 0 else 0.0)
            bpm = 60.0 * fps / lag
            # faz: hangi ofset en çok onset'e denk geliyor
            phase = max(range(k), key=lambda p: onset[np.round(np.arange(p, n, lag)).astype(int).clip(0, n - 1)].sum())
            idx = np.round(np.arange(phase, n, lag)).astype(int)
            # her vuruşu yakındaki en güçlü onset'e oturt
            snapped = []
            for i in idx:
                a0, a1 = max(0, i - 3), min(n, i + 4)
                snapped.append(a0 + int(np.argmax(onset[a0:a1])))
            beats = [round(i / fps, 3) for i in snapped]
    ck.write_text(json.dumps({"bpm": bpm, "beats": beats}))
    return bpm, beats


def thumbnail(path, t=None):
    ck = CACHE / f"thumb_{_cache_key(path)}.jpg"
    if ck.exists():
        return ck
    info = probe(path)
    if t is None:
        t = min(1.0, info["duration"] * 0.3)
    run(["-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=240:-2", "-q:v", "4", ck])
    return ck


def contact_sheet(path, cols=3, rows=3):
    """Videonun tamamından eşit aralıklı karelerden bir ızgara görsel (AI analizi için)."""
    ck = CACHE / f"sheet_{_cache_key(path)}.jpg"
    if ck.exists():
        return ck
    dur = max(0.5, probe(path)["duration"])
    n = cols * rows
    run(["-i", path, "-an", "-vf",
         f"fps={n / dur:.5f},scale=320:320:force_original_aspect_ratio=decrease,"
         f"pad=320:320:(ow-iw)/2:(oh-ih)/2,tile={cols}x{rows}",
         "-frames:v", "1", "-q:v", "5", ck])
    return ck

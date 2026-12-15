"""Büyük bileşenleri (FFmpeg, altyazı motoru) ilk ihtiyaçta PyPI'dan indirip kurar.

Kurulum dosyası küçük kalsın diye bu paketler kuruluma gömülmez. Derleme sırasında
`bilesenler.json` dosyasına her paketin PyPI adresi ve SHA-256 özeti yazılır; indirilen
dosya bu özetle doğrulanmadan kurulmaz.
"""
import hashlib
import importlib
import json
import re
import shutil
import sys
import threading
import urllib.request
import zipfile
from pathlib import Path

from .config import CACHE

MANIFEST = Path(__file__).with_name("bilesenler.json")
TARGET = CACHE / "bilesenler"
STATUS = {}            # grup -> {"durum": "hazir|indiriliyor|hata|yok", "yuzde": int, "mesaj": str}
_locks = {}


_dll_dirs = set()


def activate():
    """Daha önce indirilmiş bileşenleri import yoluna ekler."""
    if not TARGET.exists():
        return
    if str(TARGET) not in sys.path:
        sys.path.append(str(TARGET))
    if sys.platform == "win32":
        import os
        for sub in TARGET.iterdir():
            if sub.is_dir() and sub not in _dll_dirs and (sub.name.endswith(".libs") or any(sub.glob("*.dll"))):
                _dll_dirs.add(sub)
                try:
                    os.add_dll_directory(str(sub))
                except (OSError, AttributeError):
                    pass


def _manifest():
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {}


def size_mb(group):
    files = _manifest().get(group, [])
    return round(sum(f["boyut"] for f in files) / 1e6)


def available(group):
    return bool(_manifest().get(group))


def _install_wheel(path):
    with zipfile.ZipFile(path) as z:
        for m in z.infolist():
            name = m.filename
            # .data/purelib ve .data/platlib içerikleri kök dizine gider
            parts = name.split("/")
            if len(parts) > 2 and parts[0].endswith(".data") and parts[1] in ("purelib", "platlib"):
                name = "/".join(parts[2:])
            elif parts[0].endswith(".data"):
                continue
            dest = TARGET / name
            if not str(dest.resolve()).startswith(str(TARGET.resolve())):
                continue  # zip içinden dışarı yazmaya çalışan girdileri atla
            if m.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(m) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)


def ensure(group, log=print):
    """Grubu kurar (gerekirse indirir). Kuruluysa hemen döner."""
    files = _manifest().get(group)
    if not files:
        raise RuntimeError(f"'{group}' bileşeni bu sürümde indirilemiyor.")
    lock = _locks.setdefault(group, threading.Lock())
    with lock:
        done_flag = TARGET / f".{group}.tamam"
        if done_flag.exists():
            activate()
            STATUS[group] = {"durum": "hazir", "yuzde": 100, "mesaj": ""}
            return
        TARGET.mkdir(parents=True, exist_ok=True)
        dl = CACHE / "indirilenler"
        dl.mkdir(parents=True, exist_ok=True)
        total = sum(f["boyut"] for f in files) or 1
        got = 0
        label = {"ffmpeg": "FFmpeg", "altyazi": "Altyazı motoru"}.get(group, group)
        try:
            for f in files:
                path = dl / f["dosya"]
                h = hashlib.sha256()
                if not (path.exists() and path.stat().st_size == f["boyut"]):
                    tmp = path.with_suffix(".part")
                    req = urllib.request.Request(f["url"], headers={"User-Agent": "EditStudio"})
                    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as out:
                        while True:
                            chunk = r.read(1 << 16)
                            if not chunk:
                                break
                            out.write(chunk)
                            got += len(chunk)
                            pct = round(100 * got / total)
                            STATUS[group] = {"durum": "indiriliyor", "yuzde": pct,
                                             "mesaj": f"{label} indiriliyor... %{pct} ({total // 1_000_000} MB)"}
                    tmp.replace(path)
                else:
                    got += f["boyut"]
                with open(path, "rb") as fh:
                    for chunk in iter(lambda: fh.read(1 << 20), b""):
                        h.update(chunk)
                if h.hexdigest() != f["sha256"]:
                    path.unlink(missing_ok=True)
                    raise RuntimeError(f"{f['dosya']} doğrulanamadı (özet uyuşmuyor). Tekrar deneyin.")
                _install_wheel(path)
                log(f"{label}: {f['dosya']} kuruldu")
            done_flag.write_text("ok")
            shutil.rmtree(dl, ignore_errors=True)
            activate()
            importlib.invalidate_caches()
            STATUS[group] = {"durum": "hazir", "yuzde": 100, "mesaj": f"{label} hazır"}
        except Exception as e:
            STATUS[group] = {"durum": "hata", "yuzde": 0, "mesaj": f"{label} indirilemedi: {e}"}
            raise RuntimeError(f"{label} indirilemedi. İnternet bağlantını kontrol edip tekrar dene. ({e})")


def ensure_background(group):
    if not available(group) or STATUS.get(group, {}).get("durum") in ("indiriliyor", "hazir"):
        return
    STATUS[group] = {"durum": "indiriliyor", "yuzde": 0, "mesaj": "Hazırlanıyor..."}

    def run():
        try:
            ensure(group, log=lambda m: None)
        except Exception as e:
            print("Bileşen indirilemedi:", e)
    threading.Thread(target=run, daemon=True).start()


activate()


# ------------------------------------------------------------------ PyPI'dan güncel saf Python paketi
def ensure_pypi(name, log=print, label=None):
    """Saf Python bir paketi (ör. yt-dlp) PyPI'dan en güncel sürümüyle indirip kurar.

    İndirilen wheel, PyPI'nın bildirdiği SHA-256 özetiyle doğrulanır. Platformlar sık değiştiği için
    (yt-dlp gibi) 7 günden eski kurulum yeniden denetlenir."""
    import time
    label = label or name
    key = "pypi_" + re.sub(r"\W", "_", name)
    lock = _locks.setdefault(key, threading.Lock())
    with lock:
        flag = TARGET / f".{key}.tamam"
        if flag.exists() and time.time() - flag.stat().st_mtime < 7 * 86400:
            activate()
            return
        STATUS[key] = {"durum": "indiriliyor", "yuzde": 0, "mesaj": f"{label} hazırlanıyor..."}
        try:
            req = urllib.request.Request(f"https://pypi.org/pypi/{name}/json", headers={"User-Agent": "EditStudio"})
            with urllib.request.urlopen(req, timeout=30) as r:
                info = json.load(r)
            ver = info["info"]["version"]
            whl = next((u for u in info["urls"] if u["packagetype"] == "bdist_wheel" and u["filename"].endswith("-none-any.whl")), None)
            if not whl:
                raise RuntimeError("uygun paket bulunamadı")
            if flag.exists() and flag.read_text().strip() == ver:
                flag.touch()
                activate()
                STATUS[key] = {"durum": "hazir", "yuzde": 100, "mesaj": ""}
                return
            log(f"{label} indiriliyor ({ver}, {whl['size'] // 1_000_000 or 1} MB)...")
            TARGET.mkdir(parents=True, exist_ok=True)
            dl = CACHE / "indirilenler"
            dl.mkdir(parents=True, exist_ok=True)
            path = dl / whl["filename"]
            req = urllib.request.Request(whl["url"], headers={"User-Agent": "EditStudio"})
            with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as out:
                shutil.copyfileobj(r, out)
            h = hashlib.sha256(path.read_bytes()).hexdigest()
            if h != whl["digests"]["sha256"]:
                path.unlink(missing_ok=True)
                raise RuntimeError("indirilen dosya doğrulanamadı")
            mod = name.replace("-", "_")
            for old in list(TARGET.glob(f"{mod}*")):            # eski sürümü kaldır
                shutil.rmtree(old, ignore_errors=True) if old.is_dir() else old.unlink(missing_ok=True)
            _install_wheel(path)
            path.unlink(missing_ok=True)
            flag.write_text(ver)
            activate()
            importlib.invalidate_caches()
            for m in [m for m in sys.modules if m == mod or m.startswith(mod + ".")]:
                del sys.modules[m]
            STATUS[key] = {"durum": "hazir", "yuzde": 100, "mesaj": f"{label} hazır"}
            log(f"{label} hazır ({ver})")
        except Exception as e:
            STATUS[key] = {"durum": "hata", "yuzde": 0, "mesaj": str(e)}
            if flag.exists():                                   # eski kurulum duruyorsa onunla devam
                activate()
                return
            raise RuntimeError(f"{label} indirilemedi. İnternet bağlantını kontrol et. ({e})")

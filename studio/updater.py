"""Uygulama içi güncelleme.

Yeni sürümler GitHub'daki depoya "sürüm" (release) olarak yayınlanır. Her sürümde iki dosya bulunur:
- guncelleme.json: {"surum", "dosya", "sha256", "boyut", "notlar", "en_az_kurulum"}
- guncelleme-<surum>.zip: yalnızca uygulamanın kodu (app.py, studio, web), ~0.5 MB

Uygulama yeni sürümü indirir, SHA-256 özetini doğrular ve kullanıcının AppData klasörüne açar
(Program Files'a yazmak yönetici izni ister). Başlatıcı (baslatici.py) sonraki açılışta onu çalıştırır.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from .config import CACHE, KURULU, ROOT, load_settings
from .surum import SURUM

CONF = Path(__file__).with_name("guncelleme.json")
API = os.environ.get("GORILDEV_GUNCELLEME_API", "https://api.github.com")
# İkinci kanal: depodaki guncelleme/ klasörü (sürüm yayınlamadan, düz push ile güncelleme)
RAW = os.environ.get("GORILDEV_GUNCELLEME_RAW", "https://raw.githubusercontent.com")
DAL = "main"
CHECK_FILE = CACHE / "guncelleme_kontrol.json"
CHECK_EVERY = 6 * 3600
UA = {"User-Agent": "GorildevEdit-Guncelleyici", "Accept": "application/vnd.github+json"}

STATUS = {"durum": "bilinmiyor"}      # arayüze giden son denetim sonucu
_lock = threading.Lock()


def surum_tuple(t):
    return tuple(int(x) for x in re.findall(r"\d+", str(t))[:3])


def repo():
    r = load_settings().get("guncelleme_deposu")
    if not r and CONF.exists():
        try:
            r = json.loads(CONF.read_text(encoding="utf-8")).get("depo")
        except Exception:
            r = None
    r = (r or "").strip().strip("/")
    return r if re.fullmatch(r"[\w.-]+/[\w.-]+", r) else ""


def enabled():
    return bool(repo()) and (KURULU or os.environ.get("GORILDEV_GUNCELLEME_TEST") == "1")


def kod_klasoru():
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "Gorildev Edit" / "kod"


def info():
    """Arayüz için sürüm bilgisi."""
    return {"surum": SURUM, "etkin": enabled(), "depo": repo(), "kaynak_kod": not KURULU,
            "geri_donuldu": os.environ.get("GORILDEV_GERI_DONULDU"), **STATUS}


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _kanal_surumler():
    """GitHub sürümleri (releases) kanalı."""
    rel = json.loads(_get(f"{API}/repos/{repo()}/releases/latest"))
    assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
    if "guncelleme.json" not in assets:
        raise RuntimeError("sürümde guncelleme.json yok")
    man = json.loads(_get(assets["guncelleme.json"]))
    if man.get("dosya") not in assets:
        raise RuntimeError("güncelleme paketi sürümde bulunamadı")
    return man, assets[man["dosya"]], rel.get("html_url", "")


def _kanal_depo():
    """Depodaki guncelleme/ klasörü kanalı."""
    base = f"{RAW}/{repo()}/{DAL}/guncelleme"
    man = json.loads(_get(f"{base}/guncelleme.json?t={int(time.time())}"))
    dosya = str(man.get("dosya", ""))
    if not re.fullmatch(r"[\w.-]+\.zip", dosya):
        raise RuntimeError("güncelleme bilgisi geçersiz")
    return man, f"{base}/{dosya}", f"https://github.com/{repo()}"


def _en_yeni():
    """İki kanaldan hangisinde daha yeni sürüm varsa onu döndürür."""
    bulunan, hatalar = [], []
    for kanal in (_kanal_surumler, _kanal_depo):
        try:
            man, url, sayfa = kanal()
            surum_tuple(man["surum"]), man["sha256"]
            bulunan.append((man, url, sayfa))
        except Exception as e:
            hatalar.append(str(e))
    if not bulunan:
        raise RuntimeError(hatalar[-1] if hatalar else "bilgi alınamadı")
    return max(bulunan, key=lambda b: surum_tuple(b[0]["surum"]))


def check(force=False):
    """GitHub'daki son sürüme bakar. Sonuç STATUS'a da yazılır."""
    global STATUS
    if not enabled():
        STATUS = {"durum": "kapali"}
        return STATUS
    if not force and CHECK_FILE.exists():
        try:
            cached = json.loads(CHECK_FILE.read_text(encoding="utf-8"))
            bozuk = (kod_klasoru() / str(cached["sonuc"].get("yeni_surum", "-")) / ".bozuk").exists()
            if time.time() - cached.get("zaman", 0) < CHECK_EVERY and cached.get("mevcut") == SURUM and not bozuk:
                STATUS = cached["sonuc"]
                return STATUS
        except Exception:
            pass
    try:
        man, zip_url, sayfa = _en_yeni()
        newer = surum_tuple(man["surum"]) > surum_tuple(SURUM)
        if newer and (kod_klasoru() / man["surum"] / ".bozuk").exists():
            # bu sürüm bu bilgisayarda açılamamıştı: tekrar önerme, düzeltilmiş sürümü bekle
            STATUS = {"durum": "guncel", "mesaj": f"{man['surum']} sürümü bu bilgisayarda açılamadı; düzeltilmiş sürüm bekleniyor.",
                      "denetlendi": time.time()}
            return STATUS
        taban = os.environ.get("GORILDEV_TABAN") or SURUM
        full = newer and surum_tuple(man.get("en_az_kurulum", "0")) > surum_tuple(taban)
        STATUS = {"durum": "var" if newer else "guncel", "yeni_surum": man["surum"], "notlar": man.get("notlar", ""),
                  "boyut_mb": round(man.get("boyut", 0) / 1e6, 1), "tam_kurulum_gerekli": full,
                  "sayfa": sayfa, "zip_url": zip_url, "sha256": man["sha256"],
                  "boyut": man.get("boyut", 0), "denetlendi": time.time()}
        CHECK_FILE.parent.mkdir(parents=True, exist_ok=True)
        CHECK_FILE.write_text(json.dumps({"zaman": time.time(), "mevcut": SURUM, "sonuc": STATUS}), encoding="utf-8")
    except Exception as e:
        STATUS = {"durum": "hata", "mesaj": f"Güncelleme denetlenemedi: {e}"}
    return STATUS


def check_background(delay=4):
    def run():
        time.sleep(delay)
        try:
            check()
        except Exception as e:
            print("Güncelleme denetimi:", e)
    threading.Thread(target=run, daemon=True).start()


def _extract(zpath, dest):
    with zipfile.ZipFile(zpath) as z:
        for m in z.infolist():
            target = (dest / m.filename).resolve()
            if not str(target).startswith(str(dest.resolve())):
                continue      # zip dışına yazmaya çalışan girdileri atla
            if m.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(m) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def apply(progress=lambda p, m: None, log=print):
    """Yeni sürümü indirir, doğrular ve AppData'ya kurar. Uygulama yeniden başlayınca devreye girer."""
    with _lock:
        st = check(force=True)
        if st.get("durum") != "var":
            raise RuntimeError("Yüklenecek yeni sürüm yok." if st.get("durum") == "guncel" else st.get("mesaj", "Güncelleme bulunamadı."))
        if st["tam_kurulum_gerekli"]:
            raise RuntimeError("Bu güncelleme yeni bileşenler içeriyor, tam kurulum gerekiyor. İndirme sayfasını açabilirsin.")
        ver = st["yeni_surum"]
        root = kod_klasoru()
        root.mkdir(parents=True, exist_ok=True)
        zpath = root / f"indiriliyor-{ver}.zip"
        progress(5, f"Sürüm {ver} indiriliyor...")
        req = urllib.request.Request(st["zip_url"], headers=UA)
        h, got = hashlib.sha256(), 0
        with urllib.request.urlopen(req, timeout=60) as r, open(zpath, "wb") as out:
            total = int(r.headers.get("Content-Length") or st.get("boyut") or 0)
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if total:
                    progress(5 + 75 * got / total, f"Sürüm {ver} indiriliyor... %{round(100 * got / total)}")
        if h.hexdigest() != st["sha256"]:
            zpath.unlink(missing_ok=True)
            raise RuntimeError("İndirilen güncelleme doğrulanamadı (özet uyuşmuyor). Tekrar dene.")
        progress(85, "Kuruluyor...")
        dest = root / ver
        tmp = root / f".{ver}.yeni"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir()
        _extract(zpath, tmp)
        zpath.unlink(missing_ok=True)
        if not (tmp / "app.py").exists() or not (tmp / "studio" / "surum.py").exists():
            shutil.rmtree(tmp, ignore_errors=True)
            raise RuntimeError("Güncelleme paketi eksik.")
        got_ver = re.search(r'SURUM\s*=\s*"([^"]+)"', (tmp / "studio" / "surum.py").read_text(encoding="utf-8"))
        if not got_ver or got_ver[1] != ver:
            shutil.rmtree(tmp, ignore_errors=True)
            raise RuntimeError("Güncelleme paketinin sürümü beklenenden farklı.")
        shutil.rmtree(dest, ignore_errors=True)
        tmp.rename(dest)
        prev = None
        aktif = root / "aktif.json"
        if aktif.exists():
            try:
                prev = json.loads(aktif.read_text(encoding="utf-8")).get("klasor")
            except Exception:
                pass
        aktif.write_text(json.dumps({"surum": ver, "klasor": ver, "onceki": prev, "zaman": time.time()}), encoding="utf-8")
        # en fazla bir önceki sürümü sakla
        for d in root.iterdir():
            if d.is_dir() and d.name not in (ver, prev) and not d.name.startswith("."):
                shutil.rmtree(d, ignore_errors=True)
        CHECK_FILE.unlink(missing_ok=True)
        progress(100, f"Sürüm {ver} kuruldu, uygulama yeniden başlatılıyor")
        log(f"Güncelleme kuruldu: {SURUM} -> {ver}")
        return {"surum": ver}


def restart(port, delay=0.8):
    """Uygulamayı aynı portta yeniden başlatır (yeni kod başlatıcı tarafından yüklenir)."""
    def run():
        time.sleep(delay)
        env = dict(os.environ, GORILDEV_PORT=str(port), GORILDEV_YENIDEN="1")
        for k in ("GORILDEV_KOD", "GORILDEV_GERI_DONULDU"):
            env.pop(k, None)
        flags = 0
        if sys.platform == "win32":
            flags = 0x00000008 | 0x00000200      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([sys.executable, *sys.argv], env=env, close_fds=True, creationflags=flags,
                         cwd=str(Path(sys.argv[0]).resolve().parent) if sys.argv and sys.argv[0] else None)
        os._exit(0)
    threading.Thread(target=run, daemon=True).start()

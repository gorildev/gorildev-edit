"""Instagram / TikTok / YouTube bağlantısından video içe aktarma.

İndirici (yt-dlp) kuruluma gömülmez; ilk kullanımda PyPI'dan indirilir ve haftada bir güncellenir.
Platform izin vermezse (gizli hesap, giriş gerektiren video, telif koruması) kullanıcıya videoyu kendisinin
indirip eklemesi söylenir. Yalnızca hakkına sahip olduğun ya da kullanma iznin olan videoları indir.
"""
import re
import time
from pathlib import Path

from . import addons, media
from .config import FOLDERS

PLATFORMLAR = (("instagram.com", "Instagram"), ("tiktok.com", "TikTok"), ("youtube.com", "YouTube"),
               ("youtu.be", "YouTube"), ("x.com", "X"), ("twitter.com", "X"), ("facebook.com", "Facebook"),
               ("fb.watch", "Facebook"), ("vimeo.com", "Vimeo"))

ELLE = ("Videoyu kendin indirip (telefonda 'Kaydet' / bilgisayarda indir) soldaki ＋ Video ekle ile yükleyebilirsin.")


def platform(url):
    host = re.sub(r"^https?://(www\.|m\.|vm\.|vt\.)?", "", url.strip().lower()).split("/")[0]
    return next((ad for k, ad in PLATFORMLAR if host == k or host.endswith("." + k)), None)


def _dostu(msg, plat):
    m = msg.lower()
    if any(k in m for k in ("login", "log in", "sign in", "cookies", "rate-limit", "private", "authentication")):
        return f"{plat or 'Bu site'} bu videoyu giriş yapmadan indirmeye izin vermiyor (gizli hesap ya da giriş gerekiyor). " + ELLE
    if "unsupported url" in m or "no video" in m or "there is no video" in m:
        return "Bu bağlantıda indirilebilir bir video bulunamadı. Bağlantının doğrudan videoya gittiğinden emin ol. " + ELLE
    if "copyright" in m or "drm" in m:
        return "Bu video telif / kopya korumalı, indirilemiyor. " + ELLE
    if "unavailable" in m or "removed" in m or "not available" in m:
        return "Video kaldırılmış ya da bölgende erişilemiyor. " + ELLE
    if "urlopen" in m or "timed out" in m or "network" in m or "connection" in m:
        return "Siteye bağlanılamadı (internet bağlantını kontrol et). " + ELLE
    return f"{plat or 'Site'} videoyu vermedi. " + ELLE + f" (Ayrıntı: {msg[-200:]})"


def indir(url, progress=lambda p, m: None, log=print):
    """Videoyu Ham Videolar klasörüne indirir. Dönüş: dosya yolu. Hata mesajları Türkçe ve ne yapılacağını söyler."""
    url = url.strip()
    if not re.match(r"^https?://\S+$", url):
        raise RuntimeError("Geçerli bir bağlantı yapıştır (https:// ile başlayan).")
    plat = platform(url)
    progress(3, "İndirici hazırlanıyor...")
    addons.ensure_pypi("yt-dlp", log, "Video indirici")
    try:
        import yt_dlp
    except ImportError as e:
        raise RuntimeError(f"Video indirici yüklenemedi: {e}")
    dest = FOLDERS["ham"]
    dest.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    got = {}

    def hook(d):
        media.check_cancel()
        if d.get("status") == "downloading":
            tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if tot:
                progress(5 + 85 * d.get("downloaded_bytes", 0) / tot, f"{plat or 'Video'} indiriliyor... "
                         f"{d.get('downloaded_bytes', 0) / 1e6:.1f}/{tot / 1e6:.1f} MB")
        elif d.get("status") == "finished":
            got["dosya"] = d.get("filename")
            progress(92, "Birleştiriliyor...")

    opts = {"outtmpl": str(dest / f"%(title).50B_{stamp}.%(ext)s"), "noplaylist": True, "quiet": True,
            "no_warnings": True, "restrictfilenames": True, "progress_hooks": [hook],
            "format": "bv*[height<=1920][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
            "merge_output_format": "mp4", "socket_timeout": 30, "retries": 3}
    if media.ffmpeg_ready():
        opts["ffmpeg_location"] = str(media.ffmpeg_bin())
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(url, download=True)
            fn = y.prepare_filename(info)
    except media.Iptal:
        raise
    except Exception as e:
        raise RuntimeError(_dostu(str(e), plat))
    cands = [Path(fn).with_suffix(".mp4"), Path(fn)] + ([Path(got["dosya"])] if got.get("dosya") else [])
    cands += sorted(dest.glob(f"*_{stamp}.*"), key=lambda p: -p.stat().st_size)
    out = next((p for p in cands if p.is_file() and p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")), None)
    if not out:
        raise RuntimeError("İndirme bitti ama dosya bulunamadı. " + ELLE)
    progress(100, f"İndirildi: {out.name}")
    return out

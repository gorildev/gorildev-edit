"""Klasör yolları ve ayarlar."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # kod + web dosyaları
# Kurulu sürüm: Program Files\...\pkgs içinden ya da AppData'daki güncellenmiş koddan (başlatıcı işaretler)
KURULU = ROOT.name == "pkgs" or os.environ.get("GORILDEV_KURULU") == "1"

APP_NAME = "Gorildev Edit"
OLD_NAME = "Edit Studio"   # önceki sürümün klasör adı (veriler otomatik taşınır)


def _migrate(new, old):
    """Eski 'Edit Studio' klasörü varsa yeni ada taşı; taşınamazsa eskisini kullanmaya devam et."""
    if not new.exists() and old.exists():
        try:
            old.rename(new)
        except OSError:
            return old
    return new


# Kurulu sürümde (Program Files / AppData) kullanıcı verisi Belgeler klasörüne yazılır.
_env = os.environ.get("GORILDEV_DATA") or os.environ.get("EDIT_STUDIO_DATA")
if _env:
    DATA = Path(_env)
elif KURULU:
    DATA = _migrate(Path.home() / "Documents" / APP_NAME, Path.home() / "Documents" / OLD_NAME)
else:
    DATA = ROOT

WORK = DATA / "Calisma"
REFS = WORK / "1_Referanslar"
FOLDERS = {
    "ham": WORK / "2_Ham_Videolar",
    "muzik": WORK / "3_Muzik",
    "cikti": WORK / "4_Ciktilar",
    "gorsel": WORK / "5_Gorseller",
    "sfx": WORK / "6_Ses_Efektleri",
    "lut": WORK / "7_LUT",
}
FOLDER_LABELS = {
    "ref": "Referanslar (seçili stil)",
    "ham": "Ham videolarım",
    "muzik": "Müzik",
    "cikti": "Çıktılar",
    "gorsel": "Görseller & logo",
    "sfx": "Ses efektleri",
    "lut": "LUT renk paketleri",
}
STYLES_DIR = DATA / "stiller"
# Önbellek (altyazı modeli dahil, ~0.5 GB) kurulu sürümde AppData'da tutulur, Belgeler'i şişirmez.
if KURULU and os.environ.get("LOCALAPPDATA"):
    _la = Path(os.environ["LOCALAPPDATA"])
    CACHE = _migrate(_la / APP_NAME, _la / OLD_NAME) / "cache"
else:
    CACHE = DATA / ".cache"
SETTINGS_FILE = DATA / "ayarlar.json"

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mts", ".3gp"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}

MODEL = "claude-opus-5-5"


def ensure_dirs():
    for p in [REFS, *FOLDERS.values(), STYLES_DIR, CACHE]:
        p.mkdir(parents=True, exist_ok=True)


def load_settings():
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_settings(data):
    cur = load_settings()
    cur.update(data)
    SETTINGS_FILE.write_text(json.dumps(cur, indent=2, ensure_ascii=False), encoding="utf-8")


def api_key():
    return load_settings().get("api_key") or os.environ.get("ANTHROPIC_API_KEY") or ""


def _media_in(folder, exts):
    if not folder.exists():
        return []
    return sorted([p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in exts],
                  key=lambda p: p.name.lower())


def list_media(key):
    exts = {"muzik": AUDIO_EXT, "sfx": AUDIO_EXT, "gorsel": IMAGE_EXT | VIDEO_EXT, "lut": {".cube"}}.get(key, VIDEO_EXT)
    return _media_in(FOLDERS[key], exts)


def list_videos(folder):
    return _media_in(Path(folder), VIDEO_EXT)

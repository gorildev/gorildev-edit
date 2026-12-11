"""Gorildev Edit başlatıcısı (kurulu sürümde masaüstü kısayolu bunu çalıştırır).

Uygulama içinden inen güncellemeler Program Files'a değil kullanıcının AppData klasörüne yazılır
(yönetici izni gerekmesin diye). Bu başlatıcı orada daha yeni ve sağlam bir sürüm varsa onu, yoksa
kurulumla gelen sürümü çalıştırır. Yeni sürüm açılırken hata verirse onu "bozuk" işaretleyip
kurulumla gelen sürüme geri döner; videolara ve ayarlara dokunulmaz.
"""
import json
import os
import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent


def kod_klasoru():
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "Gorildev Edit" / "kod"


def surum_tuple(t):
    return tuple(int(x) for x in re.findall(r"\d+", str(t))[:3])


def dosya_surumu(kok):
    try:
        m = re.search(r'SURUM\s*=\s*"([^"]+)"', (Path(kok) / "studio" / "surum.py").read_text(encoding="utf-8"))
        return m[1] if m else "0"
    except OSError:
        return "0"


def _temizle(kok):
    for name in list(sys.modules):
        if name == "app" or name == "studio" or name.startswith("studio."):
            del sys.modules[name]
    while str(kok) in sys.path:
        sys.path.remove(str(kok))


def _adaylar(root, taban):
    """Denenecek güncellenmiş kod klasörleri: önce aktif sürüm, sonra bir önceki."""
    try:
        info = json.loads((root / "aktif.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for name in (info.get("klasor"), info.get("onceki")):
        if not name:
            continue
        kok = root / name
        if ((kok / "app.py").exists() and not (kok / ".bozuk").exists()
                and surum_tuple(dosya_surumu(kok)) > surum_tuple(taban)):
            out.append(kok)
    return out


def main():
    os.environ["GORILDEV_KURULU"] = "1"
    taban = dosya_surumu(HERE)
    os.environ["GORILDEV_TABAN"] = taban
    for kok in _adaylar(kod_klasoru(), taban):
        sys.path.insert(0, str(kok))
        os.environ["GORILDEV_KOD"] = str(kok)
        try:
            import app
            app.main()
            return
        except SystemExit:
            raise
        except Exception:
            (kok / ".bozuk").write_text(traceback.format_exc(), encoding="utf-8")
            _temizle(kok)
            os.environ.pop("GORILDEV_KOD", None)
            os.environ.setdefault("GORILDEV_GERI_DONULDU", dosya_surumu(kok))
    sys.path.insert(0, str(HERE))
    import app
    app.main()


if __name__ == "__main__":
    main()

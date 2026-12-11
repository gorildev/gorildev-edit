"""Kuruluma gömülmeyen paketler için bilesenler.json üretir.

Kullanım: make_manifest.py <tum_wheel_klasoru> <gomulu_wheel_klasoru> <cikti.json>
Her paketin indirme adresi ve SHA-256 özeti PyPI'dan alınır; uygulama indirdiği dosyayı
bu özetle doğrular.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

allw, basew, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
base = {p.name for p in basew.glob("*.whl")}
manifest = {"ffmpeg": [], "altyazi": []}
for whl in sorted(allw.glob("*.whl")):
    if whl.name in base:
        continue
    name, version = whl.name.split("-")[:2]
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as r:
        info = json.load(r)
    entry = next((u for u in info["urls"] if u["filename"] == whl.name), None)
    if entry is None:
        sys.exit(f"PyPI'da bulunamadı: {whl.name}")
    digest = hashlib.sha256(whl.read_bytes()).hexdigest()
    if digest != entry["digests"]["sha256"]:
        sys.exit(f"Özet uyuşmuyor: {whl.name}")
    group = "ffmpeg" if name.lower().replace("-", "_") == "imageio_ffmpeg" else "altyazi"
    manifest[group].append({"dosya": whl.name, "url": entry["url"], "sha256": digest,
                            "boyut": whl.stat().st_size})
out.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
for g, files in manifest.items():
    print(f"{g}: {len(files)} paket, {sum(f['boyut'] for f in files) / 1e6:.1f} MB")
    for f in files:
        print("   ", f["dosya"])

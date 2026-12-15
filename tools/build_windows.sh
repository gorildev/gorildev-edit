#!/usr/bin/env bash
# Windows kurulum dosyasını (GorildevEdit_Kurulum.exe) Linux/macOS üzerinde üretir.
# Gerekenler: python3, pip, makensis (apt install nsis), pynsist (pip install pynsist), internet.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$HERE/dist}"
VER="$(python3 -c "import re,sys;print(re.search(r'SURUM\s*=\s*\"([^\"]+)\"',open(sys.argv[1]).read())[1])" "$HERE/studio/surum.py")"
DEPO="${GORILDEV_DEPO:-}"                                     # örn. kullanici/gorildev-edit (güncellemelerin yayınlandığı depo)
EN_AZ_KURULUM="$(cat "$HERE/tools/en_az_kurulum.txt" 2>/dev/null || echo "$VER")"
NOTLAR_DOSYA="${GORILDEV_NOTLAR:-$HERE/tools/surum_notlari.txt}"
echo "Sürüm: $VER  Depo: ${DEPO:-(tanımsız)}"
B="$(mktemp -d)"
PY_VER="3.12.8"
echo "Derleme klasörü: $B"
cp -r "$HERE/app.py" "$HERE/baslatici.py" "$HERE/studio" "$HERE/web" "$HERE/README.md" "$HERE/tools/installer_template.nsi" "$B/"
if [ -n "$DEPO" ]; then printf '{"depo": "%s"}\n' "$DEPO" > "$B/studio/guncelleme.json"; fi
find "$B" -name "__pycache__" -prune -exec rm -rf {} +
cp "$HERE/studio/goril.ico" "$B/icon.ico"            # 🦍 simge (tools/make_icon.py ile üretilir)
mkdir -p "$B/wheels"
# proxy-tools sadece kaynak olarak yayınlanıyor: saf Python wheel'e çevir
python3 -m venv "$B/.bv"
"$B/.bv/bin/pip" install -q -U pip setuptools wheel
"$B/.bv/bin/pip" wheel -q --no-deps proxy-tools -w "$B/wheels"
PIPOPT=(-q --only-binary=:all: --platform win_amd64 --python-version 3.12 --implementation cp
        --abi cp312 --abi abi3 --abi none)
BASE_REQ=("flask>=3.0" "numpy>=1.26" "anthropic>=2.20" "pywebview>=5.0" "pillow>=10" pythonnet colorama)
EXTRA_REQ=("imageio-ffmpeg>=0.5" "faster-whisper>=1.1")
# 1) tam paket seti (sürümler burada belirlenir)
mkdir -p "$B/allw"
cp "$B"/wheels/*.whl "$B/allw/"
pip download "${PIPOPT[@]}" --find-links "$B/allw" -d "$B/allw" "${BASE_REQ[@]}" "${EXTRA_REQ[@]}"
# 2) kuruluma gömülecek temel set: aynı sürümlerle, yalnızca allw içinden
pip download "${PIPOPT[@]}" --no-index --find-links "$B/allw" -d "$B/wheels" "${BASE_REQ[@]}"
# 3) geri kalanlar ilk kullanımda PyPI'dan indirilir: adres + SHA-256 listesini yaz
python3 "$HERE/tools/make_manifest.py" "$B/allw" "$B/wheels" "$B/studio/bilesenler.json"
# pynsist "cp311.cp312...-none-any" gibi sıkıştırılmış etiketleri okuyamıyor; bunlar saf Python, py3 olarak adlandır
for w in "$B"/wheels/*-none-any.whl; do
  n="$(basename "$w")"
  if [[ "$n" =~ ^(.+)-(cp[0-9]+\.)+cp[0-9]+-none-any\.whl$ ]]; then mv "$w" "$B/wheels/${BASH_REMATCH[1]}-py3-none-any.whl"; fi
done
# Visual C++ çalışma zamanı (indirilen altyazı motoru ctranslate2/onnxruntime için gerekli), pythonw.exe'nin yanına konur
mkdir -p "$B/msvc" "$B/vcdll"
pip download -q --only-binary=:all: --no-deps --platform win_amd64 --python-version 3.12 --implementation cp \
    --abi cp312 msvc-runtime -d "$B/msvc"
(cd "$B/msvc" && python3 -m zipfile -e ./*.whl .)
VCDLLS="msvcp140.dll msvcp140_1.dll msvcp140_2.dll vcruntime140.dll vcruntime140_1.dll vcomp140.dll concrt140.dll"
for d in $VCDLLS; do cp "$(find "$B/msvc" -iname "$d" | head -1)" "$B/vcdll/$d"; done
VCFILES=""
for d in $VCDLLS; do VCFILES="$VCFILES
    vcdll/$d > \$INSTDIR\Python"; done
cat > "$B/installer.cfg" <<CFG
[Application]
name=Gorildev Edit
version=$VER
publisher=Gorildev
entry_point=baslatici:main
icon=icon.ico
console=false

[Python]
version=$PY_VER
bitness=64
include_msvcrt=true

[Include]
local_wheels=wheels/*.whl
files=app.py > \$INSTDIR\pkgs
    baslatici.py > \$INSTDIR\pkgs
    studio > \$INSTDIR\pkgs
    web > \$INSTDIR\pkgs
    README.md$VCFILES

[Build]
installer_name=GorildevEdit_Kurulum.exe
nsi_template=installer_template.nsi
CFG
(cd "$B" && python3 -m nsist installer.cfg)
mkdir -p "$OUT"
cp "$B/build/nsis/GorildevEdit_Kurulum.exe" "$OUT/"
# uygulama içi güncelleme paketi: yalnızca kod (Python ve kütüphaneler kurulu kalır)
find "$B" -name "__pycache__" -prune -exec rm -rf {} +
(cd "$B" && python3 - "$OUT" "$VER" "$EN_AZ_KURULUM" "$NOTLAR_DOSYA" <<'PY'
import hashlib, json, os, sys, time, zipfile
out, ver, min_ver, notes_file = sys.argv[1:5]
name = f"guncelleme-{ver}.zip"
zpath = os.path.join(out, name)
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
    for top in ("app.py", "baslatici.py", "README.md"):
        z.write(top)
    for d in ("studio", "web"):
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in files:
                z.write(os.path.join(root, f))
data = open(zpath, "rb").read()
notes = open(notes_file, encoding="utf-8").read().strip() if os.path.exists(notes_file) else ""
man = {"surum": ver, "dosya": name, "sha256": hashlib.sha256(data).hexdigest(), "boyut": len(data),
       "en_az_kurulum": min_ver, "notlar": notes, "tarih": time.strftime("%Y-%m-%d")}
json.dump(man, open(os.path.join(out, "guncelleme.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"Güncelleme paketi: {name} ({len(data) / 1e6:.2f} MB)")
PY
)
echo "Hazır: $OUT/GorildevEdit_Kurulum.exe, $OUT/guncelleme-$VER.zip, $OUT/guncelleme.json"

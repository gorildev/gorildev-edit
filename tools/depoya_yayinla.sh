#!/usr/bin/env bash
# Yeni sürümü depodaki guncelleme/ klasörüne koyar (GitHub "Release" gerekmez).
# Kullanım: DEPO_KLASORU=/yol/gorildev-edit tools/depoya_yayinla.sh
set -euo pipefail
cd "$(dirname "$0")/.."
: "${DEPO_KLASORU:?DEPO_KLASORU (git klonunun yolu) gerekli}"
DEPO="$(git -C "$DEPO_KLASORU" remote get-url origin | sed -E 's#.*github.com[:/]##; s#\.git$##')"
VER="$(python3 -c "import re,sys;print(re.search(r'SURUM\s*=\s*\"([^\"]+)\"',open(sys.argv[1]).read())[1])" studio/surum.py)"
GORILDEV_DEPO="$DEPO" bash tools/build_windows.sh
mkdir -p "$DEPO_KLASORU/guncelleme"
rm -f "$DEPO_KLASORU"/guncelleme/guncelleme-*.zip
cp "dist/guncelleme-$VER.zip" dist/guncelleme.json "$DEPO_KLASORU/guncelleme/"
echo "Hazır: $DEPO_KLASORU/guncelleme ($VER). Şimdi commit + push yap."

#!/usr/bin/env bash
# Yeni sürümü GitHub'a yayınlar: önce derler, sonra sürüm (release) oluşturup dosyaları yükler.
# Kullanım: GORILDEV_DEPO=kullanici/depo tools/yayinla.sh
# Gerekenler: build_windows.sh'nin gerekenleri + yetkili gh (GitHub CLI).
# Yayın öncesi: studio/surum.py içindeki SURUM'u artır, tools/surum_notlari.txt'yi güncelle.
# Yeni bir Python kütüphanesi eklendiyse tools/en_az_kurulum.txt'yi bu sürüme çek (kullanıcı tam kurulum indirir).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
: "${GORILDEV_DEPO:?GORILDEV_DEPO=kullanici/depo olarak verilmeli}"
OUT="$HERE/dist"
rm -rf "$OUT"
bash "$HERE/tools/build_windows.sh" "$OUT"
VER="$(python3 -c "import json;print(json.load(open('$OUT/guncelleme.json'))['surum'])")"
if gh release view "v$VER" -R "$GORILDEV_DEPO" >/dev/null 2>&1; then
  echo "v$VER zaten yayınlanmış. studio/surum.py içindeki sürümü artır." >&2; exit 1
fi
gh release create "v$VER" -R "$GORILDEV_DEPO" --title "Gorildev Edit $VER" --notes-file "$HERE/tools/surum_notlari.txt" \
  "$OUT/guncelleme-$VER.zip" "$OUT/guncelleme.json" "$OUT/GorildevEdit_Kurulum.exe"
echo "Yayınlandı: https://github.com/$GORILDEV_DEPO/releases/tag/v$VER"

#!/usr/bin/env bash
# macOS / Linux başlatıcı
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
source .venv/bin/activate
python -m pip install -q --disable-pip-version-check -r requirements.txt
python app.py "$@"

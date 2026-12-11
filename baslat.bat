@echo off
chcp 65001 >nul
title Gorildev Edit
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python bulunamadi. https://www.python.org/downloads/ adresinden Python 3.11+ kur.
  echo Kurulumda "Add python.exe to PATH" kutusunu isaretlemeyi unutma.
  pause
  exit /b 1
)
if not exist .venv (
  echo Ilk kurulum yapiliyor, birkac dakika surebilir...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -q --disable-pip-version-check -r requirements.txt
python app.py
if errorlevel 1 pause

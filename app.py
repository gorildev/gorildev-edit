"""Gorildev Edit — yapay zekalı şablon edit ve video düzenleme uygulaması.

Çalıştır:  python app.py   (seçenekler: --tarayici, --sunucu)
"""
import copy
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid
import webbrowser
from pathlib import Path

from flask import Flask, jsonify, request, send_file, abort, send_from_directory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import addons, ai, analyzer, captions, config, editor, media, planner, renderer, sfx, updater, style as stylemod  # noqa: E402
from studio import cikartma, donanim, kapak, lut, muzik, oneriler, sablonlar, smart  # noqa: E402

config.ensure_dirs()
stylemod.ensure_defaults()
WEB = config.ROOT / "web"
app = Flask(__name__, static_folder=None)


def _warm_library():
    """Hazır müzik parçalarını arka planda önceden üretir (ilk dinleme beklemesin)."""
    time.sleep(8)
    try:
        if donanim.mode() == "acik":
            donanim.detect()                 # ekran kartı kodlayıcısı var mı (yalnızca kullanıcı açtıysa)
    except Exception:
        traceback.print_exc()
    for k in muzik.KUTUPHANE:
        try:
            muzik.path(k)
        except Exception:
            traceback.print_exc()
    for k in sfx.EFEKTLER:                  # ses efektleri de (zaman çizelgesi gerçek uzunluğu bilsin)
        try:
            sfx.builtin_path(k)
        except Exception:
            traceback.print_exc()


threading.Thread(target=_warm_library, daemon=True).start()
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 ** 3

# ---------------------------------------------------------------- kayıt halkası + oturum bayrağı
import collections  # noqa: E402
import json as _json  # noqa: E402
import atexit  # noqa: E402

_LOGBUF = collections.deque(maxlen=400)


class _Tee:
    """print / hata çıktılarını hem asıl yere yazar hem de 'Sorun bildir' için son satırları tutar."""
    def __init__(self, base):
        self.base, self._part = base, ""

    def write(self, s):
        try:
            if self.base:
                self.base.write(s)
        except Exception:
            pass
        self._part += s
        while "\n" in self._part:
            line, self._part = self._part.split("\n", 1)
            _LOGBUF.append(line[-500:])
        return len(s)

    def flush(self):
        try:
            if self.base:
                self.base.flush()
        except Exception:
            pass

    def __getattr__(self, k):
        return getattr(self.base, k)


_SESSION_FILE = config.CACHE / "oturum.json"
try:
    _PREV_SESSION = _json.loads(_SESSION_FILE.read_text(encoding="utf-8"))
except (OSError, ValueError):
    _PREV_SESSION = {}


def _session_flag(acik):
    try:
        _SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        _SESSION_FILE.write_text(_json.dumps({"acik": acik, "zaman": time.time()}), encoding="utf-8")
    except OSError:
        pass


# ---------------------------------------------------------------- işler (arka plan)
JOBS = {}
_job_lock = threading.Lock()  # aynı anda tek ağır iş


def start_job(kind, fn, stil_id=None, ad=None):
    jid = uuid.uuid4().hex[:8]
    job = {"id": jid, "tur": kind, "stil_id": stil_id, "durum": "bekliyor", "yuzde": 0, "mesaj": "Sırada...",
           "log": [], "sonuc": None, "hata": None, "basladi": time.time(), "ad": ad}
    JOBS[jid] = job

    def progress(p, msg):
        job["yuzde"], job["mesaj"] = round(p), msg
        job["log"].append(msg)

    def log(msg):
        job["log"].append(msg)
        job["mesaj"] = msg

    def runner():
        with _job_lock:
            if job.get("iptal"):
                job["durum"], job["mesaj"] = "iptal", "İptal edildi"
                return
            job["durum"] = "calisiyor"
            media.current.job = job
            try:
                res = fn(progress, log)
                if job.get("iptal"):
                    raise media.Iptal("İşlem durduruldu.")
                job["sonuc"] = res
                job["durum"], job["yuzde"] = "bitti", 100
            except Exception as e:
                if job.get("iptal"):
                    job["durum"], job["mesaj"] = "iptal", "Durduruldu"
                else:
                    traceback.print_exc()
                    job["durum"], job["hata"] = "hata", str(e)[-1500:]
                    job["mesaj"] = "Hata oluştu"
            finally:
                media.current.job = None

    threading.Thread(target=runner, daemon=True).start()
    return job


def _music():
    files = config.list_media("muzik")
    chosen = config.load_settings().get("muzik")
    if chosen == "__yok__":
        return None
    for f in files:
        if f.name == chosen:
            return f
    return files[0] if files else None


def _context():
    m = _music()
    return {"ham_videolar": [f.name for f in config.list_media("ham")], "muzik": m.name if m else None}


def _rel(p):
    return Path(p).resolve().relative_to(config.DATA.resolve()).as_posix()


def _safe(rel):
    p = (config.DATA / rel).resolve()
    if config.WORK.resolve() not in p.parents:
        abort(403)
    return p


def _sid(sid):
    try:
        stylemod._p(sid)
    except ValueError:
        abort(400)
    if not stylemod._p(sid).exists():
        abort(404, "Stil bulunamadı")
    return sid


def _files(paths, kind):
    out = []
    ready = media.ffmpeg_ready()
    for f in paths:
        info = media.probe(f) if ready and kind != "lut" else {}
        out.append({"ad": f.name, "yol": _rel(f), "sure": round(info.get("duration", 0), 1),
                    "boyut": f"{info.get('width', 0)}x{info.get('height', 0)}" if kind not in ("muzik", "sfx") else "", "resim": f.suffix.lower() in config.IMAGE_EXT,
                    "mb": round(f.stat().st_size / 1e6, 1), "zaman": f.stat().st_mtime})
    if kind == "cikti":
        out.sort(key=lambda x: -x["zaman"])
    return out


def _folder_for(key):
    """'ham', 'muzik', 'cikti' veya 'ref:<stil_id>'."""
    if key and key.startswith("ref:"):
        return stylemod.ref_folder(_sid(key[4:]))
    if key in config.FOLDERS:
        return config.FOLDERS[key]
    abort(400)


def _plan_view(plan):
    if not plan:
        return None
    return {**plan, "vuruslar": plan.get("vuruslar", [])[:400],
            "klipler": [{k: v for k, v in c.items() if k != "yol"} for c in plan["klipler"]]}


# ---------------------------------------------------------------- sayfalar
@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.get("/web/<path:name>")
def web_files(name):
    return send_from_directory(WEB, name)


@app.get("/api/state")
def state():
    folders = {k: {"etiket": config.FOLDER_LABELS[k], "dosyalar": _files(config.list_media(k), k),
                   "klasor": str(config.FOLDERS[k])} for k in config.FOLDERS}
    m = _music()
    s = config.load_settings()
    return jsonify({"klasorler": folders, "stiller": stylemod.list_styles(), "ai": ai.available(),
                    "muzik_secili": m.name if m else None, "muzik_ayar": s.get("muzik"),
                    "whisper_model": captions.model_name(), "whisper_boyutlar": captions.MODEL_SIZES,
                    "veri_klasoru": str(config.DATA), "bilesenler": addons.STATUS, "guncelleme": updater.info(),
                    "isler": sorted(JOBS.values(), key=lambda j: -j["basladi"])[:5], "donanim": donanim.info()})


@app.get("/api/media")
def serve_media():
    p = _safe(request.args["yol"])
    if not p.is_file():
        abort(404)
    return send_file(p, conditional=True)


@app.get("/api/thumb")
def thumb():
    if not media.ffmpeg_ready():
        abort(404)
    try:
        return send_file(media.thumbnail(_safe(request.args["yol"])), max_age=3600)
    except Exception:
        abort(404)


@app.post("/api/upload")
def upload():
    folder = _folder_for(request.form.get("klasor"))
    saved = []
    for f in request.files.getlist("dosyalar"):
        name = Path(f.filename).name
        if name:
            f.save(folder / name)
            saved.append(name)
    return jsonify({"kaydedilen": saved})


@app.post("/api/delete")
def delete():
    p = _safe(request.json["yol"])
    p.unlink(missing_ok=True)
    p.with_suffix(".plan.json").unlink(missing_ok=True)
    return jsonify({"ok": True})


@app.post("/api/open_folder")
def open_folder():
    path = str(_folder_for(request.json.get("klasor")))
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:
        return jsonify({"ok": False, "hata": str(e)})
    return jsonify({"ok": True})


@app.post("/api/settings")
def settings():
    data = {k: v for k, v in request.json.items() if k in ("api_key", "muzik", "whisper_model")}
    if request.json.get("donanim") in ("acik", "kapali"):
        data["donanim"] = request.json["donanim"]
    config.save_settings(data)
    return jsonify({"ok": True, "ai": ai.available()})


# ---------------------------------------------------------------- stiller
def _style_payload(sid):
    d = stylemod.load(sid)
    folder = stylemod.ref_folder(sid)
    return {**d, "gecmis": stylemod.history_info(sid), "plan": _plan_view(stylemod.load_plan(sid)),
            "referanslar": _files(config.list_videos(folder), "ref"), "ref_yol": str(folder)}


@app.get("/api/style/<sid>")
def get_style(sid):
    return jsonify(_style_payload(_sid(sid)))


@app.post("/api/style/<sid>")
def save_style(sid):
    body = request.json
    stylemod.save(_sid(sid), body["stil"], body.get("kilitli"), body.get("tur"), label=body.get("etiket", "Elle ayar"))
    return jsonify(_style_payload(sid))


@app.post("/api/styles")
def create_style():
    body = request.json or {}
    name = (body.get("ad") or "Yeni stil").strip()[:60]
    sid = stylemod.create(name, body.get("tur", "degisken"), copy_from=body.get("kopya") or None)
    return jsonify({"id": sid, "stiller": stylemod.list_styles()})


@app.post("/api/style/<sid>/delete")
def delete_style(sid):
    if len(stylemod.list_styles()) <= 1:
        return jsonify({"hata": "En az bir stil kalmalı."}), 400
    stylemod.delete(_sid(sid))
    return jsonify({"stiller": stylemod.list_styles()})


@app.post("/api/style/<sid>/undo")
def undo_style(sid):
    if stylemod.undo(_sid(sid), redo=bool((request.json or {}).get("ileri"))) is None:
        return jsonify({"hata": "Geri alınacak adım yok."}), 400
    return jsonify(_style_payload(sid))


@app.post("/api/style/<sid>/reset")
def reset_style(sid):
    stylemod.reset(_sid(sid))
    return jsonify(_style_payload(sid))


@app.post("/api/learn/<sid>")
def learn(sid):
    _sid(sid)
    note = (request.json or {}).get("not", "")
    refs = config.list_videos(stylemod.ref_folder(sid))
    if not refs:
        return jsonify({"hata": "Önce bu stilin referans klasörüne örnek edit videoları koy."}), 400

    def work(progress, log):
        progress(5, f"{len(refs)} referans video inceleniyor...")
        metrics = analyzer.analyze_folder(refs, log)
        d = stylemod.load(sid)
        rule = analyzer.metrics_to_style(metrics, d["stil"])
        reply = "Referansları ölçtüm (kesim hızı, renk, geçişler, ritim) ve stili buna göre ayarladım."
        result = rule
        if ai.available():
            progress(50, "Yapay zeka referans karelerine bakıyor...")
            try:
                result, reply = ai.learn_style(refs, metrics, rule, d["tur"], note, log)
            except Exception as e:
                log(f"Claude analizi başarısız, ölçüm sonucu kullanıldı: {e}")
        result["ad"] = d["stil"]["ad"]
        result["altyazi"] = d["stil"]["altyazi"]
        stylemod.save(sid, result, label="Referanslardan öğrenildi")
        return {"cevap": reply, "olcumler": metrics}

    return jsonify(start_job("ogren", work, sid))


# ---------------------------------------------------------------- plan (timeline)
def _raws():
    raws = config.list_media("ham")
    if not raws:
        raise RuntimeError("Ham videolar klasörü boş.")
    return raws


def _make_plan(sid, style, tur, log, fresh=False, raws=None, music="auto"):
    """Kilitli klip varsa planı korur, diğerlerini yeniler; yoksa yeni plan kurar."""
    raws = raws or _raws()
    music = _music() if music == "auto" else music
    old = stylemod.load_plan(sid)
    if old and not fresh and any(c.get("kilit") for c in old["klipler"]):
        log("Kilitli klipler korunuyor, diğerleri yeniden seçiliyor")
        try:
            plan = planner.reroll_unlocked(old, raws, style)
            plan["altyazi"] = None
            return plan
        except Exception as e:
            log(f"Eski plan kullanılamadı ({e}), yeni plan kuruluyor")
    plan = planner.build_plan(style, raws, music, mode=tur, log=log)
    plan["stil_id"] = sid
    return plan


@app.post("/api/plan/<sid>/new")
def plan_new(sid):
    _sid(sid)
    fresh = bool((request.json or {}).get("sifirla"))

    def work(progress, log):
        d = stylemod.load(sid)
        progress(10, "Plan çıkarılıyor (hareket analizi)...")
        plan = _make_plan(sid, d["stil"], d["tur"], log, fresh)
        stylemod.save_plan(sid, plan)
        return {"plan": _plan_view(plan)}

    try:
        _raws()
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    return jsonify(start_job("plan", work, sid))


@app.post("/api/plan/<sid>/edit")
def plan_edit(sid):
    _sid(sid)
    plan = stylemod.load_plan(sid)
    if not plan:
        return jsonify({"hata": "Önce bir plan oluştur."}), 400
    b = request.json
    op, i, j = b.get("islem"), b.get("i"), b.get("j")
    d = stylemod.load(sid)
    n = len(plan["klipler"])
    if i is not None and not 0 <= int(i) < n or j is not None and not 0 <= int(j) < n:
        return jsonify({"hata": "Geçersiz klip"}), 400
    try:
        if op == "yeniden_sec":
            planner.reroll(plan, [int(i)], _raws(), d["stil"])
        elif op == "kilitsizleri_yenile":
            planner.reroll_unlocked(plan, _raws(), d["stil"])
        elif op == "degistir":      # iki klibin içeriğini takas (ritim yerinde kalır)
            planner.swap(plan, int(i), int(j))
        elif op == "tasi":          # klibi süresiyle birlikte taşı
            planner.move(plan, int(i), int(j))
        elif op == "guncelle":
            planner.update_clip(plan, int(i), b.get("degisiklik", {}), _raws(), d["stil"])
        elif op == "sil":
            planner.delete_clip(plan, int(i))
        elif op == "kopyala":
            planner.duplicate_clip(plan, int(i))
        elif op == "hepsini_kilitle":
            val = bool(b.get("deger", True))
            for c in plan["klipler"]:
                c["kilit"] = val
        else:
            return jsonify({"hata": "Bilinmeyen işlem"}), 400
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    if op not in ("hepsini_kilitle",) and plan.get("altyazi"):
        plan["altyazi"] = None  # zamanlama değişti, altyazı yeniden üretilecek
    stylemod.save_plan(sid, plan)
    return jsonify({"plan": _plan_view(plan)})


@app.post("/api/plan/<sid>/captions")
def plan_captions(sid):
    _sid(sid)
    b = request.json or {}
    plan = stylemod.load_plan(sid)
    if not plan:
        return jsonify({"hata": "Önce bir plan oluştur."}), 400
    op = b.get("islem")
    if op == "olustur":
        def work(progress, log):
            d = stylemod.load(sid)
            progress(10, "Konuşma yazıya dökülüyor...")
            p = stylemod.load_plan(sid)
            p["altyazi"] = captions.build(p, d["stil"], log)
            stylemod.save_plan(sid, p)
            return {"plan": _plan_view(p)}
        return jsonify(start_job("altyazi", work, sid))
    chunks = plan.get("altyazi") or []
    i = int(b.get("i", -1))
    if not 0 <= i < len(chunks):
        return jsonify({"hata": "Geçersiz altyazı"}), 400
    if op == "duzenle":
        captions.retext(chunks[i], b.get("metin", ""))
    elif op == "sil":
        chunks.pop(i)
    stylemod.save_plan(sid, plan)
    return jsonify({"plan": _plan_view(plan)})


# ---------------------------------------------------------------- render
def _render_job(sid, preview, new_plan=True, style_override=None):
    _raws()

    def work(progress, log):
        d = stylemod.load(sid)
        style = style_override or d["stil"]
        progress(2, "Videolar inceleniyor...")
        plan = stylemod.load_plan(sid)
        if new_plan or not plan:
            plan = _make_plan(sid, style, d["tur"], log)
        plan["stil_id"] = sid
        progress(5, f"Plan hazır: {len(plan['klipler'])} klip, {plan['toplam']} sn")
        out = renderer.render(style, plan, preview=preview, progress=progress, log=log)
        stylemod.save_plan(sid, plan)
        return {"cikti": _rel(out), "ad": out.name, "plan": _plan_view(plan)}

    return start_job("render", work, sid)


@app.post("/api/render/<sid>")
def render(sid):
    body = request.json or {}
    try:
        return jsonify(_render_job(_sid(sid), bool(body.get("onizleme")), body.get("yeni_plan", True)))
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400


@app.post("/api/batch/<sid>")
def batch(sid):
    """Toplu edit: her ham video ayrı ayrı bu stille editlenir."""
    _sid(sid)
    body = request.json or {}
    preview = bool(body.get("onizleme"))
    selected = set(body.get("dosyalar") or [])
    try:
        raws = [f for f in _raws() if not selected or f.name in selected]
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400

    def work(progress, log):
        d = stylemod.load(sid)
        outs, errors = [], []
        for k, f in enumerate(raws):
            base = 100 * k / len(raws)
            span = 100 / len(raws)

            def sub(p, m, base=base, span=span, k=k):
                progress(base + span * p / 100, f"[{k + 1}/{len(raws)}] {f.name}: {m}")
            try:
                sub(1, "plan çıkarılıyor")
                plan = planner.build_plan(d["stil"], [f], _music(), mode=d["tur"], log=log)
                plan["stil_id"] = sid
                name = f"edit_{renderer._safe_name(d['stil']['ad'])}_{renderer._safe_name(f.stem)}" \
                       f"{'_onizleme' if preview else ''}.mp4"
                out = renderer.render(d["stil"], plan, preview=preview, progress=sub, out_name=name, log=log)
                outs.append({"ad": out.name, "cikti": _rel(out)})
            except Exception as e:
                traceback.print_exc()
                errors.append(f"{f.name}: {str(e)[-300:]}")
                log(f"{f.name} atlandı: {e}")
        if not outs:
            raise RuntimeError("Hiçbir video editlenemedi.\n" + "\n".join(errors))
        return {"ciktilar": outs, "hatalar": errors}

    return jsonify(start_job("toplu", work, sid))


@app.post("/api/command")
def command():
    body = request.json
    sid, text = _sid(body.get("stil_id")), body.get("metin", "").strip()
    if not text:
        return jsonify({"hata": "Boş komut"}), 400
    d = stylemod.load(sid)
    new, reply, do_render, source = ai.interpret(text, d["stil"], d["tur"], _context())
    override = None
    if d["tur"] == "sabit" and d["kilitli"]:
        reply += "\n🔒 Bu stil kilitli: değişiklik sadece bu edite uygulanır, şablon değişmedi."
        override = new
    else:
        stylemod.save(sid, new, label=f"Komut: {text[:50]}")
    job = None
    if do_render:
        try:
            job = _render_job(sid, bool(body.get("onizleme")), True, override)
        except RuntimeError as e:
            reply += f"\n⚠️ {e}"
    return jsonify({"cevap": reply, "kaynak": source, "is": job, **_style_payload(sid)})


# ---------------------------------------------------------------- Video Düzenle modu
def _edit_key(rel):
    """Proje anahtarı: projenin açıldığı video (veri klasörüne göre yol)."""
    p = _safe(rel)
    if not p.exists() and not editor._path(rel).exists():
        abort(404, "Video bulunamadı")
    return rel


def _in_work(rel):
    try:
        p = (config.DATA / rel).resolve()
    except (OSError, ValueError):
        return False
    return config.WORK.resolve() in p.parents and p.is_file()


def _fix_state(st):
    """Müzik yolunu göreli sakla, var olmayan / izin verilmeyen klipleri, katmanları ve efektleri at."""
    f = st["muzik"]["dosya"]
    if f:
        try:
            st["muzik"]["dosya"] = _rel(f) if Path(f).is_absolute() else f
        except ValueError:
            st["muzik"]["dosya"] = ""
    st["klipler"] = [c for c in st["klipler"] if _in_work(c["yol"])]
    st["katmanlar"] = [k for k in st["katmanlar"] if _in_work(k["yol"])]
    if st["logo"]["dosya"] and not _in_work(st["logo"]["dosya"]):
        st["logo"]["dosya"] = ""
    st["sesefektler"] = [e for e in st["sesefektler"] if e["ad"] in sfx.EFEKTLER or _in_work(e["ad"])]
    if st["gecis_sesi"] and not (st["gecis_sesi"] in sfx.EFEKTLER or _in_work(st["gecis_sesi"])):
        st["gecis_sesi"] = ""
    return st


def _gorseller():
    return [_rel(f) for f in config.list_media("gorsel")]


def _videos():
    """Projeye eklenebilecek videolar (ham + çıktılar)."""
    return [_rel(f) for k in ("ham", "cikti") for f in config.list_media(k)]


def _dur_of(rel):
    p = config.DATA / rel
    return media.probe(p)["duration"] if p.is_file() else 0.0


def _edit_payload(rel, d=None):
    d = d or editor.load(rel)
    st = d["durum"]
    infos = editor.clip_infos(st)
    durs = [i["duration"] for i in infos]
    lay, total = editor.layout(st, durs)
    klipler = []
    for i, (c, inf) in enumerate(zip(st["klipler"], infos)):
        klipler.append({"ad": Path(c["yol"]).name, "yol": c["yol"], "sure": round(inf["duration"], 2),
                        "boyut": f"{inf['width']}x{inf['height']}", "ses": inf["has_audio"], "yok": bool(inf.get("yok")),
                        "parcalar": editor.keep_segments(c, inf["duration"]), "kare": c["kare"], **lay[i]})
    first = Path(st["klipler"][0]["yol"]).name if st["klipler"] else Path(rel).name
    return {"kaynak": rel, "ad": first if len(st["klipler"]) <= 1 else f"{first} + {len(st['klipler']) - 1} klip",
            "durum": st, "klipler": klipler, "ozet": editor.summary(st), "cikis_suresi": round(total, 2),
            "gecmis": {"geri": len(d["geri"]), "ileri": len(d["ileri"]),
                       "son": [{"etiket": h["etiket"], "zaman": h["zaman"]} for h in reversed(d["geri"][-8:])]},
            "muzikler": [{"ad": f.name, "yol": _rel(f)} for f in config.list_media("muzik")]
            + [{"ad": "🎼 " + m["ad"], "yol": m["anahtar"], "kutuphane": True} for m in muzik.catalog()]}


@app.get("/api/edit")
def edit_get():
    rel = _edit_key(request.args["yol"])
    try:
        if config.load_settings().get("son_proje") != rel:
            config.save_settings({"son_proje": rel})         # otomatik kurtarma: en son açılan proje
    except OSError:
        pass
    return jsonify(_edit_payload(rel))


@app.post("/api/edit/save")
def edit_save():
    b = request.json
    rel = _edit_key(b["yol"])
    new = _fix_state(editor.normalize(b["durum"]))
    if b.get("kaydir", True):
        new = _remap(editor.load(rel)["durum"], new)[0]
    d = editor.save(rel, new, b.get("etiket") or "Elle ayar")
    return jsonify(_edit_payload(rel, d))


def _remap(old, new):
    """Klipler değiştiyse, bu işlemin dokunmadığı yazı/sansür/efekt/çıkartma/ses efektlerini karelerine taşır."""
    try:
        return editor.remap_overlays(editor.normalize(old), new, _dur_of)
    except Exception:
        traceback.print_exc()
        return new, 0


@app.post("/api/edit/remove")
def edit_remove():
    b = request.json
    rel = _edit_key(b["yol"])
    d = editor.load(rel)
    label = next((x["metin"] for x in editor.summary(d["durum"]) if x["anahtar"] == b["anahtar"]), b["anahtar"])
    d = editor.save(rel, editor.reset_key(d["durum"], b["anahtar"]), f"Kaldırıldı: {label}")
    return jsonify(_edit_payload(rel, d))


@app.post("/api/edit/undo")
def edit_undo():
    b = request.json
    rel = _edit_key(b["yol"])
    d, label = editor.undo(rel, bool(b.get("ileri")))
    return jsonify({**_edit_payload(rel, d), "etiket": label})


def _persist_placement(rel, before, st):
    """Takip sırasında otomatik yerleştirilen sansür kutularını projeye yazar (bir daha aranmasın)."""
    ch = [i for i, (b, x) in enumerate(zip(before, st["sansurler"])) if b.get("oto") and not x.get("oto")]
    if not ch:
        return {}
    out = {str(i): {k: st["sansurler"][i][k] for k in ("x", "y", "w", "h")} for i in ch}
    try:
        d = editor.load(rel)["durum"]
        cur = d["sansurler"]
        ok = False
        for i in ch:
            if i < len(cur) and cur[i].get("oto") and all(cur[i].get(k) == before[i].get(k) for k in ("bas", "son", "ad")):
                cur[i].update(out[str(i)], oto=False)
                ok = True
        if ok:
            editor.save(rel, d, "Sansür kutuları nesnelere yerleştirildi")
    except Exception:
        traceback.print_exc()
    return out


def _edit_job(rel, preview, formatlar=None, kalite=None, tur=None, ad=None):
    if not media.ffmpeg_ready() and addons.STATUS.get("ffmpeg", {}).get("durum") == "indiriliyor":
        raise RuntimeError("FFmpeg daha iniyor, birkaç saniye sonra tekrar dene.")
    st = editor.load(rel)["durum"]
    if not st["klipler"]:
        raise RuntimeError("Projede hiç klip yok. Soldaki videolardan ＋ ile ekle.")
    formatlar = [f for f in (formatlar or []) if f in editor.ORANLAR]

    before = copy.deepcopy(st["sansurler"])

    def work(progress, log):
        if not formatlar or preview:
            out, total = editor.render(st, preview, progress, log, kalite=kalite)
            _persist_placement(rel, before, st)
            return {"cikti": _rel(out), "ad": out.name, "sure": round(total, 2), "onizleme": preview}
        outs = []
        n = len(formatlar)
        for k, f in enumerate(formatlar):
            def prog(p, m, k=k, f=f):
                progress((k * 100 + p) / n, f"[{k + 1}/{n} · {f}] {m}")
            out, total = editor.render(st, False, prog, log, oran=f, kalite=kalite, ad_eki=f"_{editor.ORAN_EK[f]}")
            _persist_placement(rel, before, st)
            outs.append(out)
            log(f"Kaydedildi: {out.name}")
        progress(100, f"Bitti: {len(outs)} video kaydedildi")
        return {"cikti": _rel(outs[0]), "ad": ", ".join(o.name for o in outs), "ciktilar": [_rel(o) for o in outs],
                "sure": round(total, 2), "onizleme": False}
    return start_job(tur or ("duzenle_onizleme" if preview else "duzenle"), work, ad=ad)


def _kapak_job(rel, baslik="", renk="sari", konum="alt", stk=None, oran=None):
    st = editor.load(rel)["durum"]
    if not st["klipler"]:
        raise RuntimeError("Projede hiç klip yok.")

    def work(progress, log):
        progress(20, "En iyi kare seçiliyor")
        out, t = kapak.make(st, baslik, renk, konum, stk, oran=oran)
        progress(100, f"Kapak hazır: {out.name}")
        return {"cikti": _rel(out), "ad": out.name, "kapak": True, "zaman": round(t, 2)}
    return start_job("kapak", work)


@app.post("/api/edit/kapak")
def edit_kapak():
    b = request.json
    try:
        return jsonify(_kapak_job(_edit_key(b["yol"]), (b.get("baslik") or "").strip()[:80], b.get("renk") or "sari",
                                  b.get("konum") or "alt", b.get("cikartma") or None))
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400


@app.get("/api/resim")
def image_file():
    p = _safe(request.args["yol"])
    if not p.is_file() or p.suffix.lower() not in config.IMAGE_EXT:
        abort(404)
    return send_file(p, max_age=60)


@app.post("/api/edit/sablon")
def edit_sablon():
    b = request.json
    rel, key = _edit_key(b["yol"]), b.get("sablon")
    if key not in sablonlar.SABLONLAR:
        return jsonify({"hata": "Böyle bir şablon yok"}), 400
    d = editor.load(rel)
    st = d["durum"]
    if not st["klipler"]:
        return jsonify({"hata": "Önce projeye bir video ekle"}), 400
    has_music = bool(st["muzik"]["dosya"]) and not st["muzik"]["dosya"].startswith(muzik.PREFIX)
    new = sablonlar.apply(st, key, [_dur_of(c["yol"]) for c in st["klipler"]], has_music)
    d = editor.save(rel, _fix_state(new), f"Şablon: {sablonlar.SABLONLAR[key][0]}")
    return jsonify({**_edit_payload(rel, d), "mesaj": f"{sablonlar.SABLONLAR[key][0]} şablonu uygulandı. Beğenmezsen ↶ ile geri al."})


def _state_op(fn, label):
    """Durumu değiştiren hızlı işlemler (böl, dondur, hook) için ortak gövde."""
    b = request.json
    rel = _edit_key(b["yol"])
    d = editor.load(rel)
    st = d["durum"]
    if not st["klipler"]:
        return jsonify({"hata": "Projede klip yok."}), 400
    durs = [_dur_of(c["yol"]) for c in st["klipler"]]
    try:
        new, msg = fn(st, durs, b)
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    new = _remap(st, _fix_state(editor.normalize(new)))[0]
    d = editor.save(rel, new, label)
    return jsonify({**_edit_payload(rel, d), "mesaj": msg})


@app.post("/api/edit/bol")
def edit_split():
    def fn(st, durs, b):
        new, ci = editor.split_at(st, durs, float(b.get("zaman") or 0))
        return new, f"✂ {ci + 1}. klip ikiye bölündü. Artık iki parçayı ayrı ayrı düzenleyebilirsin."
    return _state_op(fn, "Klip bölündü")


@app.post("/api/edit/dondur")
def edit_freeze():
    def fn(st, durs, b):
        sure = max(0.3, min(10.0, float(b.get("sure") or 2)))
        new, ci = editor.freeze_at(st, durs, float(b.get("zaman") or 0), sure)
        return new, f"⏸ Kare {sure:g} saniye donduruldu ({ci + 1}. klip)."
    return _state_op(fn, "Kare donduruldu")


@app.post("/api/edit/hook")
def edit_hook():
    def fn(st, durs, b):
        new, best = smart.hook(st, _dur_of, max(1.0, min(5.0, float(b.get("sure") or 2.5))))
        if not best:
            raise RuntimeError("Öne çıkan bir an bulunamadı.")
        return new, (f"🪝 En çarpıcı an ({best['ci'] + 1}. klip, {best['a']:g}–{best['b']:g} sn) videonun başına "
                     f"kondu, ardından flaş geçişle video başlıyor.")
    return _state_op(fn, "Hook: en iyi an başa")


@app.post("/api/edit/kelimeler")
def edit_words():
    rel = _edit_key(request.json["yol"])
    st = editor.load(rel)["durum"]
    if not st["klipler"]:
        return jsonify({"hata": "Projede klip yok."}), 400

    def work(progress, log):
        progress(10, "Konuşma yazıya dökülüyor...")
        ws = editor.caption_words(st, editor.clip_infos(st), log, overrides=False)
        kw = st["altyazi"]["kelimeler"]
        vis = [w for w in editor.caption_words(st, editor.clip_infos(st), log)]
        sat = []
        for ch in captions.chunk([{"w": w["w"], "bas": w["bas"], "son": w["son"], "k": w["k"]} for w in vis],
                                 st["altyazi"]["mod"]):
            k0 = ch["kelimeler"][0]["k"]
            o = st["altyazi"]["satirlar"].get(k0, {})
            sat.append({"k": k0, "bas": ch["bas"], "son": ch["son"], "metin": ch["metin"],
                        "anahtarlar": [w["k"] for w in ch["kelimeler"]], "giris": o.get("giris"), "cikis": o.get("cikis")})
        return {"kelimeler": [{"w": w["w"], "bas": w["bas"], "son": w["son"], "k": w["k"],
                               "yeni": kw.get(w["k"])} for w in ws], "satirlar": sat, "altyazi_kelimeler": True}
    return jsonify(start_job("kelimeler", work))


@app.route("/api/pano", methods=["GET", "POST"])
def clipboard():
    from studio import pano
    try:
        if request.method == "POST":
            pano.write(str((request.json or {}).get("metin", ""))[:200000])
            return jsonify({"ok": True})
        return jsonify({"metin": pano.read()})
    except Exception as e:
        return jsonify({"hata": f"Panoya erişilemedi: {e}"}), 500


@app.post("/api/edit/sansur_iz")
def edit_censor_track():
    rel = _edit_key(request.json["yol"])
    st = editor.load(rel)["durum"]
    if not st["klipler"] or not any(x["takip"] for x in st["sansurler"]):
        return jsonify({"hata": "Takip edilen sansür kutusu yok."}), 400

    before = copy.deepcopy(st["sansurler"])

    def work(progress, log):
        from studio import sansur_iz
        progress(10, "Sansür kutuları nesneyi buluyor ve takip ediyor...")
        iz = {str(i): p for i, p in sansur_iz.tracks(st, editor.clip_infos(st), log).items()}
        return {"iz": iz, "kutular": _persist_placement(rel, before, st), "yerlesim": st.get("_yerlesim", ""),
                "sansur_iz": True}
    return jsonify(start_job("sansur_iz", work))


@app.post("/api/edit/nesne_iz")
def edit_overlay_track():
    """Canlı önizleme için: nesneye yapışık yazı / emoji / logoların takip yolları."""
    rel = _edit_key(request.json["yol"])
    st = editor.load(rel)["durum"]
    if not st["klipler"]:
        return jsonify({"hata": "Projede klip yok."}), 400

    def work(progress, log):
        from studio import sansur_iz
        progress(10, "Nesne takip ediliyor...")
        return {"iz2": sansur_iz.overlay_tracks(st, editor.clip_infos(st), log), "nesne_iz": True}
    return jsonify(start_job("nesne_iz", work))


@app.post("/api/edit/srt")
def edit_srt():
    rel = _edit_key(request.json["yol"])
    st = editor.load(rel)["durum"]
    if not st["klipler"]:
        return jsonify({"hata": "Projede klip yok."}), 400
    return jsonify(_srt_job(st))


def _srt_job(st):
    def work(progress, log):
        progress(10, "Konuşma yazıya dökülüyor...")
        out, n = editor.write_srt(st, log)
        return {"cikti": _rel(out), "ad": out.name, "srt": True, "satir": n}
    return start_job("srt", work)


KUYRUK = []


@app.post("/api/edit/kuyruk")
def queue_add():
    b = request.json
    rel = _edit_key(b["yol"])
    d = editor.load(rel)
    st = d["durum"]
    if not st["klipler"]:
        return jsonify({"hata": "Projede klip yok."}), 400
    name = b.get("ad") or _edit_payload(rel, d)["ad"]
    fm = [f for f in (b.get("formatlar") or []) if f in editor.ORANLAR]
    try:
        job = _edit_job(rel, False, fm or None, b.get("kalite") or st["cikis"]["kalite"], tur="kuyruk",
                        ad=name + (f" · {', '.join(fm)}" if fm else ""))
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    KUYRUK.append(job["id"])
    del KUYRUK[:-30]
    return jsonify({"is": job, "kuyruk": _queue()})


def _queue():
    out = []
    for jid in KUYRUK:
        j = JOBS.get(jid)
        if j:
            out.append({k: j[k] for k in ("id", "ad", "durum", "yuzde", "mesaj", "sonuc", "hata", "basladi")})
    return out


@app.get("/api/kuyruk")
def queue_list():
    return jsonify({"kuyruk": _queue()})


@app.post("/api/kuyruk/iptal")
def queue_cancel():
    jid = request.json.get("id")
    j = JOBS.get(jid)
    if j and j["durum"] == "bekliyor":
        j["iptal"] = True
        j["durum"], j["mesaj"] = "iptal", "İptal edildi"
    elif jid in KUYRUK and j and j["durum"] in ("bitti", "hata", "iptal"):
        KUYRUK.remove(jid)
    return jsonify({"kuyruk": _queue()})


@app.post("/api/isler/durdur")
def jobs_stop():
    """Ayarlar › Tüm işlemleri durdur: sıradakiler iptal, çalışanlar kesilir."""
    n = 0
    for j in list(JOBS.values()):
        if j["durum"] in ("bekliyor", "calisiyor"):
            j["iptal"] = True
            n += 1
            if j["durum"] == "bekliyor":
                j["durum"], j["mesaj"] = "iptal", "Durduruldu"
    media.kill_all()
    geri = []
    for j in sorted(JOBS.values(), key=lambda j: -j["basladi"]):
        k = j.get("komut")
        if not (k and j.get("iptal")) or j["durum"] == "bitti":
            continue
        j.pop("komut", None)
        try:
            g = editor.load(k["rel"])["geri"]
            if g and g[-1]["zaman"] == k["zaman"]:     # komuttan sonra başka değişiklik yapılmadıysa
                editor.undo(k["rel"])
                geri.append(k["metin"])
        except Exception:
            traceback.print_exc()
    return jsonify({"durdurulan": n, "geri_alinan": geri, "kuyruk": _queue()})


@app.post("/api/donanim/denetle")
def hw_check():
    donanim.detect(force=True)
    return jsonify(donanim.info())


@app.post("/api/edit/render")
def edit_render():
    b = request.json
    try:
        return jsonify(_edit_job(_edit_key(b["yol"]), bool(b.get("onizleme")), b.get("formatlar"), b.get("kalite")))
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400


@app.post("/api/edit/command")
def edit_command():
    b = request.json
    rel, text = _edit_key(b["yol"]), (b.get("metin") or "").strip()
    if not text:
        return jsonify({"hata": "Boş komut"}), 400
    d = editor.load(rel)
    infos = editor.clip_infos(d["durum"])
    clip_info = [{"sira": i + 1, "yol": c["yol"], "kaynak_sure": round(inf["duration"], 2)}
                 for i, (c, inf) in enumerate(zip(d["durum"]["klipler"], infos))]
    simdi = b.get("simdi")
    simdi = float(simdi) if isinstance(simdi, (int, float)) else None
    new, reply, action, source = ai.interpret_edit(text, d["durum"], clip_info, config.list_media("muzik"),
                                                   _videos(), int(b.get("secili") or 0), _dur_of,
                                                   gorseller=_gorseller(), simdi=simdi)
    old = d["durum"]
    if action in ("geri", "ileri"):
        d, _ = editor.undo(rel, action == "ileri")
    else:
        new, kayan = _remap(old, _fix_state(editor.normalize(new)))
        if kayan:
            reply += f"\n↔ {kayan} öğe (yazı, sansür, efekt...) görüntüyle birlikte kaydırıldı."
        d = editor.save(rel, new, f"Komut: {text[:50]}")
    changed = d["durum"] != old
    job = None
    want = ("kaydet" if action in ("kaydet", "kaydet_hepsi") else
            "onizle" if action == "onizle" or (b.get("oto_onizle") and changed) else None)
    if action == "srt":
        job, want = _srt_job(d["durum"]), None
    if action == "kuyruk":
        try:
            job = _edit_job(rel, False, None, None, tur="kuyruk", ad=_edit_payload(rel, d)["ad"])
            KUYRUK.append(job["id"])
        except RuntimeError as e:
            reply += f"\n⚠️ {e}"
        want = None
    if action == "kapak":
        import re as _re
        q = _re.search(r"[\"“”'‘’«](.+?)[\"“”'‘’»]", text)
        try:
            job = _kapak_job(rel, q.group(1) if q else "")
        except RuntimeError as e:
            reply += f"\n⚠️ {e}"
        want = None
    if want:
        try:
            job = _edit_job(rel, want == "onizle", ["9:16", "16:9", "1:1"] if action == "kaydet_hepsi" else None)
        except RuntimeError as e:
            reply += f"\n⚠️ {e}"
    if job and changed and action not in ("geri", "ileri") and d["geri"]:
        # durdurulursa bu komutun değişikliği de geri alınsın (yeni komut eskisinden devam etmesin)
        job["komut"] = {"rel": rel, "zaman": d["geri"][-1]["zaman"], "metin": text[:50]}
    return jsonify({**_edit_payload(rel, d), "cevap": reply, "kaynak_ai": source, "is": job})


# ---------------------------------------------------------------- öneriler (hiçbiri onaysız uygulanmaz)
def _proj(b):
    rel = _edit_key(b["yol"])
    st = editor.load(rel)["durum"]
    if not st["klipler"]:
        raise RuntimeError("Projede klip yok.")
    return rel, st


def _apply_save(rel, old, new, label, msg, extra=None):
    new = _remap(old, _fix_state(editor.normalize(new)))[0]
    d = editor.save(rel, new, label)
    return jsonify({**_edit_payload(rel, d), "mesaj": msg, **(extra or {})})


@app.post("/api/edit/sessizlik")
def edit_silence():
    b = request.json
    try:
        rel, st = _proj(b)
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    esik, mn, nefes = float(b.get("esik", 0.5)), float(b.get("min_sure", 0.45)), float(b.get("nefes", 0.15))

    def work(progress, log):
        progress(10, "Sessiz yerler aranıyor (hiçbir şey silinmeyecek)...")
        ons = oneriler.sessizlik(st, _dur_of, esik, max(0.2, min(3.0, mn)), max(0.0, min(0.6, nefes)))
        return {"sessizlik": ons, "toplam": round(sum(x["sure"] for x in ons), 1)}
    return jsonify(start_job("sessizlik", work))


@app.post("/api/edit/sessizlik_uygula")
def edit_silence_apply():
    b = request.json
    try:
        rel, st = _proj(b)
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    new, n, kaz = oneriler.sessizlik_uygula(st, b.get("secilen") or [])
    if not n:
        return jsonify({"hata": "Hiç sessizlik seçilmedi."}), 400
    return _apply_save(rel, st, new, f"Sessizlik kesildi ({n})",
                       f"✂ Onayladığın {n} sessiz yer kesildi ({kaz} sn kısaldı). Beğenmezsen ↶ ile geri al.")


@app.post("/api/edit/ritim")
def edit_beats():
    b = request.json
    try:
        rel, st = _proj(b)
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400

    def work(progress, log):
        progress(10, "Müzik ritmi, drop'lar ve sahne değişimleri inceleniyor (video değişmeyecek)...")
        return {"ritim": oneriler.ritim(st, _dur_of)}
    return jsonify(start_job("ritim", work))


@app.post("/api/edit/ritim_uygula")
def edit_beats_apply():
    b = request.json
    try:
        rel, st = _proj(b)
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    sec = b.get("secilen") or []
    if not sec:
        return jsonify({"hata": "Hiç öneri seçilmedi."}), 400
    new, done = oneriler.ritim_uygula(st, _dur_of, sec)
    return _apply_save(rel, st, new, "Müzik ritmi eşlendi", "🎵 " + ("; ".join(done) or "Değişiklik yok") + ".")


@app.route("/api/ruzo/ayar", methods=["GET", "POST"])
def ruzo_settings():
    if request.method == "POST":
        return jsonify(oneriler.ruzo_ayar(request.json or {}))
    return jsonify(oneriler.ruzo_ayar())


@app.post("/api/edit/ruzo_analiz")
def edit_ruzo():
    b = request.json
    try:
        rel, st = _proj(b)
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400

    def work(progress, log):
        progress(10, "Rüzo: video inceleniyor, öneriler hazırlanıyor (hiçbir şey uygulanmayacak)...")
        r = oneriler.ruzo_analiz(st, _dur_of, b.get("ayar"))
        progress(100, "Öneriler hazır: incele, istemediklerini kaldır, EDIT'e bas")
        return {"ruzo": r}
    return jsonify(start_job("ruzo", work))


@app.post("/api/edit/ruzo_uygula")
def edit_ruzo_apply():
    b = request.json
    try:
        rel, st = _proj(b)
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    sec = b.get("secilen") or []
    if not sec:
        return jsonify({"hata": "Hiç öneri seçilmedi."}), 400
    new, done, kap = oneriler.ruzo_uygula(st, _dur_of, sec)
    new = _fix_state(editor.normalize(new))
    d = editor.save(rel, new, "RÜZO SPECIAL")
    job = None
    if kap:
        try:
            job = _kapak_job(rel, kap["baslik"], kap["renk"], "alt", None, oran="9:16")
            done.append("Reels kapağı hazırlanıyor")
        except RuntimeError:
            pass
    return jsonify({**_edit_payload(rel, d), "is": job,
                    "mesaj": "✨ RÜZO uygulandı: " + "; ".join(done) + ". Şimdi izle, istemediğini zaman çizelgesinden tek tek sil."})


@app.get("/api/profiller")
def export_profiles():
    return jsonify({"profiller": [{"anahtar": k, **v} for k, v in editor.PROFILLER.items()]})


@app.post("/api/edit/coklu")
def edit_multi_export():
    """Birden çok platform için aynı anda kaydet: her çıktının oranı, FPS'i ve bit hızı ayrı."""
    b = request.json
    try:
        rel, st = _proj(b)
    except RuntimeError as e:
        return jsonify({"hata": str(e)}), 400
    items = []
    for x in (b.get("ciktilar") or [])[:8]:
        p = editor.PROFILLER.get(x.get("profil"))
        if not p:
            continue
        oran = x.get("oran") if x.get("oran") in editor.ORANLAR else p["oran"]
        fps = int(x.get("fps") or p["fps"])
        items.append({"profil": x["profil"], "ad": p["ad"], "oran": oran,
                      "fps": fps if fps in (24, 25, 30, 50, 60) else p["fps"],
                      "bitrate": int(max(1000, min(80000, float(x.get("bitrate") or p["bitrate"])))),
                      "ses_kbps": int(x.get("ses_kbps") or 192) if int(x.get("ses_kbps") or 192) in (128, 192, 256, 320) else 192})
    if not items:
        return jsonify({"hata": "En az bir platform seç."}), 400
    kalite = b.get("kalite") if b.get("kalite") in editor.KALITELER else "yuksek"

    def work(progress, log):
        outs, n = [], len(items)
        total = 0
        for k, it in enumerate(items):
            s2 = copy.deepcopy(st)
            s2["cikis"].update(fps=it["fps"], bitrate=it["bitrate"], ses_kbps=it["ses_kbps"])

            def prog(p, m, k=k, it=it):
                progress((k * 100 + p) / n, f"[{k + 1}/{n} · {it['ad']}] {m}")
            out, total = editor.render(s2, False, prog, log, oran=it["oran"], kalite=kalite, ad_eki=f"_{it['profil']}")
            outs.append(out)
            log(f"Kaydedildi: {out.name}")
        progress(100, f"Bitti: {len(outs)} platform için kaydedildi")
        return {"cikti": _rel(outs[0]), "ad": ", ".join(o.name for o in outs), "ciktilar": [_rel(o) for o in outs],
                "sure": round(total, 2), "onizleme": False}
    return jsonify(start_job("coklu", work, ad=" + ".join(i["ad"] for i in items)))


@app.post("/api/baglanti")
def import_link():
    from studio import baglanti
    url = (request.json or {}).get("url", "").strip()

    def work(progress, log):
        out = baglanti.indir(url, progress, log)
        return {"indirilen": _rel(out), "ad": out.name, "baglanti": True}
    return jsonify(start_job("baglanti", work))


@app.get("/api/sorun")
def problem_report():
    """Ayarlar › Sorun bildir: sürüm, sistem ve son kayıtlar (kişisel dosya içeriği yok)."""
    import platform as _pf
    lines = [f"Gorildev Edit {updater.SURUM}", f"Sistem: {_pf.platform()} · Python {_pf.python_version()}",
             f"FFmpeg: {'hazır' if media.ffmpeg_ready() else 'yok'} · Ekran kartı: {donanim.mode()}",
             f"Altyazı motoru: {addons.STATUS.get('altyazi', {}).get('durum', '-')}",
             f"Zaman: {time.strftime('%Y-%m-%d %H:%M:%S')}", "", "— Son işler —"]
    for j in sorted(JOBS.values(), key=lambda j: -j["basladi"])[:12]:
        lines.append(f"[{time.strftime('%H:%M:%S', time.localtime(j['basladi']))}] {j['tur']} · {j['durum']} · {j['mesaj']}")
        if j.get("hata"):
            lines.append("   HATA: " + j["hata"].replace("\n", "\n   ")[-1200:])
        lines += ["   " + x for x in j["log"][-6:]]
    lines += ["", "— Kayıt (son satırlar) —"] + list(_LOGBUF)[-150:]
    txt = "\n".join(lines)
    home = str(Path.home())
    return jsonify({"metin": txt.replace(home, "~")})


@app.get("/api/son_calisma")
def last_work():
    """Açılışta 'son çalışmanı geri yükle' için: en son açık olan proje ve uygulama düzgün kapanmış mı."""
    rel = config.load_settings().get("son_proje")
    if not rel or not editor._path(rel).exists():
        return jsonify({"var": False})
    try:
        d = editor.load(rel)
        p = _edit_payload(rel, d)
    except Exception:
        return jsonify({"var": False})
    if not d["durum"]["klipler"]:
        return jsonify({"var": False})
    return jsonify({"var": True, "yol": rel, "ad": p["ad"], "sure": p["cikis_suresi"],
                    "zaman": editor._path(rel).stat().st_mtime, "beklenmedik": bool(_PREV_SESSION.get("acik"))})


# ---------------------------------------------------------------- ses efektleri
@app.get("/api/sfx")
def sfx_list():
    return jsonify({"yerlesik": sfx.catalog(),
                    "kullanici": [{"ad": f.stem, "yol": _rel(f)} for f in config.list_media("sfx")],
                    "gecisler": editor.GECIS_AD, "efektler": editor.EFEKT_AD, "animasyonlar": editor.ANIM_AD,
                    "ses_efektleri": editor.SES_EFEKT_AD, "hareketler": editor.HAREKET_AD, "konumlar": editor.KONUM_AD,
                    "rampalar": editor.RAMPA_AD, "yazi_konumlari": editor.YAZI_KONUM_AD,
                    "altyazi_stilleri": editor.ALTYAZI_STIL_AD, "muzik": muzik.catalog(), "cikartmalar": cikartma.catalog(),
                    "sablonlar": sablonlar.catalog(), "lutler": lut.catalog(), "dolgular": editor.DOLGU_AD,
                    "sansur_tipleri": editor.SANSUR_AD, "yazi_stilleri": editor.YAZI_STIL_AD,
                    "fontlar": {k: v[0] for k, v in editor.FONTLAR.items()}, "yazi_hazir": editor.YAZI_HAZIR,
                    "cikis_animasyonlari": editor.CIKIS_AD, "altyazi_animasyonlari": editor.ALTYAZI_ANIM_AD,
                    "altyazi_modlari": {"kelime": "Kelime kelime", "grup": "2-3 kelime", "cumle": "Cümle",
                                        "birikerek": "Kelime kelime birikerek"},
                    "profiller": editor.PROFILLER})


@app.get("/api/cikartma")
def sticker_png():
    ad = request.args.get("ad", "")
    if ad not in cikartma.CIKARTMALAR:
        abort(404)
    px = int(request.args.get("px", 96))
    return send_file(cikartma.png(ad, max(24, min(400, px)), request.args.get("metin", "")[:40]),
                     mimetype="image/png", max_age=86400)


@app.get("/api/muzik/dinle")
def music_play():
    p = muzik.resolve(request.args.get("ad", ""))
    if not p or not str(request.args.get("ad", "")).startswith(muzik.PREFIX):
        abort(404)
    return send_file(p, mimetype="audio/wav", conditional=True, max_age=86400)


@app.get("/api/sfx/dinle")
def sfx_play():
    ad = request.args.get("ad", "")
    if ad in sfx.EFEKTLER:
        return send_file(sfx.builtin_path(ad), mimetype="audio/wav", max_age=86400)
    p = _safe(ad)
    if not p.is_file():
        abort(404)
    return send_file(p, conditional=True)


# ---------------------------------------------------------------- projeler
@app.get("/api/projects")
def projects_list():
    return jsonify({"projeler": editor.list_projects()})


@app.post("/api/projects/save")
def projects_save():
    b = request.json
    rel = _edit_key(b["yol"])
    name = (b.get("ad") or "").strip()
    if not name:
        return jsonify({"hata": "Proje adı boş"}), 400
    editor.save_project(name, editor.load(rel)["durum"])
    return jsonify({"projeler": editor.list_projects(), "mesaj": f"'{name}' projesi kaydedildi"})


@app.post("/api/projects/open")
def projects_open():
    b = request.json
    try:
        name, st = editor.load_project(b["dosya"])
    except (OSError, ValueError, KeyError):
        return jsonify({"hata": "Proje açılamadı"}), 404
    st = _fix_state(st)
    if not st["klipler"]:
        return jsonify({"hata": "Bu projedeki videolar artık klasörde yok."}), 400
    rel = st["klipler"][0]["yol"]
    d = editor.save(rel, st, f"Proje açıldı: {name}")
    return jsonify({**_edit_payload(rel, d), "mesaj": f"'{name}' açıldı"})


@app.post("/api/projects/delete")
def projects_delete():
    editor.delete_project(request.json["dosya"])
    return jsonify({"projeler": editor.list_projects()})


# ---------------------------------------------------------------- güncelleme
@app.get("/api/update")
def update_check():
    if request.args.get("zorla"):
        updater.check(force=True)
    return jsonify(updater.info())


@app.post("/api/update/apply")
def update_apply():
    if not updater.enabled():
        return jsonify({"hata": "Güncelleme bu kurulumda kapalı."}), 400
    port = request.host.rsplit(":", 1)[-1]

    def work(progress, log):
        res = updater.apply(progress, log)
        updater.restart(int(port) if port.isdigit() else 7860, delay=1.5)
        return res
    return jsonify(start_job("guncelleme", work))


@app.post("/api/update/page")
def update_page():
    url = updater.STATUS.get("sayfa") or (f"https://github.com/{updater.repo()}/releases/latest" if updater.repo() else "")
    if url.startswith("https://github.com/"):
        webbrowser.open(url)
        return jsonify({"tamam": True})
    return jsonify({"hata": "İndirme sayfası bilinmiyor."}), 400



@app.get("/api/job/<jid>")
def job(jid):
    j = JOBS.get(jid)
    if not j:
        abort(404)
    return jsonify(j)


# ---------------------------------------------------------------- başlat
def _start_server(preferred):
    """Sunucuyu ana iş parçacığında bağlar (port hatası burada yakalanır), sonra arka planda çalıştırır."""
    from werkzeug.serving import make_server
    last, srv = None, None
    if os.environ.get("GORILDEV_YENIDEN"):   # güncelleme sonrası: eski süreç portu bırakana kadar aynı portu dene
        for _ in range(60):
            try:
                srv = make_server("127.0.0.1", preferred, app, threaded=True)
                break
            except (OSError, SystemExit) as e:
                last = e
                time.sleep(0.25)
    for port in ([] if srv else [preferred] + list(range(preferred + 1, preferred + 40)) + [0]):
        try:
            srv = make_server("127.0.0.1", port, app, threaded=True)
            break
        except (OSError, SystemExit) as e:   # dolu ya da Windows tarafından ayrılmış port
            last = e
    if srv is None:
        raise RuntimeError(f"Yerel sunucu başlatılamadı: {last}")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_port
    for _ in range(50):                      # gerçekten cevap veriyor mu?
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return port
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"Yerel sunucu {port} portunda cevap vermiyor (güvenlik duvarı/antivirüs engelliyor olabilir).")


def _fatal(msg):
    print("HATA:", msg)
    log = config.DATA / "gorildev_edit.log"
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"{msg}\n\nAyrıntılar: {log}", "Gorildev Edit açılamadı", 0x10)
        except Exception:
            pass


ICON_ICO = Path(__file__).resolve().parent / "studio" / "goril.ico"
ICON_PNG = Path(__file__).resolve().parent / "web" / "goril.png"


def _win_icon_prep():
    """Windows: görev çubuğunda Python simgesi yerine 🦍 görünsün; eski kurulumların masaüstü kısayolu simgesini güncelle."""
    if os.name != "nt" or not ICON_ICO.exists():
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Gorildev.Edit")
    except Exception:
        pass
    try:                                          # kurulum: <INSTDIR>/pkgs/app.py, kısayollar <INSTDIR>/icon.ico'yu gösterir
        inst = Path(__file__).resolve().parent.parent / "icon.ico"
        if inst.exists() and inst.read_bytes() != ICON_ICO.read_bytes():
            inst.write_bytes(ICON_ICO.read_bytes())
            import ctypes
            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)   # SHCNE_ASSOCCHANGED: simge önbelleğini tazele
            print("Uygulama simgesi 🦍 olarak güncellendi.")
    except Exception as e:
        print("Kısayol simgesi güncellenemedi:", e)


def _win_icon_set():
    """Pencere + görev çubuğu simgesi (Windows). Arka planda, salt Win32 çağrılarıyla: pencereyi asla bekletmez."""
    if os.name != "nt" or not ICON_ICO.exists():
        return

    def work():
        try:
            import ctypes
            u = ctypes.windll.user32
            u.FindWindowW.restype = ctypes.c_void_p
            u.LoadImageW.restype = ctypes.c_void_p
            u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
            for _ in range(60):
                h = u.FindWindowW(None, "Gorildev Edit")
                if h:
                    for kind, px in ((0, 16), (1, 32)):          # ICON_SMALL, ICON_BIG
                        ic = u.LoadImageW(None, str(ICON_ICO), 1, px, px, 0x10)   # IMAGE_ICON, LR_LOADFROMFILE
                        if ic:
                            u.PostMessageW(h, 0x80, kind, ic)    # WM_SETICON (beklemesiz)
                    return
                time.sleep(0.5)
        except Exception as e:
            print("Pencere simgesi ayarlanamadı:", e)
    threading.Thread(target=work, daemon=True).start()


def main():
    if sys.stdout is None or "pythonw" in Path(sys.executable).name.lower():
        log = open(config.DATA / "gorildev_edit.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    sys.stdout, sys.stderr = _Tee(sys.stdout), _Tee(sys.stderr)
    _session_flag(True)                                 # düzgün kapanınca False olur; olmazsa açılışta kurtarma önerilir
    atexit.register(_session_flag, False)
    print(f"--- Gorildev Edit başlıyor {time.strftime('%Y-%m-%d %H:%M:%S')} ---")
    try:
        if not media.ffmpeg_ready():
            if addons.available("ffmpeg"):
                addons.ensure_background("ffmpeg")   # ilk açılış: FFmpeg arka planda iner
            else:
                print("UYARI: FFmpeg bulunamadı.")
        port = _start_server(int(os.environ.get("GORILDEV_PORT") or os.environ.get("EDIT_STUDIO_PORT") or "7860"))
    except Exception as e:
        traceback.print_exc()
        if os.environ.get("GORILDEV_KOD"):
            raise     # güncellenmiş kod açılamadı: başlatıcı kurulumla gelen sürüme döner
        _fatal(str(e))
        return
    print(f"Sürüm {updater.SURUM}" + (f" (güncellenmiş kod: {os.environ['GORILDEV_KOD']})" if os.environ.get("GORILDEV_KOD") else ""))
    if os.environ.get("GORILDEV_GERI_DONULDU"):
        print(f"UYARI: {os.environ['GORILDEV_GERI_DONULDU']} sürümü açılamadı, önceki çalışan sürüme ({updater.SURUM}) dönüldü.")
    if updater.enabled():
        updater.check_background()
    url = f"http://127.0.0.1:{port}"
    print("Sunucu hazır:", url)
    if "--tarayici" not in sys.argv and "--sunucu" not in sys.argv:
        try:
            import webview
            win = dict(width=1520, height=940, min_size=(1150, 720), background_color="#0f1115")
            _win_icon_prep()
            try:                                  # metin seçilebilsin (kopyala / yapıştır)
                webview.create_window("Gorildev Edit", url, text_select=True, **win)
            except TypeError:                     # çok eski pywebview
                webview.create_window("Gorildev Edit", url, **win)
            _win_icon_set()
            webview.start()
            return
        except Exception as e:
            print("Uygulama penceresi açılamadı, tarayıcıda açılıyor:", e)
    if "--sunucu" not in sys.argv and not os.environ.get("GORILDEV_YENIDEN"):
        webbrowser.open(url)
    print(f"Gorildev Edit çalışıyor: {url}  (kapatmak için Ctrl+C)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

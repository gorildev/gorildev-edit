"""Edit stili (şablon) tanımı. Sabit ve değişken stil aynı şemayı kullanır."""
import copy
import json
from pathlib import Path
import re
import time

from .config import STYLES_DIR, REFS

TRANSITIONS = ["kesme", "fade", "flash", "zoom", "kaydirma", "glitch", "karartma", "karisik"]
COLOR_PRESETS = ["yok", "sinematik", "sicak", "soguk", "siyah_beyaz", "vintage", "canli", "soluk"]
ASPECTS = ["9:16", "16:9", "1:1", "4:5", "orijinal"]
SELECTIONS = ["hareket", "sirali", "rastgele"]
TEXT_POS = ["ust", "orta", "alt"]
CAPTION_MODES = ["kelime", "grup", "cumle"]
CAPTION_LANGS = ["tr", "en", "otomatik"]

DEFAULT_STYLE = {
    "ad": "Yeni stil",
    "aciklama": "",
    "en_boy": "9:16",
    "fps": 30,
    "hedef_sure": 15.0,          # saniye, 0 = otomatik
    "klip_min": 0.6,             # saniye
    "klip_max": 1.8,
    "ritme_kes": True,           # müzik varsa kesimleri vuruşlara oturt
    "vurus_basina_kesim": 2,
    "klip_secimi": "hareket",
    "hiz": 1.0,
    "agir_cekim": False,         # bazı klipleri yavaşlat
    "gecis": "flash",
    "gecis_suresi": 0.2,
    "renk": {
        "hazir": "yok",
        "parlaklik": 0.0,        # -0.3 .. 0.3
        "kontrast": 1.0,         # 0.5 .. 2
        "doygunluk": 1.0,        # 0 .. 2.5
        "sicaklik": 6500,        # 2000 (sıcak) .. 12000 (soğuk)
        "vinyet": False,
    },
    "efektler": {
        "zoom_vurus": True,      # kesimlerde içeri zoom darbesi
        "titreme": False,        # kamera sarsıntısı
        "rgb_kayma": False,      # kromatik ayrışma / glitch
        "parlama": False,        # glow
        "film_grenli": False,
        "sinema_seridi": False,  # üst/alt siyah bant
    },
    "yazi": {
        "aktif": False,
        "metin": "",
        "konum": "alt",
        "boyut": 64,
        "renk": "white",
    },
    "altyazi": {
        "aktif": False,
        "mod": "grup",           # kelime: tek tek, grup: 3 kelime + vurgu, cumle: satır satır
        "konum": "alt",
        "boyut": 78,
        "renk": "white",
        "vurgu": "yellow",
        "buyuk_harf": True,
        "dil": "tr",
    },
    "ses": {
        "orijinal_ses": True,
        "orijinal_seviye": 0.6,
        "muzik_seviye": 1.0,
        "sonda_kis": True,
    },
}

PRESET_SABIT = {**copy.deepcopy(DEFAULT_STYLE), "ad": "Sabit stil",
                "aciklama": "Her seferinde birebir aynı uygulanan şablon."}
PRESET_DEGISKEN = {**copy.deepcopy(DEFAULT_STYLE), "ad": "Değişken stil", "gecis": "karisik",
                   "aciklama": "Her editte geçiş, efekt ve kesim noktaları değişir; komutlarla yönlendirilir."}


def deep_merge(base, patch):
    out = copy.deepcopy(base)
    for k, v in (patch or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        elif k in out or k in ("ad", "aciklama"):
            out[k] = v
    return out


def _clamp(v, lo, hi, default):
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return default


def normalize(style):
    s = deep_merge(DEFAULT_STYLE, style)
    d = DEFAULT_STYLE
    s["fps"] = int(_clamp(s["fps"], 12, 60, 30))
    s["hedef_sure"] = _clamp(s["hedef_sure"], 0, 600, 15)
    s["klip_min"] = _clamp(s["klip_min"], 0.15, 20, 0.6)
    s["klip_max"] = max(s["klip_min"], _clamp(s["klip_max"], 0.2, 30, 1.8))
    s["vurus_basina_kesim"] = int(_clamp(s["vurus_basina_kesim"], 1, 16, 2))
    s["hiz"] = _clamp(s["hiz"], 0.25, 4, 1)
    s["gecis_suresi"] = _clamp(s["gecis_suresi"], 0.05, 1.5, 0.2)
    for key, allowed in (("gecis", TRANSITIONS), ("en_boy", ASPECTS), ("klip_secimi", SELECTIONS)):
        if s[key] not in allowed:
            s[key] = d[key]
    r = s["renk"]
    if r["hazir"] not in COLOR_PRESETS:
        r["hazir"] = "yok"
    r["parlaklik"] = _clamp(r["parlaklik"], -0.4, 0.4, 0)
    r["kontrast"] = _clamp(r["kontrast"], 0.4, 2.5, 1)
    r["doygunluk"] = _clamp(r["doygunluk"], 0, 3, 1)
    r["sicaklik"] = int(_clamp(r["sicaklik"], 1500, 15000, 6500))
    c = s["altyazi"]
    c["aktif"], c["buyuk_harf"] = bool(c["aktif"]), bool(c["buyuk_harf"])
    if c["mod"] not in CAPTION_MODES:
        c["mod"] = "grup"
    if c["konum"] not in TEXT_POS:
        c["konum"] = "alt"
    if c["dil"] not in CAPTION_LANGS:
        c["dil"] = "tr"
    c["boyut"] = int(_clamp(c["boyut"], 24, 200, 78))
    if s["yazi"]["konum"] not in TEXT_POS:
        s["yazi"]["konum"] = "alt"
    s["yazi"]["boyut"] = int(_clamp(s["yazi"]["boyut"], 16, 200, 64))
    a = s["ses"]
    a["orijinal_seviye"] = _clamp(a["orijinal_seviye"], 0, 2, 0.6)
    a["muzik_seviye"] = _clamp(a["muzik_seviye"], 0, 2, 1)
    for k in ("ritme_kes", "agir_cekim"):
        s[k] = bool(s[k])
    for grp in ("efektler",):
        for k in s[grp]:
            s[grp][k] = bool(s[grp][k])
    r["vinyet"] = bool(r["vinyet"])
    return s


def json_schema():
    """Claude yapılandırılmış çıktı için stil şeması (strict)."""
    def node(v, key=None):
        enums = {"gecis": TRANSITIONS, "hazir": COLOR_PRESETS, "en_boy": ASPECTS,
                 "klip_secimi": SELECTIONS, "konum": TEXT_POS, "mod": CAPTION_MODES, "dil": CAPTION_LANGS}
        if isinstance(v, dict):
            return {"type": "object", "properties": {k: node(x, k) for k, x in v.items()},
                    "required": list(v.keys()), "additionalProperties": False}
        if isinstance(v, bool):
            return {"type": "boolean"}
        if isinstance(v, int) and key in ("fps", "vurus_basina_kesim", "sicaklik", "boyut"):  # noqa
            return {"type": "integer"}
        if isinstance(v, (int, float)):
            return {"type": "number"}
        if key in enums:
            return {"type": "string", "enum": enums[key]}
        return {"type": "string"}
    return node(DEFAULT_STYLE)


# ------------------------------------------------------------------ stil dosyaları
# stiller/<id>.json        -> {"stil", "kilitli", "tur", "ref_klasor"}
# stiller/<id>.gecmis.json -> {"geri": [...], "ileri": [...]}
# stiller/<id>.plan.json   -> son kurgu planı (timeline)
TYPES = ("sabit", "degisken")
HISTORY_MAX = 40


def _p(sid, ext=".json"):
    if not re.fullmatch(r"[a-z0-9_-]{1,60}", sid or ""):
        raise ValueError("Geçersiz stil kimliği")
    return STYLES_DIR / f"{sid}{ext}"


def slugify(name):
    t = name.lower().translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    t = re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:40] or "stil"
    sid, i = t, 2
    while _p(sid).exists():
        sid, i = f"{t}_{i}", i + 1
    return sid


def _folder_name(name):
    t = re.sub(r'[<>:"/\\|?*]+', "", name).strip() or "Stil"
    f, i = t, 2
    while (REFS / f).exists():
        f, i = f"{t} {i}", i + 1
    return f


def _read(sid):
    return json.loads(_p(sid).read_text(encoding="utf-8"))


def _write(sid, data):
    _p(sid).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def ensure_defaults():
    STYLES_DIR.mkdir(parents=True, exist_ok=True)
    if not any(STYLES_DIR.glob("*.json")) or not list_styles():
        create("Sabit stil", "sabit", PRESET_SABIT, sid="sabit")
        create("Değişken stil", "degisken", PRESET_DEGISKEN, sid="degisken")


def list_styles():
    out = []
    for f in sorted(STYLES_DIR.glob("*.json")):
        if f.name.count(".") > 1:
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append({"id": f.stem, "ad": d["stil"].get("ad", f.stem), "tur": d.get("tur", "degisken"),
                        "kilitli": d.get("kilitli", False), "ref_klasor": d.get("ref_klasor", ""),
                        "olusturma": d.get("olusturma", 0)})
        except Exception:
            continue
    out.sort(key=lambda x: x["olusturma"])
    return out


def create(name, tur="degisken", base=None, sid=None, copy_from=None):
    if tur not in TYPES:
        tur = "degisken"
    if copy_from:
        base = load(copy_from)["stil"]
    stil = normalize(copy.deepcopy(base or (PRESET_SABIT if tur == "sabit" else PRESET_DEGISKEN)))
    stil["ad"] = name
    sid = sid or slugify(name)
    folder = _folder_name(name)
    (REFS / folder).mkdir(parents=True, exist_ok=True)
    _write(sid, {"stil": stil, "kilitli": False, "tur": tur, "ref_klasor": folder, "olusturma": time.time()})
    return sid


def delete(sid):
    for ext in (".json", ".gecmis.json", ".plan.json"):
        _p(sid, ext).unlink(missing_ok=True)


def load(sid):
    d = _read(sid)
    folder = d.get("ref_klasor") or _folder_name(d["stil"].get("ad", sid))
    if not d.get("ref_klasor"):
        d["ref_klasor"] = folder
        _write(sid, d)
    (REFS / folder).mkdir(parents=True, exist_ok=True)
    return {"id": sid, "stil": normalize(d["stil"]), "kilitli": d.get("kilitli", False),
            "tur": d.get("tur", "degisken"), "ref_klasor": folder}


def ref_folder(sid):
    return REFS / load(sid)["ref_klasor"]


# ------------------------------------------------------------------ geçmiş
def _hist(sid):
    p = _p(sid, ".gecmis.json")
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"geri": [], "ileri": []}


def _save_hist(sid, h):
    h["geri"] = h["geri"][-HISTORY_MAX:]
    _p(sid, ".gecmis.json").write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")


def save(sid, style, locked=None, tur=None, label="Elle ayar"):
    """Stili kaydeder. Değişiklik varsa önceki hali geçmişe eklenir."""
    d = _read(sid)
    new = normalize(style)
    if locked is not None:
        d["kilitli"] = bool(locked)
    if tur in TYPES:
        d["tur"] = tur
    old = normalize(d["stil"])
    if old != new and label:
        h = _hist(sid)
        last = h["geri"][-1] if h["geri"] else None
        # art arda gelen elle ayarları tek adımda birleştir
        if not (last and label == "Elle ayar" and last["etiket"] == label and time.time() - last["zaman"] < 4):
            h["geri"].append({"zaman": time.time(), "etiket": label, "stil": old})
        else:
            last["zaman"] = time.time()
        h["ileri"] = []
        _save_hist(sid, h)
    d["stil"] = new
    _write(sid, d)
    return new


def history_info(sid):
    h = _hist(sid)
    return {"geri": len(h["geri"]), "ileri": len(h["ileri"]),
            "son": [{"etiket": x["etiket"], "zaman": x["zaman"]} for x in h["geri"][-8:]][::-1]}


def undo(sid, redo=False):
    h = _hist(sid)
    src, dst = ("ileri", "geri") if redo else ("geri", "ileri")
    if not h[src]:
        return None
    entry = h[src].pop()
    d = _read(sid)
    h[dst].append({"zaman": time.time(), "etiket": entry["etiket"], "stil": d["stil"]})
    d["stil"] = normalize(entry["stil"])
    _write(sid, d)
    _save_hist(sid, h)
    return d["stil"]


def reset(sid):
    d = _read(sid)
    base = copy.deepcopy(PRESET_SABIT if d.get("tur") == "sabit" else PRESET_DEGISKEN)
    base["ad"] = d["stil"].get("ad", base["ad"])
    return save(sid, base, label="Sıfırlama")


# ------------------------------------------------------------------ plan
def load_plan(sid):
    p = _p(sid, ".plan.json")
    if p.exists():
        try:
            plan = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
        # veri klasörü taşındıysa (ör. Edit Studio -> Gorildev Edit) yolları yeni yere çevir
        from .config import FOLDERS
        for c in plan.get("klipler", []):
            if c.get("yol") and not Path(c["yol"]).exists():
                alt = FOLDERS["ham"] / Path(c["yol"]).name
                if alt.exists():
                    c["yol"] = str(alt)
        m = plan.get("muzik")
        if m and not Path(m).exists() and (FOLDERS["muzik"] / Path(m).name).exists():
            plan["muzik"] = str(FOLDERS["muzik"] / Path(m).name)
        return plan
    return None


def save_plan(sid, plan):
    _p(sid, ".plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")

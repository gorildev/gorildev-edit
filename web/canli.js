// Gorildev Edit · Canlı önizleme
// Kaydetmeden, tarayıcıda yaklaşık önizleme: klipleri sırayla oynatır, renk/format/yazı/çıkartma/sansür/logo
// ve ilerleme çubuğunu üstüne çizer. Tam sonuç (geçişler, LUT, ses işlemleri) için "Önizle" yine render eder.
const LIVE = {on: false, t: 0, playing: false, last: 0, raf: 0, src: "", fw: 0, fh: 0, W: 1080, H: 1920, drag: null,
  iz: {}, izBusy: false, izT: null};
window.LIVE = LIVE;

const LV_POS = {sol_ust: [0.2, 0.15], ust: [0.5, 0.15], sag_ust: [0.8, 0.15], sol: [0.2, 0.5], orta: [0.5, 0.5],
  sag: [0.8, 0.5], sol_alt: [0.2, 0.8], alt: [0.5, 0.8], sag_alt: [0.8, 0.8]};
const LV_SIZES = {"9:16": [1080, 1920], "16:9": [1920, 1080], "1:1": [1080, 1080], "4:5": [1080, 1350]};
const LV_COLOR = {beyaz: "#ffffff", sari: "#FFD400", kirmizi: "#FF3030", yesil: "#22DD55", pembe: "#FF5FB0",
  turuncu: "#FF8A00", mavi: "#2E9BFF", siyah: "#000000"};
const LV_FILTER = {siyah_beyaz: "grayscale(1) contrast(1.12)", sepya: "sepia(1)", sinematik: "contrast(1.08) saturate(.9)",
  sicak: "sepia(.25) saturate(1.1)", soguk: "hue-rotate(12deg) saturate(.95)", vintage: "sepia(.35) saturate(.85)",
  canli: "saturate(1.45) contrast(1.08)", soluk: "contrast(.86) saturate(.7) brightness(1.04)",
  dram: "contrast(1.3) saturate(.75) brightness(.97)"};
const LV_LUT = {teal_orange: "contrast(1.1) saturate(1.15)", film: "contrast(1.05) sepia(.15)", mat: "contrast(.9) brightness(1.05) saturate(.85)",
  altin: "sepia(.3) saturate(1.2)", gece: "hue-rotate(-15deg) saturate(.7) brightness(.85)", canli: "saturate(1.35)",
  sb: "grayscale(1) contrast(1.2)"};
const LV_VFX = {siyah_beyaz: "grayscale(1)", negatif: "invert(1)", bulanik: "blur(6px)", film: "sepia(.45) contrast(1.1)",
  parlama: "brightness(1.25) saturate(1.2)", rgb: "saturate(1.6) hue-rotate(8deg)"};
const lvCol = c => LV_COLOR[c] || c || "#fff";
const lvClamp = (x, a, b) => Math.max(a, Math.min(b, x));
const lvMusicUrl = f => f.startsWith("kutuphane:") ? "/api/muzik/dinle?ad=" + encodeURIComponent(f) : "/api/media?yol=" + encodeURIComponent(f);

function lvEnsure() {
  if ($("#live")) return;
  const box = document.createElement("div");
  box.id = "live"; box.className = "live hidden";
  box.innerHTML = `<div class="lv-area" id="lvArea"><div class="lv-frame" id="lvFrame">
      <video id="lvBg" muted playsinline preload="auto"></video><video id="lvV" playsinline preload="auto"></video>
      <div class="lv-fx" id="lvFx"></div><div class="lv-ov" id="lvOv"></div></div></div>
    <div class="lv-bar"><button class="ghost sm" id="lvPlay" title="Oynat / durdur (Boşluk)">▶</button>
      <input type="range" id="lvSeek" min="0" max="1" step="0.01" value="0"><span id="lvTime" class="hint"></span>
      <button class="ghost sm" id="lvClick" title="Nesneye bir kez tıkla: sansür kutusu konur ve nesneyi takip eder">🎯 Tıkla-takip</button>
      <button class="ghost sm" id="lvDraw" title="Sansür: nesnenin etrafına kutu çiz (kutu nesneyi takip eder)">✏ Kutu çiz</button>
      <span class="lv-tag" title="Tarayıcıda anında, yaklaşık önizleme. Geçişler, LUT ve ses işlemleri tam sonuçta (Önizle) görünür.">⚡ CANLI · yaklaşık</span>
      <button class="ghost sm" id="lvClose" title="Canlı önizlemeyi kapat">✕</button></div>`;
  $(".stage").appendChild(box);
  LIVE.music = new Audio();
  $("#lvPlay").onclick = () => lvToggle();
  $("#lvClose").onclick = () => lvStop();
  $("#lvSeek").addEventListener("input", e => { lvSeek(+e.target.value); });
  $("#lvArea").addEventListener("click", e => { if (LIVE.draw || LIVE.click || Date.now() - (LIVE.drewAt || 0) < 400) return; if (e.target.id === "lvArea" || e.target.id === "lvOv") lvToggle(); });
  $("#lvDraw").onclick = () => LIVE.draw ? lvDrawEnd() : lvDrawStart(null);
  $("#lvClick").onclick = () => LIVE.click ? (LIVE.click = false, $("#lvOv").classList.remove("drawing"), $("#lvClick").classList.remove("on")) : lvClickTrackStart();
  $("#lvOv").addEventListener("pointerdown", lvClickTrackDown);
  $("#lvOv").addEventListener("pointerdown", lvDrawDown);
  $("#lvOv").addEventListener("pointerdown", lvMoveDown);
  $("#lvOv").addEventListener("dblclick", lvMoveReset);
  $("#lvOv").addEventListener("pointerdown", lvCensorDown);
  window.addEventListener("pointermove", lvCensorMove);
  window.addEventListener("pointerup", lvCensorUp);
  window.addEventListener("resize", () => LIVE.on && lvLayout());
  $("#lvV").addEventListener("loadedmetadata", () => lvSync(true));
}

function lvStart(t) {
  if (!S.edit || !S.edit.klipler.length) return addMsg("bot", "Önce projeye bir klip ekle.");
  lvEnsure();
  $("#player").pause();
  LIVE.on = true;
  $("#live").classList.remove("hidden");
  $("#stageImg").classList.add("hidden");
  $("#stageEmpty").classList.add("hidden");
  $("#btnLive") && $("#btnLive").classList.add("on");
  $("#viewerName").textContent = "⚡ Canlı önizleme · " + S.edit.ad;
  $("#viewerInfo").textContent = "kaydetmeden, anında";
  if (t != null) LIVE.t = t;
  LIVE.t = lvClamp(LIVE.t, 0, S.edit.cikis_suresi);
  lvRefresh();
  cancelAnimationFrame(LIVE.raf);
  LIVE.last = performance.now();
  LIVE.raf = requestAnimationFrame(lvTick);
}
function lvStop() {
  if (!LIVE.on) return;
  lvPause();
  LIVE.on = false;
  cancelAnimationFrame(LIVE.raf);
  $("#live").classList.add("hidden");
  $("#lvV").pause(); $("#lvBg").pause();
  $("#btnLive") && $("#btnLive").classList.remove("on");
  $("#viewerName").textContent = S.edit ? S.edit.ad : "Önizleme";
  $("#viewerInfo").textContent = "";
}
function lvToggle() { LIVE.playing ? lvPause() : lvPlay(); }
function lvPlay() {
  if (!LIVE.on) return;
  if (LIVE.t >= S.edit.cikis_suresi - 0.05) LIVE.t = 0;
  LIVE.playing = true; LIVE.last = performance.now();
  $("#lvPlay").textContent = "❚❚";
  lvMusic(true);
}
function lvPause() {
  LIVE.playing = false;
  if ($("#lvPlay")) $("#lvPlay").textContent = "▶";
  if ($("#lvV")) $("#lvV").pause();
  if ($("#lvBg")) $("#lvBg").pause();
  if (LIVE.music) LIVE.music.pause();
}
function lvSeek(t) {
  if (!LIVE.on) return lvStart(t);
  LIVE.t = lvClamp(t, 0, S.edit.cikis_suresi);
  lvSync(true); lvMusic(true); lvDraw();
}

// çıktı boyutu ve ekrandaki kare
function lvOutSize() {
  const d = ed(), c0 = S.edit.klipler.find(c => !c.yok) || S.edit.klipler[0];
  let [w, h] = (c0.boyut || "1280x720").split("x").map(Number);
  if (!w || !h) [w, h] = [1280, 720];
  if (d.dondur === 90 || d.dondur === 270) [w, h] = [h, w];
  return LV_SIZES[LIVE.oranOverride || d.format.oran] || [w, h];
}
function lvLayout() {
  const [W, H] = lvOutSize(), area = $("#lvArea").getBoundingClientRect();
  const sc = Math.min((area.width - 8) / W, (area.height - 8) / H);
  LIVE.W = W; LIVE.H = H; LIVE.fw = Math.max(40, W * sc); LIVE.fh = Math.max(40, H * sc);
  const f = $("#lvFrame");
  f.style.width = LIVE.fw + "px"; f.style.height = LIVE.fh + "px";
}

// durum değişince katmanları yeniden kur
function lvRefresh() {
  if (!LIVE.on || !S.edit) return;
  if (!S.edit.klipler.length) return lvStop();
  lvLayout();
  const d = ed(), fw = LIVE.fw, fh = LIVE.fh, m = Math.min(fw, fh), T = S.edit.cikis_suresi;
  $("#lvSeek").max = Math.max(0.1, T);
  const ov = [];
  // logo
  if (d.logo.dosya) {
    const k = d.logo.konum, mg = 0.03;
    const pos = `${k.includes("sag") ? "right" : "left"}:${k === "orta" ? 50 : mg * 100}%;${k.includes("alt") ? "bottom" : "top"}:${k === "orta" ? 50 : mg * 100}%;${k === "orta" ? "transform:translate(-50%,-50%);" : ""}`;
    ov.push(`<img class="lv-logo" src="/api/media?yol=${encodeURIComponent(d.logo.dosya)}" style="${pos}width:${d.logo.boyut}%;opacity:${d.logo.opaklik}">`);
  }
  // katmanlar (resimler gerçek, videolar çerçeve olarak)
  d.katmanlar.forEach((k, i) => {
    const tam = k.konum === "tam", wpc = tam ? 100 : k.boyut, mg = 3;
    let pos = tam ? "left:0;top:0;height:100%;" : `${k.konum.includes("sag") ? "right" : "left"}:${k.konum === "orta" ? 50 - wpc / 2 : mg}%;${k.konum.includes("alt") ? "bottom" : "top"}:${k.konum === "orta" ? 30 : mg}%;`;
    if (!tam && (k.x >= 0 || k.y >= 0)) pos = `left:${(k.x >= 0 ? k.x : 0.5) * 100}%;top:${(k.y >= 0 ? k.y : 0.5) * 100}%;--tx:-50%;--ty:-50%;transform:translate(-50%,-50%);`;
    const img = /\.(png|jpe?g|webp|bmp|gif)$/i.test(k.yol);
    ov.push(`<div class="lv-it lv-layer ${tam ? "" : "lv-mv"}" ${tam ? "" : `data-mv="katmanlar" data-mi="${i}"`} data-a="${k.bas}" data-b="${k.son > k.bas ? k.son : 1e9}" style="${pos}width:${wpc}%;opacity:${k.opaklik}">${img
      ? `<img src="/api/media?yol=${encodeURIComponent(k.yol)}">` : `<div class="lv-ph">🎬 ${esc(k.yol.split("/").pop())}${k.yesil_ekran ? " · yeşil ekran" : ""}</div>`}</div>`);
  });
  // yazılar
  d.yazilar.forEach((y, i) => {
    const fs = Math.max(8, y.boyut * m / 1080), kn = y.konum;
    let x = kn.startsWith("sol") ? 0.06 : kn.startsWith("sag") ? 0.94 : 0.5, tx = kn.startsWith("sol") ? "0%" : kn.startsWith("sag") ? "-100%" : "-50%";
    let yy = ["ust", "sol_ust", "sag_ust"].includes(kn) ? 0.10 : ["alt", "sol_alt", "sag_alt"].includes(kn) ? 0.84 : 0.5;
    let ty = ["ust", "sol_ust", "sag_ust"].includes(kn) ? "0%" : ["alt", "sol_alt", "sag_alt"].includes(kn) ? "-100%" : "-50%";
    if (y.x >= 0) { x = y.x; tx = "-50%"; }
    if (y.y >= 0) { yy = y.y; ty = "-50%"; }
    ov.push(`<div class="lv-it lv-txt lv-mv s-${y.stil} a-${y.animasyon}" data-mv="yazilar" data-mi="${i}" title="Sürükle → taşı · çift tıkla → eski konum" data-a="${y.bas}" data-b="${y.son > y.bas ? y.son : 1e9}" style="left:${x * 100}%;top:${yy * 100}%;--tx:${tx};--ty:${ty};font-size:${fs}px;max-width:${(fw * 0.9).toFixed(0)}px;color:${lvCol(y.renk)};--c:${lvCol(y.renk)}">${esc(y.metin)}</div>`);
  });
  // çıkartmalar
  d.cikartmalar.forEach((c, i) => {
    const [px, py] = LV_POS[c.konum] || [0.5, 0.5], x = c.x >= 0 ? c.x : px, y = c.y >= 0 ? c.y : py;
    const w = c.boyut / 100 * m * (c.ad === "abone" ? 2.2 : 1);
    const inner = c.ad === "geri_sayim" ? `<span class="lv-cd" style="font-size:${w * 0.8}px" data-cd="${c.son}"></span>`
      : `<img src="/api/cikartma?ad=${encodeURIComponent(c.ad)}&px=${Math.min(512, Math.round(w * 2))}${c.metin ? "&metin=" + encodeURIComponent(c.metin) : ""}" style="width:${w}px">`;
    ov.push(`<div class="lv-it lv-stk lv-mv a-${c.animasyon}" data-mv="cikartmalar" data-mi="${i}" title="Sürükle → taşı · çift tıkla → eski konum" data-a="${c.bas}" data-b="${c.son > c.bas ? c.son : T}" style="left:${x * 100}%;top:${y * 100}%">${inner}</div>`);
  });
  // ilerleme çubuğu
  const il = d.ilerleme;
  if (il.aktif) ov.push(`<div class="lv-prog" style="${il.konum === "ust" ? "top" : "bottom"}:0;height:${Math.max(2, il.kalinlik * m / 1080)}px;background:${lvCol(il.renk)}" id="lvProg"></div>`);
  // sansür kutuları (sürüklenebilir)
  d.sansurler.forEach((s, i) => ov.push(`<div class="lv-it lv-cs t-${s.tip}${s.oto ? " oto" : ""}${LIVE.draw && LIVE.draw.i === i ? " sel" : ""}" data-a="${s.bas}" data-b="${s.son}" data-cs="${i}" style="left:${s.x * 100}%;top:${s.y * 100}%;width:${s.w * 100}%;height:${s.h * 100}%" title="Sansür · sürükle → taşı · köşeyi sürükle → boyutla"><i class="lv-rs" data-rs="1"></i>${s.ad || s.oto ? `<b class="lv-cs-ad">${s.oto ? "🔎 " : ""}${esc(s.ad || "")}</b>` : ""}</div>`));
  if (d.altyazi.aktif) ov.push(`<div class="lv-capnote">💬 Altyazı tam önizlemede görünür</div>`);
  if (d.yazilar.length || d.cikartmalar.length) ov.push(`<div class="lv-mvnote">✋ Yazı ve emojileri sürükleyerek ekranda istediğin yere taşı</div>`);
  if (LIVE.safe && LIVE.oranOverride) ov.push(`<div class="lv-safe lv-safe-${LIVE.safe}"><span>${esc(((S.cat && S.cat.profiller) || {})[LIVE.safe]?.ad || "")} güvenli alan</span></div>`);
  ov.push(`<div class="lv-iznote hidden" id="lvIzNote">🎯 ${d.sansurler.some(x => x.oto) ? "Nesneler aranıyor ve takip ediliyor…" : "Kutular nesneyi takip ediyor…"}</div>`);
  if (LIVE.draw) ov.push(`<div class="lv-drawnote">✏ ${LIVE.draw.attach ? "Öğenin takip edeceği n" : LIVE.draw.i != null && d.sansurler[LIVE.draw.i] && d.sansurler[LIVE.draw.i].ad ? `“${esc(d.sansurler[LIVE.draw.i].ad)}” için n` : "N"}esnenin etrafına bir kutu çiz · Esc: vazgeç</div>`);
  $("#lvOv").innerHTML = ov.join("");
  lvTrackMaybe();
  lvOvTrackMaybe();
  lvSync(true); lvMusic(true); lvDraw();
}

// çıktı zamanı → klip ve kaynak zamanı
function lvLocate(t) {
  const K = S.edit.klipler;
  let i = 0;
  for (let k = 0; k < K.length; k++) if (t >= K[k].bas - 1e-3) i = k;
  const c = K[i], sc = ed().klipler[i] || {};
  if (c.kare >= 0) return {i, c, sc, src: c.kare, rate: 0, freeze: true};
  const kept = c.parcalar.reduce((s, [a, b]) => s + (b - a), 0) || 0.01;
  let off = lvClamp((t - c.bas) * kept / Math.max(0.01, c.uzunluk), 0, kept - 0.01);
  if (sc.ters) off = kept - off;
  let acc = 0, src = c.parcalar.length ? c.parcalar[0][0] : 0;
  for (const [a, b] of c.parcalar) { if (off <= acc + (b - a)) { src = a + (off - acc); break; } acc += b - a; src = b; }
  return {i, c, sc, src, rate: kept / Math.max(0.01, c.uzunluk), ters: !!sc.ters};
}
function lvVolKey(t) {
  const ks = (ed().ses_anahtar || []).slice().sort((a, b) => a.zaman - b.zaman);
  if (!ks.length) return 1;
  let v = ks[0].seviye;
  for (let k = 0; k + 1 < ks.length; k++) {
    const a = ks[k], b = ks[k + 1];
    v += (b.seviye - a.seviye) * lvClamp((t - a.zaman) / Math.max(0.05, b.zaman - a.zaman), 0, 1);
  }
  return Math.max(0, v);
}
function lvSync(force) {
  if (!LIVE.on || !S.edit) return;
  const v = $("#lvV"), bg = $("#lvBg"), L = lvLocate(LIVE.t), d = ed();
  const url = "/api/media?yol=" + encodeURIComponent(L.c.yol);
  if (LIVE.src !== url) { LIVE.src = url; v.src = url; bg.src = url; return; }
  if (v.readyState < 1) return;
  const smooth = LIVE.playing && !L.freeze && !L.ters;
  if (smooth) {
    v.playbackRate = lvClamp(L.rate, 0.25, 4);
    if (force || Math.abs(v.currentTime - L.src) > 0.3) v.currentTime = L.src;
    if (v.paused) v.play().catch(() => {});
  } else {
    if (!v.paused) v.pause();
    if ((force || Math.abs(v.currentTime - L.src) > 0.04) && !v.seeking) v.currentTime = L.src;
  }
  v.muted = !!(d.ses.sessiz || L.sc.sessiz);
  v.volume = lvClamp((d.ses.seviye ?? 1) * (L.sc.seviye ?? 1) * lvVolKey(LIVE.t), 0, 1);
  const blurBg = d.format.dolgu === "bulanik" && d.format.oran !== "orijinal";
  bg.style.display = blurBg ? "block" : "none";
  if (blurBg) {
    if (smooth) { bg.playbackRate = v.playbackRate; if (bg.paused) bg.play().catch(() => {}); if (Math.abs(bg.currentTime - v.currentTime) > 0.5) bg.currentTime = v.currentTime; }
    else { bg.pause(); if (Math.abs(bg.currentTime - L.src) > 0.1 && !bg.seeking) bg.currentTime = L.src; }
  } else bg.pause();
  LIVE.cur = L;
}
function lvMusic(force) {
  const a = LIVE.music, f = ed().muzik.dosya;
  if (!a) return;
  if (!f || !LIVE.playing) { a.pause(); return; }
  const url = lvMusicUrl(f);
  if (a.dataset.u !== url) { a.dataset.u = url; a.src = url; }
  a.volume = lvClamp(ed().muzik.seviye, 0, 1);
  const want = a.duration ? LIVE.t % a.duration : LIVE.t;
  if (force || Math.abs(a.currentTime - want) > 0.4) { try { a.currentTime = want; } catch (e) {} }
  if (a.paused) a.play().catch(() => {});
}

function lvTick(now) {
  if (!LIVE.on) return;
  const dt = Math.min(0.25, (now - LIVE.last) / 1000);
  LIVE.last = now;
  if (LIVE.playing && S.edit) {
    const prev = LIVE.t;
    LIVE.t += dt;
    for (const e of ed().sesefektler) if (e.zaman > prev && e.zaman <= LIVE.t) {
      const au = new Audio(/[\/.]/.test(e.ad) ? "/api/media?yol=" + encodeURIComponent(e.ad) : "/api/sfx/dinle?ad=" + encodeURIComponent(e.ad));
      au.volume = lvClamp(e.seviye ?? 1, 0, 1); au.play().catch(() => {});
    }
    if (LIVE.t >= S.edit.cikis_suresi) { LIVE.t = S.edit.cikis_suresi; lvPause(); }
    lvSync(false);
    if (Math.random() < 0.05) lvMusic(false);
  }
  lvDraw();
  LIVE.raf = requestAnimationFrame(lvTick);
}

// her karede: görünürlük, renk, efektler
function lvDraw() {
  if (!LIVE.on || !S.edit) return;
  const t = LIVE.t, d = ed(), T = S.edit.cikis_suresi, L = LIVE.cur || lvLocate(t);
  $("#lvSeek").value = t;
  $("#lvTime").textContent = `${fmtT(t)} / ${fmtT(T)}`;
  // renk ve görüntü
  const r = d.renk, f = [];
  if (LV_FILTER[r.filtre]) f.push(LV_FILTER[r.filtre]);
  const lk = (r.lut || "").replace("yerlesik:", "");
  if (r.lut && (r.lut_guc ?? 1) > 0.25) f.push(LV_LUT[lk] || "contrast(1.05)");
  if (r.parlaklik) f.push(`brightness(${(1 + r.parlaklik).toFixed(3)})`);
  if (r.kontrast !== 1) f.push(`contrast(${r.kontrast})`);
  if (r.doygunluk !== 1) f.push(`saturate(${r.doygunluk})`);
  if (r.sicaklik < 6400) f.push(`sepia(${Math.min(0.6, (6500 - r.sicaklik) / 7000).toFixed(2)})`);
  if (r.sicaklik > 6600) f.push(`hue-rotate(${Math.min(25, (r.sicaklik - 6500) / 250).toFixed(1)}deg)`);
  let flash = 0, shake = 0, zoom = 1;
  for (const e of d.efektler) {
    const end = e.son > e.bas ? e.son : (MOMENTARY[e.ad] ? e.bas + 0.4 : T + 1);
    if (t < e.bas || t > end) continue;
    if (LV_VFX[e.ad]) f.push(LV_VFX[e.ad]);
    if (e.ad === "flas") flash = Math.max(flash, 1 - (t - e.bas) / Math.max(0.1, end - e.bas));
    if (e.ad === "sallanma" || e.ad === "glitch") shake = 6 * (e.guc || 1);
    if (e.ad === "zoom_vurus") zoom = 1 + 0.15 * (1 - (t - e.bas) / Math.max(0.1, end - e.bas));
  }
  const v = $("#lvV"), rot = d.dondur || 0, side = rot === 90 || rot === 270;
  const fit = ["kirp", "takip"].includes(d.format.dolgu) && d.format.oran !== "orijinal" ? "cover" : "contain";
  const z = (d.yakinlastir || 1) * zoom, sx = (d.aynala ? -1 : 1) * z, sy = (d.dikey_cevir ? -1 : 1) * z;
  const jx = shake ? (Math.random() - 0.5) * shake : 0, jy = shake ? (Math.random() - 0.5) * shake : 0;
  v.style.objectFit = fit;
  v.style.width = (side ? LIVE.fh : LIVE.fw) + "px"; v.style.height = (side ? LIVE.fw : LIVE.fh) + "px";
  v.style.left = ((LIVE.fw - (side ? LIVE.fh : LIVE.fw)) / 2) + "px"; v.style.top = ((LIVE.fh - (side ? LIVE.fw : LIVE.fh)) / 2) + "px";
  v.style.transform = `translate(${jx}px,${jy}px) rotate(${rot}deg) scale(${sx},${sy})`;
  v.style.filter = f.join(" ");
  $("#lvBg").style.filter = f.join(" ") + " blur(18px) brightness(.7)";
  // solma, flaş, vinyet
  const so = d.solma, fade = Math.max(so.giris && t < so.giris ? 1 - t / so.giris : 0, so.cikis && t > T - so.cikis ? (t - (T - so.cikis)) / so.cikis : 0);
  const fx = $("#lvFx");
  fx.style.background = flash > 0 ? `rgba(255,255,255,${(flash * 0.85).toFixed(2)})` : fade > 0 ? `rgba(0,0,0,${lvClamp(fade, 0, 1).toFixed(2)})` : "transparent";
  fx.style.boxShadow = r.vinyet ? `inset 0 0 ${LIVE.fw * 0.25}px ${LIVE.fw * 0.08}px rgba(0,0,0,.75)` : "none";
  // katmanlar
  for (const el of $("#lvOv").children) {
    if (el.dataset.a == null) continue;
    const on = t >= +el.dataset.a && t <= +el.dataset.b;
    const drag = LIVE.drag && LIVE.drag.el === el;
    const ghost = !on && el.dataset.cs != null && !LIVE.playing;      // durakken tüm sansür kutuları düzenlenebilir
    el.style.display = on || drag || ghost ? "" : "none";
    if (el.dataset.cs != null) {
      el.classList.toggle("off", ghost && !drag);
      const i = +el.dataset.cs, s = ed().sansurler[i], p = !drag && s && lvPath(i);
      const at = p && lvPathAt(p, lvClamp(t, s.bas, s.son));
      if (!drag && s) {
        const x = at ? Math.min(at[1], 1 - s.w) : s.x, y = at ? Math.min(at[2], 1 - s.h) : s.y;
        el.style.left = x * 100 + "%"; el.style.top = y * 100 + "%";
        el.classList.toggle("trk", !!at);
      }
    }
    if (el.dataset.mv != null && !drag && (on || ghost)) lvTrackedPos(el, t);
    if (on) {
      const k = t - +el.dataset.a;
      el.style.setProperty("--k", k.toFixed(3));
      const cd = el.querySelector("[data-cd]");
      if (cd) cd.textContent = Math.max(1, Math.ceil(+cd.dataset.cd - t));
      if (el.classList.contains("a-pop")) el.style.setProperty("--s", (k < 0.12 ? 0.35 + 0.77 * k / 0.12 : 1 + 0.12 * Math.exp(-(k - 0.12) * 14)).toFixed(3));
      else if (el.classList.contains("a-zipla")) el.style.setProperty("--jy", (-0.06 * LIVE.fh * Math.abs(Math.sin(k * 8)) * Math.exp(-k * 1.4)).toFixed(1) + "px");
      else if (el.classList.contains("a-salla")) el.style.setProperty("--r", (0.16 * Math.sin(k * 7)).toFixed(3) + "rad");
      else if (el.classList.contains("a-kay_sol") || el.classList.contains("a-kay_sag")) el.style.setProperty("--jx", ((el.classList.contains("a-kay_sol") ? -1 : 1) * LIVE.fw * Math.pow(Math.max(0, 1 - k / 0.4), 3)).toFixed(1) + "px");
      else if (el.classList.contains("a-kay_asagi")) el.style.setProperty("--jy", (0.2 * LIVE.fh * Math.pow(Math.max(0, 1 - k / 0.4), 3)).toFixed(1) + "px");
      else if (el.classList.contains("a-solarak")) el.style.opacity = lvClamp(Math.min(k / 0.5, (+el.dataset.b - t) / 0.5), 0, 1);
    }
  }
  const pr = $("#lvProg");
  if (pr) pr.style.width = `${(100 * t / Math.max(0.1, T)).toFixed(2)}%`;
  if (typeof lyPlayhead === "function") lyPlayhead();
  if (typeof ztPlayhead === "function") ztPlayhead();
}

// ---- sansür takibi: kutunun yolunu sunucudan al
function lvGeoSig() { const d = ed(); return JSON.stringify([d.klipler, d.format, d.dondur, d.aynala, d.dikey_cevir, d.yakinlastir]); }
function lvBoxSig(s) { return lvGeoSig() + JSON.stringify([s.bas, s.son, s.x, s.y, s.w, s.h, s.an]); }
function lvPath(i) {
  const s = ed().sansurler[i], z = LIVE.iz[i];
  return s && s.takip && z && z.sig === lvBoxSig(s) ? z.path : null;
}
function lvStopSig() { return S.edit ? JSON.stringify(ed().sansurler.map(lvBoxSig)) : ""; }
function lvTrackMaybe() {
  if (!LIVE.on || !S.edit) return;
  if (LIVE.izStop && LIVE.izStop === lvStopSig()) return;     // kullanıcı durdurdu: kutu değişmedikçe yeniden başlatma
  LIVE.izStop = null;
  const need = ed().sansurler.some((s, i) => s.takip && !lvPath(i));
  if (!need) return;
  clearTimeout(LIVE.izT);
  LIVE.izT = setTimeout(async () => {
    if (LIVE.izBusy || !LIVE.on) return;
    try { lvTrackWatch(await api("/api/edit/sansur_iz", {yol: S.edit.kaynak})); } catch (e) {}
  }, 700);
}
function lvTrackWatch(job) {
  if (!job || !job.id) return;
  LIVE.izBusy = true;
  const sigs = ed().sansurler.map(lvBoxSig), note = () => $("#lvIzNote");
  note() && note().classList.remove("hidden");
  const poll = async () => {
    let j;
    try { j = await api(`/api/job/${job.id}`); } catch (e) { LIVE.izBusy = false; return; }
    if (j.durum === "bekliyor" || j.durum === "calisiyor") return setTimeout(poll, 600);
    LIVE.izBusy = false;
    note() && note().classList.add("hidden");
    if (j.durum === "bitti" && j.sonuc) {
      const kt = j.sonuc.kutular || {};
      for (const [i, b] of Object.entries(kt)) {
        const x = ed().sansurler[+i];
        if (x && x.oto && sigs[+i] === lvBoxSig(x)) { Object.assign(x, b, {oto: false}); sigs[+i] = lvBoxSig(x); }
      }
      if (Object.keys(kt).length) {
        addMsg("bot", j.sonuc.yerlesim === "ai" ? "🎯 Nesneleri karede buldum, kutular üstlerine yerleşti ve video boyunca takip ediyor. Yanlış olan varsa ✏ Kutu çiz ile düzelt."
          : j.sonuc.yerlesim === "hareket" ? "🎯 Kutuları videodaki hareketten tahmin ederek yerleştirdim, nesneyi takip ediyorlar. Yanlış yerdeyse ⚡ Canlı önizlemede ✏ Kutu çiz'e bas ve nesnenin etrafına çiz."
          : "🎯 Nesneyi kendim bulamadım. ⚡ Canlı önizlemede ✏ Kutu çiz'e bas ve nesnenin etrafına bir kutu çiz; sonra kutu nesneyi takip eder.");
        if (typeof renderEdInspector === "function") renderEdInspector();
        lvRefresh();
      }
      for (const [i, path] of Object.entries(j.sonuc.iz)) LIVE.iz[i] = {sig: sigs[+i], path};
      lvDraw();
      lvTrackMaybe();                                   // bu arada kutu değiştiyse yeniden hesapla
    } else if (j.durum === "hata") addMsg("bot", "⚠️ Sansür takibi yapılamadı: " + (j.hata || "").slice(0, 200));
  };
  poll();
}
function lvPathAt(path, t) {
  if (!path.length) return null;
  if (t <= path[0][0]) return path[0];
  for (let k = 1; k < path.length; k++) if (path[k][0] >= t) {
    const [t0, x0, y0] = path[k - 1], [t1, x1, y1] = path[k], q = (t - t0) / Math.max(1e-3, t1 - t0);
    return [t, x0 + (x1 - x0) * q, y0 + (y1 - y0) * q];
  }
  return path[path.length - 1];
}

// sansür kutusunu sürükle / boyutla
function lvCensorDown(e) {
  const el = e.target.closest("[data-cs]");
  if (!el || e.button !== 0) return;
  e.preventDefault(); e.stopPropagation();
  lvPause();
  const i = +el.dataset.cs, s = ed().sansurler[i];
  const s0 = {...s, x: parseFloat(el.style.left) / 100, y: parseFloat(el.style.top) / 100};
  LIVE.drag = {el, i, x0: e.clientX, y0: e.clientY, s0, rs: !!e.target.dataset.rs};
}
// ---- sansür: nesnenin etrafına kutu çiz
function lvDrawStart(i) {
  lvPause();
  LIVE.draw = {i: i == null ? null : i};
  $("#lvOv").classList.add("drawing");
  $("#lvDraw") && $("#lvDraw").classList.add("on");
  lvRefresh();
}
function lvDrawEnd() {
  LIVE.draw = null;
  $("#lvOv").classList.remove("drawing");
  $("#lvDraw") && $("#lvDraw").classList.remove("on");
  $("#lvRect") && $("#lvRect").remove();
  lvRefresh();
}
function lvDrawDown(e) {
  if (!LIVE.draw || e.button !== 0) return;
  e.preventDefault(); e.stopImmediatePropagation();
  const fr = $("#lvFrame").getBoundingClientRect();
  const x0 = lvClamp((e.clientX - fr.left) / fr.width, 0, 1), y0 = lvClamp((e.clientY - fr.top) / fr.height, 0, 1);
  let r = $("#lvRect");
  if (!r) { r = document.createElement("div"); r.id = "lvRect"; r.className = "lv-rect"; $("#lvOv").appendChild(r); }
  LIVE.draw.p = {x0, y0, fr};
  const mv = ev => {
    const x1 = lvClamp((ev.clientX - fr.left) / fr.width, 0, 1), y1 = lvClamp((ev.clientY - fr.top) / fr.height, 0, 1);
    LIVE.draw.q = {x: Math.min(x0, x1), y: Math.min(y0, y1), w: Math.abs(x1 - x0), h: Math.abs(y1 - y0)};
    Object.assign(r.style, {left: LIVE.draw.q.x * 100 + "%", top: LIVE.draw.q.y * 100 + "%", width: LIVE.draw.q.w * 100 + "%", height: LIVE.draw.q.h * 100 + "%"});
  };
  const up = () => {
    window.removeEventListener("pointermove", mv); window.removeEventListener("pointerup", up);
    const q = LIVE.draw && LIVE.draw.q;
    LIVE.drewAt = Date.now();
    if (!q || q.w < 0.015 || q.h < 0.015) { r.remove(); if (LIVE.draw) LIVE.draw.q = null; return; }
    const T = S.edit.cikis_suresi, t = +LIVE.t.toFixed(2), list = ed().sansurler;
    const box = {x: +q.x.toFixed(4), y: +q.y.toFixed(4), w: +Math.max(0.03, q.w).toFixed(4), h: +Math.max(0.03, q.h).toFixed(4), takip: true, oto: false};
    if (LIVE.draw.attach) return lvAttachDone(LIVE.draw.attach, box, t);
    let i = LIVE.draw.i;
    if (i != null && list[i]) Object.assign(list[i], box, {an: +lvClamp(t, list[i].bas, list[i].son).toFixed(2)});
    else { list.push({bas: 0, son: +T.toFixed(2), tip: S.csTip || "bulanik", an: t, ad: "", ...box}); i = list.length - 1; }
    lvDrawEnd();
    edQueueSave("Sansür kutusu çizildi");
    addMsg("bot", `✏ Kutu çizildi${list[i].ad ? ` (${list[i].ad})` : ""}. Kutu şimdi nesneyi video boyunca takip edecek.`);
  };
  window.addEventListener("pointermove", mv); window.addEventListener("pointerup", up);
}
window.addEventListener("keydown", e => { if (e.key === "Escape" && window.LIVE && LIVE.draw) lvDrawEnd(); });

// ---- yazı / emoji: serbest konum (0-1 merkez), sürükle-bırak
function lvMoveDown(e) {
  const el = e.target.closest("[data-mv]");
  if (!el || e.button !== 0) return;
  e.preventDefault(); e.stopPropagation();
  lvPause();
  const fr = $("#lvFrame").getBoundingClientRect(), r = el.getBoundingClientRect();
  const cx = (r.left + r.width / 2 - fr.left) / fr.width, cy = (r.top + r.height / 2 - fr.top) / fr.height;
  const it0 = ed()[el.dataset.mv][+el.dataset.mi] || {};
  LIVE.drag = {el, mv: el.dataset.mv, i: +el.dataset.mi, x0: e.clientX, y0: e.clientY, cx, cy, ox: it0.x, oy: it0.y};
  el.classList.add("mv-on");
}
function lvMoveDrag(e, D) {
  const it = ed()[D.mv][D.i];
  if (!it) return;
  const x = lvClamp(D.cx + (e.clientX - D.x0) / LIVE.fw, 0.02, 0.98), y = lvClamp(D.cy + (e.clientY - D.y0) / LIVE.fh, 0.02, 0.98);
  it.x = +x.toFixed(4); it.y = +y.toFixed(4);
  D.el.style.left = x * 100 + "%"; D.el.style.top = y * 100 + "%";
  D.el.style.setProperty("--tx", "-50%"); D.el.style.setProperty("--ty", "-50%");
  D.moved = true;
}
function lvMoveReset(e) {
  const el = e.target.closest("[data-mv]");
  if (!el) return;
  const it = ed()[el.dataset.mv][+el.dataset.mi];
  if (!it || (it.x < 0 && it.y < 0)) return;
  it.x = -1; it.y = -1;
  edQueueSave("Konum sıfırlandı");
  lvRefresh();
}
function lvCensorMove(e) {
  const D = LIVE.drag;
  if (!D) return;
  if (D.mv) return lvMoveDrag(e, D);
  const dx = (e.clientX - D.x0) / LIVE.fw, dy = (e.clientY - D.y0) / LIVE.fh, s = ed().sansurler[D.i], o = D.s0;
  if (!s) return;
  if (D.rs) { s.w = +lvClamp(o.w + dx, 0.03, 1 - o.x).toFixed(4); s.h = +lvClamp(o.h + dy, 0.03, 1 - o.y).toFixed(4); }
  else { s.x = +lvClamp(o.x + dx, 0, 1 - o.w).toFixed(4); s.y = +lvClamp(o.y + dy, 0, 1 - o.h).toFixed(4); }
  Object.assign(D.el.style, {left: s.x * 100 + "%", top: s.y * 100 + "%", width: s.w * 100 + "%", height: s.h * 100 + "%"});
  D.moved = true;
}
function lvCensorUp() {
  const D = LIVE.drag;
  if (!D) return;
  LIVE.drag = null;
  if (D.mv) {
    D.el.classList.remove("mv-on");
    if (!D.moved) return;
    const it = ed()[D.mv][D.i];
    if (it && it.iz && lvOvPath(D.mv, D.i)) {           // takip edilen öğe: konumu değil, o andaki kaymayı düzelt
      const z = it.iz, offx = D.ox - (z.x + z.w / 2), offy = D.oy - (z.y + z.h / 2);
      const t = +LIVE.t.toFixed(2);
      it.iz_duz = (it.iz_duz || []).filter(p => Math.abs(p[0] - t) > 0.15);
      it.iz_duz.push([t, +lvClamp(it.x - offx, 0, 1).toFixed(4), +lvClamp(it.y - offy, 0, 1).toFixed(4)]);
      it.iz_duz.sort((a, b) => a[0] - b[0]);
      it.x = D.ox; it.y = D.oy;
      edQueueSave("Takip düzeltildi", {kaydir: false});
      addMsg("bot", `🎯 ${fmtT(t)} anındaki kayma düzeltildi. Gerekirse başka anlarda da sürükleyerek düzelt.`);
      return;
    }
    edQueueSave(D.mv === "yazilar" ? "Yazı taşındı" : D.mv === "katmanlar" ? "Katman taşındı" : "Emoji taşındı");
    if (typeof renderEdInspector === "function") renderEdInspector();
    return;
  }
  if (!D.moved) return;
  const s = ed().sansurler[D.i];
  if (s) {
    if (D.rs) { s.x = D.s0.x; s.y = D.s0.y; }
    s.an = +lvClamp(LIVE.t, s.bas, s.son).toFixed(2);       // kutunun nesneye oturduğu an: takip buradan başlar
    s.oto = false;
  }
  edQueueSave(D.rs ? "Sansür kutusu boyutlandı" : "Sansür kutusu taşındı");
}


// ---- nesneye yapışık yazı / emoji / logo: takip yolları
const LV_OVK = {yazilar: "yazi", cikartmalar: "cikartma", katmanlar: "katman"};
LIVE.iz2 = {sig: "", paths: {}};
function lvOvSig() {
  if (!S.edit) return "";
  const d = ed();
  return lvGeoSig() + JSON.stringify(Object.keys(LV_OVK).map(k => d[k].map(it => it.iz ? [it.bas, it.son, it.iz, it.iz_duz] : 0)));
}
function lvOvPath(kind, i) {
  return LIVE.iz2.sig === lvOvSig() ? LIVE.iz2.paths[`${LV_OVK[kind]}:${i}`] : null;
}
function lvTrackedPos(el, t) {
  const kind = el.dataset.mv, i = +el.dataset.mi, it = ed()[kind][i];
  if (!it || !it.iz) return;
  const p = lvOvPath(kind, i);
  if (!p) return;
  const z = it.iz, bx = it.x >= 0 ? it.x : (LV_POS[it.konum] || [0.5, 0.5])[0], by = it.y >= 0 ? it.y : (LV_POS[it.konum] || [0.5, 0.5])[1];
  const at = lvPathAt(p, t);
  if (!at) return;
  const x = lvClamp(at[1] + bx - (z.x + z.w / 2), 0, 1), y = lvClamp(at[2] + by - (z.y + z.h / 2), 0, 1);
  el.style.left = x * 100 + "%"; el.style.top = y * 100 + "%";
  el.style.setProperty("--tx", "-50%"); el.style.setProperty("--ty", "-50%");
  el.classList.add("trk");
}
function lvOvTrackMaybe() {
  if (!LIVE.on || !S.edit || LIVE.ovBusy) return;
  const d = ed();
  if (!Object.keys(LV_OVK).some(k => d[k].some(it => it.iz))) return;
  const sig = lvOvSig();
  if (LIVE.iz2.sig === sig) return;
  clearTimeout(LIVE.ovT);
  LIVE.ovT = setTimeout(async () => {
    if (LIVE.ovBusy || !LIVE.on) return;
    LIVE.ovBusy = true;
    const note = $("#lvIzNote");
    note && note.classList.remove("hidden");
    try {
      const job = await api("/api/edit/nesne_iz", {yol: S.edit.kaynak});
      const poll = async () => {
        let j;
        try { j = await api(`/api/job/${job.id}`); } catch (e) { LIVE.ovBusy = false; return; }
        if (j.durum === "bekliyor" || j.durum === "calisiyor") return setTimeout(poll, 600);
        LIVE.ovBusy = false;
        $("#lvIzNote") && $("#lvIzNote").classList.add("hidden");
        if (j.durum === "bitti" && j.sonuc) { LIVE.iz2 = {sig, paths: j.sonuc.iz2 || {}}; lvDraw(); lvOvTrackMaybe(); }
        else if (j.durum === "hata") addMsg("bot", "⚠️ Nesne takibi yapılamadı: " + (j.hata || "").slice(0, 200));
      };
      poll();
    } catch (e) { LIVE.ovBusy = false; }
  }, 600);
}
function lvAttachDone(at, box, t) {
  const it = ed()[at.kind][at.i];
  lvDrawEnd();
  if (!it) return;
  if (!(it.x >= 0) || !(it.y >= 0)) {                    // takip için öğenin serbest konumu gerekli
    const el = $(`#lvOv [data-mv="${at.kind}"][data-mi="${at.i}"]`), fr = $("#lvFrame").getBoundingClientRect();
    if (el) { const r = el.getBoundingClientRect(); it.x = +((r.left + r.width / 2 - fr.left) / fr.width).toFixed(4); it.y = +((r.top + r.height / 2 - fr.top) / fr.height).toFixed(4); }
    else { it.x = +(box.x + box.w / 2).toFixed(4); it.y = +Math.max(0.05, box.y - 0.06).toFixed(4); }
  }
  it.iz = {x: box.x, y: box.y, w: box.w, h: box.h, an: +(+t).toFixed(2), hassas: (it.iz && it.iz.hassas) || 1, dur: 0};
  it.iz_duz = [];
  edQueueSave("Nesneye yapıştırıldı", {kaydir: false});
  addMsg("bot", "🎯 Öğe nesneye yapıştı; nesne hareket ettikçe onunla birlikte hareket edecek (takip hesaplanıyor…). Zaman çizelgesinden süresini, alttaki panelden hassasiyetini ayarla.");
}

// ---- tek tıkla sansür + takip
function lvClickTrackStart() {
  lvPause();
  LIVE.click = true;
  $("#lvOv").classList.add("drawing");
  $("#lvClick") && $("#lvClick").classList.add("on");
  addMsg("bot", "🎯 Sansürlenecek nesneye bir kez tıkla: kutu oraya konur ve nesneyi video boyunca takip eder (Esc → vazgeç).");
}
function lvClickTrackDown(e) {
  if (!LIVE.click || e.button !== 0) return;
  e.preventDefault(); e.stopImmediatePropagation();
  LIVE.click = false;
  $("#lvOv").classList.remove("drawing");
  $("#lvClick") && $("#lvClick").classList.remove("on");
  LIVE.drewAt = Date.now();
  const fr = $("#lvFrame").getBoundingClientRect();
  const cx = lvClamp((e.clientX - fr.left) / fr.width, 0, 1), cy = lvClamp((e.clientY - fr.top) / fr.height, 0, 1);
  const w = LIVE.W >= LIVE.H ? 0.14 : 0.24, h = w * LIVE.fw / LIVE.fh * 0.95;
  const T = S.edit.cikis_suresi, t = +LIVE.t.toFixed(2);
  ed().sansurler.push({bas: 0, son: +T.toFixed(2), tip: S.csTip || "bulanik", an: t, ad: "", takip: true, oto: false,
    x: +lvClamp(cx - w / 2, 0, 1 - w).toFixed(4), y: +lvClamp(cy - h / 2, 0, 1 - h).toFixed(4), w: +w.toFixed(4), h: +h.toFixed(4)});
  edQueueSave("Tıkla-takip sansür");
  addMsg("bot", "🎯 Sansür kutusu kondu ve nesneyi takip ediyor. Kutuyu sürükleyip köşesinden boyutlandırabilir, zaman çizelgesinden süresini değiştirebilirsin.");
}
window.addEventListener("keydown", e => { if (e.key === "Escape" && window.LIVE && LIVE.click) { LIVE.click = false; $("#lvOv").classList.remove("drawing"); $("#lvClick") && $("#lvClick").classList.remove("on"); } });

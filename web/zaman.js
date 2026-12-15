// Gorildev Edit · Zaman çizelgesi (CapCut tarzı)
// Video, altyazı, yazı, çıkartma, efekt, sansür, katman, müzik ve ses efekti izleri tek çizelgede.
// Sürükle → taşı · kenar → kırp/uzat · tıkla → seç (altta ayarları) · Delete → sil · cetvel → o saniyeye git
// Shift + cetvelde sürükle → bölge seç (bölgeyi önizle) · Ctrl + tekerlek → yakınlaştır
const ZT = {pps: 0, fit: true, sel: null, snap: localStorage.getItem("ztSnap") !== "0", drag: null, reg: null, regPlay: false,
  ritim: null, sessiz: null, sessizSec: new Set(), capLines: null, showBeats: true, labelW: 92};
window.ZT = ZT;
const ZT_ROWS = [["yazilar", "🅣", "Yazı"], ["cikartmalar", "😀", "Çıkartma"], ["efektler", "✨", "Efekt"],
  ["sansurler", "🙈", "Sansür"], ["katmanlar", "🖼", "Katman"]];
const ZT_AUDIO = [["sesefektler", "🔔", "Ses efekti"], ["ses_anahtar", "📈", "Seviye"]];
const ztT = () => Math.max(0.1, S.edit ? S.edit.cikis_suresi : 1);
const ztR2 = x => +(+x).toFixed(2);
const ztNow = () => (typeof simdiOut === "function" ? simdiOut() : 0);
const sfxLen = ad => ((S.cat?.yerlesik || []).find(e => e.anahtar === ad) || {}).sure || 0.8;

function ztEnsure() {
  if ($("#zt")) return;
  const w = document.createElement("div");
  w.id = "zt"; w.className = "zt";
  w.innerHTML = `<div class="zt-tools">
      <button class="ghost sm" data-zt="bol" title="Seçili klibi oynatma çizgisinden ikiye böl (S)">✂ Böl</button>
      <button class="ghost sm" data-zt="bas" title="Seçili klip / öğe oynatma çizgisinden başlasın ([)">⟦</button>
      <button class="ghost sm" data-zt="son" title="Seçili klip / öğe oynatma çizgisinde bitsin (])">⟧</button>
      <button class="ghost sm" data-zt="kopya" title="Seçileni kopyala">⧉</button>
      <button class="ghost sm danger" data-zt="sil" title="Seçileni sil (Delete)">🗑</button>
      <span class="zt-sep"></span>
      <button class="ghost sm" data-zt="geri5" title="5 sn geri">⏪</button>
      <button class="ghost sm zt-play" data-zt="oynat" title="Oynat / durdur (Boşluk)">▶</button>
      <button class="ghost sm" data-zt="ileri5" title="5 sn ileri">⏩</button>
      <span class="zt-time" id="ztTime">0.0 sn</span>
      <span class="zt-sep"></span>
      <button class="ghost sm" data-zt="bolge" id="ztReg" title="Shift + cetvelde sürükleyerek bölge seç, sonra bölgeyi oynat">◼ Bölge</button>
      <button class="ghost sm ${ZT.snap ? "on" : ""}" data-zt="snap" title="Kenarlar birbirine, oynatma çizgisine ve vuruşlara yapışsın">🧲</button>
      <span class="spacer"></span>
      <button class="ghost sm" data-zt="sessiz" title="Konuşmadaki boşlukları bul (hiçbir şey kendiliğinden silinmez)">🔇 Sessizlik</button>
      <button class="ghost sm" data-zt="ritim" title="Müzik vuruşları, drop'lar ve sahne değişimleri (öneri)">🥁 Ritim</button>
      <span class="zt-sep"></span>
      <button class="ghost sm" data-zt="uzak" title="Uzaklaştır (Ctrl + tekerlek)">－</button>
      <input type="range" id="ztZoom" min="0" max="100" value="0" title="Yakınlaştır">
      <button class="ghost sm" data-zt="yakin" title="Yakınlaştır">＋</button>
      <button class="ghost sm" data-zt="sigdir" title="Tamamını göster">⤢</button>
    </div>
    <div class="zt-scroll" id="ztScroll"><div class="zt-inner" id="ztInner"></div></div>
    <div class="zt-prop" id="ztProp"></div>`;
  const head = $("#editWrap .timeline-head");
  head.after(w);
  document.body.classList.add("zt-on");
  w.addEventListener("click", ztClick);
  w.addEventListener("input", ztInput);
  w.addEventListener("change", ztChange);
  $("#ztScroll").addEventListener("pointerdown", ztDown);
  // soldaki videoyu çizelgeye sürükle → bırakılan yere klip olarak ekle
  $("#ztScroll").addEventListener("dragover", e => { if ([...e.dataTransfer.types].includes("text/gorildev-video")) { e.preventDefault(); $("#zt").classList.add("drag"); } });
  $("#ztScroll").addEventListener("dragleave", () => $("#zt").classList.remove("drag"));
  $("#ztScroll").addEventListener("drop", e => {
    const vid = e.dataTransfer.getData("text/gorildev-video");
    $("#zt").classList.remove("drag");
    if (!vid || !S.edit) return;
    e.preventDefault();
    const sc = $("#ztScroll"), r = sc.getBoundingClientRect(), t = (e.clientX - r.left + sc.scrollLeft - ZT.labelW) / ZT.pps;
    const lay = S.edit.klipler;
    let to = lay.findIndex(c => t < c.bas + c.uzunluk / 2);
    edAddClip(vid, to < 0 ? lay.length : to);
  });
  window.addEventListener("pointermove", ztMove);
  window.addEventListener("pointerup", ztUp);
  $("#ztScroll").addEventListener("wheel", e => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    const sc = $("#ztScroll"), r = sc.getBoundingClientRect(), x = e.clientX - r.left + sc.scrollLeft - ZT.labelW;
    const t = x / ZT.pps;
    ztSetPps(ZT.pps * (e.deltaY < 0 ? 1.25 : 0.8));
    sc.scrollLeft = t * ZT.pps + ZT.labelW - (e.clientX - r.left);
  }, {passive: false});
  window.addEventListener("resize", () => ZT.fit && ztDraw());
  window.addEventListener("keydown", ztKey, true);
}

function ztFitPps() {
  const sc = $("#ztScroll");
  return Math.max(4, ((sc ? sc.clientWidth : 800) - ZT.labelW - 16) / ztT());
}
function ztSetPps(p) {
  const fit = ztFitPps();
  ZT.pps = Math.max(fit, Math.min(400, p));
  ZT.fit = ZT.pps <= fit + 0.01;
  const z = $("#ztZoom");
  if (z) z.value = Math.round(100 * Math.log(ZT.pps / fit) / Math.log(Math.max(1.01, 400 / fit)));
  ztDraw();
}

// ------------------------------------------------------------------ çizim
function ztDraw() {
  if (!S.edit) { const z = $("#zt"); if (z) z.classList.add("hidden"); return; }
  ztEnsure();
  $("#zt").classList.toggle("hidden", !S.edit.klipler.length);
  if (!S.edit.klipler.length) return;
  const d = ed(), T = ztT();
  if (ZT.fit || !ZT.pps) ZT.pps = ztFitPps();
  const P = ZT.pps, X = t => (ZT.labelW + Math.max(0, t) * P).toFixed(1), W = t => Math.max(2, t * P).toFixed(1);
  const inner = $("#ztInner");
  inner.style.width = (ZT.labelW + T * P + 24) + "px";
  const step = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300].find(s => s * P >= 70) || 600;
  let rows = "";
  // cetvel
  let ticks = "";
  for (let t = 0; t <= T + 1e-6; t += step) ticks += `<span class="zt-tick" style="left:${X(t)}px">${t >= 60 ? Math.floor(t / 60) + ":" + String(Math.round(t % 60)).padStart(2, "0") : (+t.toFixed(1)) + "s"}</span>`;
  const R = ZT.ritim;
  let beats = "";
  if (R && ZT.showBeats) {
    const strong = new Set(R.guclu.map(x => x.toFixed(2))), drops = new Set(R.droplar.map(x => x.toFixed(2)));
    beats = R.vuruslar.filter(b => b <= T).map(b => `<i class="zt-beat ${drops.has(b.toFixed(2)) ? "drop" : strong.has(b.toFixed(2)) ? "strong" : ""} ${ZT.sel && ZT.sel.kind === "beat" && Math.abs(ZT.sel.t - b) < 0.01 ? "sel" : ""}" data-beat="${b}" style="left:${X(b)}px" title="${drops.has(b.toFixed(2)) ? "DROP" : strong.has(b.toFixed(2)) ? "Güçlü vuruş" : "Vuruş"} · ${fmtT(b)} — tıkla: bu vuruşta böl / geçiş / efekt"></i>`).join("")
      + R.sahneler.map(s => `<i class="zt-scene" style="left:${X(s.zaman)}px" title="Sahne değişimi · ${fmtT(s.zaman)}"></i>`).join("");
  }
  const reg = ZT.reg ? `<div class="zt-reg" style="left:${X(ZT.reg[0])}px;width:${W(ZT.reg[1] - ZT.reg[0])}px" title="Seçili bölge ${fmtT(ZT.reg[0])}–${fmtT(ZT.reg[1])}"></div>` : "";
  rows += `<div class="zt-row zt-ruler" data-lane="ruler"><span class="zt-lab">${fmtT(T)}</span>${ticks}${reg}${beats}</div>`;
  // video
  const sel = (k, i) => ZT.sel && ZT.sel.kind === k && ZT.sel.i === i;
  let clips = "";
  S.edit.klipler.forEach((c, i) => {
    const sc = d.klipler[i] || {};
    const tags = [sc.hiz && sc.hiz !== 1 ? `${sc.hiz}×` : "", sc.ters ? "⏪" : "", sc.sessiz ? "🔇" : "", sc.rampa && sc.rampa !== "yok" ? "📈" : "", sc.kare >= 0 ? "⏸" : ""].filter(Boolean).join(" ");
    clips += `<div class="zt-clip ${sel("klip", i) ? "sel" : ""} ${c.yok ? "missing" : ""} ${sc.hook ? "hook" : ""}" data-kind="klip" data-i="${i}"
      style="left:${X(c.bas)}px;width:${W(c.uzunluk)}px;background-image:url('/api/thumb?yol=${encodeURIComponent(c.yol)}')"
      title="${esc(c.ad)} · ${fmtT(c.uzunluk)}\nSürükle → sırala · kenarı sürükle → kırp · tıkla → seç">
      <b class="zt-h l" data-edge="l"></b><span class="zt-cn">${sc.hook ? "🪝 HOOK · " : ""}${i + 1}. ${esc(c.ad)}</span><span class="zt-ct">${tags} ${fmtT(c.uzunluk)}</span><b class="zt-h r" data-edge="r"></b></div>`;
    if (i > 0) {
      const g = sc.gecis || "kesme", x = c.bas + (g !== "kesme" ? (c.gecis_suresi || 0) / 2 : 0);
      clips += `<button class="zt-tr ${g !== "kesme" ? "on" : ""} ${sel("gecis", i) ? "sel" : ""}" data-gecis="${i}" style="left:${X(x)}px"
        title="${i}→${i + 1}. klip geçişi: ${esc((S.cat?.gecisler || {})[g] || g)}${g !== "kesme" ? " · " + (c.gecis_suresi || 0).toFixed(2) + " sn" : ""} — tıkla → değiştir / sil">${GECIS_ICON[g] || "⋮"}</button>`;
    }
  });
  let sil = "";
  if (ZT.sessiz) sil = ZT.sessiz.map((s, k) => `<div class="zt-sil ${ZT.sessizSec.has(k) ? "on" : ""}" data-sil="${k}" style="left:${X(s.bas)}px;width:${W(s.son - s.bas)}px" title="Sessizlik ${fmtT(s.bas)}–${fmtT(s.son)} (${s.sure} sn) · tıkla → seç / bırak"></div>`).join("");
  rows += `<div class="zt-row zt-video" data-lane="video"><span class="zt-lab">🎬 Video</span>${clips}${sil}</div>`;
  // altyazı
  if (d.altyazi.aktif) {
    const L = ZT.capLines && ZT.capLines.kaynak === S.edit.kaynak ? ZT.capLines.list : null;
    const body = L ? L.map((l, k) => `<div class="zt-it k-cap ${sel("cap", k) ? "sel" : ""} ${l.sil ? "gone" : ""}" data-kind="cap" data-i="${k}" style="left:${X(l.bas)}px;width:${W(l.son - l.bas)}px" title="${esc(l.metin)}\n${fmtT(l.bas)}–${fmtT(l.son)} · tıkla → animasyon / sil"><span>${esc(l.metin)}</span></div>`).join("")
      : `<button class="ghost sm zt-capload" data-zt="caplines" style="left:${ZT.labelW + 6}px">💬 Altyazı satırlarını göster (konuşma yazıya dökülür)</button>`;
    rows += `<div class="zt-row" data-lane="cap"><span class="zt-lab">💬 Altyazı</span>${body}</div>`;
  }
  // katmanlar
  const lanes = (kind, ic, lab, list) => {
    const ends = [], lane = [];
    list.map((it, i) => [lyGeom(kind, it, T), i]).sort((x, y) => x[0].a - y[0].a).forEach(([g, i]) => {
      let r = ends.findIndex(e => e <= g.a + 0.01);
      if (r < 0) r = ends.length < 4 ? ends.length : ends.indexOf(Math.min(...ends));
      ends[r] = g.b; lane[i] = r;
    });
    let out = "";
    for (let r = 0; r < Math.max(1, ends.length); r++) {
      out += `<div class="zt-row" data-lane="${kind}"><span class="zt-lab">${r ? "" : ic + " " + lab}</span>${list.map((it, i) => {
        if (lane[i] !== r) return "";
        const g = lyGeom(kind, it, T), trk = it.iz ? " 🎯" : "";
        const fadeL = kind === "sesefektler" ? "" : "";
        return `<div class="zt-it k-${kind} ${sel(kind, i) ? "sel" : ""} ${g.open ? "open" : ""}" data-kind="${kind}" data-i="${i}" style="left:${X(g.a)}px;width:${W(g.b - g.a)}px"
          title="${esc(lyName(kind, it))} · ${fmtT(g.a)}${g.rs ? "–" + fmtT(g.b) : ""}${trk ? " · nesneyi takip ediyor" : ""}">${g.rs || kind === "sesefektler" ? `<b class="zt-h l" data-edge="l"></b>` : ""}${fadeL}<span>${esc(lyName(kind, it))}${trk}</span>${g.rs || kind === "sesefektler" ? `<b class="zt-h r" data-edge="r"></b>` : ""}</div>`;
      }).join("")}</div>`;
    }
    return out;
  };
  for (const [k, ic, l] of ZT_ROWS) if ((d[k] || []).length) rows += lanes(k, ic, l, d[k]);
  // müzik
  if (d.muzik.dosya) {
    const m = d.muzik, a = m.giris, b = m.son > a ? Math.min(T, m.son) : T;
    const nm = (S.cat?.muzik || []).find(x => x.anahtar === m.dosya)?.ad || m.dosya.split("/").pop();
    const fi = Math.min(b - a, m.fade_giris || 0) * P, fo = Math.min(b - a, m.fade_cikis || 0) * P;
    const mb = R && ZT.showBeats ? R.vuruslar.filter(x => x >= a && x <= b).map(x => `<i class="zt-mb" style="left:${((x - a) * P).toFixed(1)}px"></i>`).join("") : "";
    rows += `<div class="zt-row zt-music" data-lane="muzik"><span class="zt-lab">🎵 Müzik</span>
      <div class="zt-it k-muzik ${ZT.sel && ZT.sel.kind === "muzik" ? "sel" : ""}" data-kind="muzik" data-i="0" style="left:${X(a)}px;width:${W(b - a)}px"
        title="${esc(nm)} · ${fmtT(a)}–${fmtT(b)} · parçanın ${fmtT(m.bas)} saniyesinden\nSürükle → taşı · sol kenar → parçanın başını kırp · sağ kenar → bitişi">
        <b class="zt-h l" data-edge="l"></b>${mb}<i class="zt-fi" style="width:${fi.toFixed(1)}px"></i><i class="zt-fo" style="width:${fo.toFixed(1)}px"></i>
        <span>🎵 ${esc(nm)} · %${Math.round(m.seviye * 100)}</span><b class="zt-h r" data-edge="r"></b></div></div>`;
  }
  for (const [k, ic, l] of ZT_AUDIO) if ((d[k] || []).length) rows += lanes(k, ic, l, d[k]);
  rows += `<div class="zt-ph" id="ztPh"><i></i></div>`;
  inner.innerHTML = rows;
  ztProp();
  ztPlayhead();
}

// ------------------------------------------------------------------ oynatma çizgisi
function ztTime() {
  if (window.LIVE && LIVE.on) return LIVE.t;
  if (typeof playingPrev === "function" && playingPrev()) return $("#player").currentTime;
  return ZT.tLast || 0;
}
function ztPlayhead() {
  const h = $("#ztPh");
  if (!h || !S.edit) return;
  const t = ztTime();
  h.style.left = (ZT.labelW + t * ZT.pps) + "px";
  const tm = $("#ztTime");
  if (tm) tm.textContent = `${fmtT(t)} / ${fmtT(ztT())}`;
  const pb = $("#zt .zt-play");
  if (pb) pb.textContent = (window.LIVE && LIVE.on && LIVE.playing) || (playingPrev() && !$("#player").paused) ? "❚❚" : "▶";
  if (ZT.regPlay && ZT.reg && window.LIVE && LIVE.on && LIVE.playing && LIVE.t >= ZT.reg[1]) {
    if (ZT.regLoop) lvSeek(ZT.reg[0]); else { lvPause(); ZT.regPlay = false; }
  }
  // oynarken çizgi görünür kalsın
  if (window.LIVE && LIVE.on && LIVE.playing && !ZT.drag) {
    const sc = $("#ztScroll"), x = ZT.labelW + t * ZT.pps;
    if (x > sc.scrollLeft + sc.clientWidth - 40 || x < sc.scrollLeft + ZT.labelW) sc.scrollLeft = x - ZT.labelW - 40;
  }
}
function ztSeek(t) {
  t = Math.max(0, Math.min(ztT(), t));
  ZT.tLast = t;
  if (window.LIVE && LIVE.on) lvSeek(t);
  else if (playingPrev()) $("#player").currentTime = t;
  else lvStart(t);
  ztPlayhead();
}

// ------------------------------------------------------------------ yapışma (snap)
function ztSnapPts(skip) {
  const d = ed(), pts = [0, ztT(), ztTime()];
  S.edit.klipler.forEach(c => pts.push(c.bas, c.bas + c.uzunluk));
  for (const [k] of [...ZT_ROWS, ...ZT_AUDIO]) (d[k] || []).forEach((it, i) => {
    if (skip && skip.kind === k && skip.i === i) return;
    const g = lyGeom(k, it, ztT()); pts.push(g.a, g.b);
  });
  if (ZT.ritim && ZT.showBeats) pts.push(...ZT.ritim.vuruslar);
  return pts;
}
function ztSnap(t, pts) {
  if (!ZT.snap || !pts) return t;
  const tol = 7 / ZT.pps;
  let best = t, bd = tol;
  for (const p of pts) { const dd = Math.abs(p - t); if (dd < bd) { bd = dd; best = p; } }
  return best;
}

// ------------------------------------------------------------------ fare
function ztXT(e) {
  const sc = $("#ztScroll"), r = sc.getBoundingClientRect();
  return (e.clientX - r.left + sc.scrollLeft - ZT.labelW) / ZT.pps;
}
function ztDown(e) {
  if (e.button !== 0 || !S.edit) return;
  const t = ztXT(e);
  if (e.target.closest(".zt-lab") || e.target.closest("button")) return;
  const beat = e.target.closest("[data-beat]");
  if (beat) { ZT.sel = {kind: "beat", t: +beat.dataset.beat}; ztSeek(+beat.dataset.beat); ztDraw(); return; }
  const silEl = e.target.closest("[data-sil]");
  if (silEl) { const k = +silEl.dataset.sil; ZT.sessizSec.has(k) ? ZT.sessizSec.delete(k) : ZT.sessizSec.add(k); ZT.sel = {kind: "sessiz"}; ztDraw(); return; }
  const row = e.target.closest(".zt-row");
  if (row && row.dataset.lane === "ruler") {
    e.preventDefault();
    ZT.drag = {mode: e.shiftKey ? "reg" : "seek", t0: Math.max(0, t)};
    if (!e.shiftKey) ztSeek(t);
    return;
  }
  const el = e.target.closest("[data-kind]");
  if (!el) {                                       // boş yere tıkla → o ana git, seçimi kaldır
    if (t >= 0) ztSeek(t);
    if (ZT.sel) { ZT.sel = null; ztDraw(); }
    return;
  }
  e.preventDefault();
  const kind = el.dataset.kind, i = +el.dataset.i, edge = e.target.dataset.edge || "m";
  ZT.drag = {mode: "item", kind, i, edge, el, x0: e.clientX, t0: t, moved: false, pts: ztSnapPts({kind, i})};
}
function ztMove(e) {
  const D = ZT.drag;
  if (!D) return;
  const t = ztXT(e);
  if (D.mode === "seek") { ztSeek(t); return; }
  if (D.mode === "reg") {
    const a = Math.max(0, Math.min(D.t0, t)), b = Math.min(ztT(), Math.max(D.t0, t));
    ZT.reg = b - a > 0.1 ? [ztR2(a), ztR2(b)] : null;
    ztDraw(); return;
  }
  const dx = e.clientX - D.x0;
  if (!D.moved && Math.abs(dx) < 4) return;
  D.moved = true;
  const dt = dx / ZT.pps, P = ZT.pps, X = x => ZT.labelW + x * P;
  D.el.classList.add("drag");
  const T = ztT();
  if (D.kind === "klip") {
    const c = S.edit.klipler[D.i];
    if (D.edge === "m") { D.el.style.transform = `translateX(${dx}px)`; D.el.style.zIndex = 5; D.dt = dt; return; }
    if (D.edge === "l") {
      const na = Math.min(c.bas + c.uzunluk - 0.2, c.bas + dt);
      D.el.style.left = X(na) + "px"; D.el.style.width = Math.max(2, (c.bas + c.uzunluk - na) * P) + "px"; D.dt = na - c.bas;
    } else {
      const nb = Math.max(c.bas + 0.2, ztSnap(c.bas + c.uzunluk + dt, D.pts));
      D.el.style.width = Math.max(2, (nb - c.bas) * P) + "px"; D.dt = nb - (c.bas + c.uzunluk);
    }
    $("#etLabel").textContent = `${D.i + 1}. klip · ${fmtT(c.uzunluk + (D.edge === "l" ? -D.dt : D.dt))}`;
    return;
  }
  if (D.kind === "cap") return;
  let g;
  if (D.kind === "muzik") { const m = ed().muzik; g = {a: m.giris, b: m.son > m.giris ? Math.min(T, m.son) : T, rs: true}; }
  else g = lyGeom(D.kind, ed()[D.kind][D.i], T);
  const len = g.b - g.a;
  let a = g.a, b = g.b;
  if (D.edge === "m") { a = Math.max(0, Math.min(T - Math.min(len, 0.2), ztSnap(g.a + dt, D.pts))); const a2 = ztSnap(g.b + dt, D.pts) - len; if (Math.abs(a2 - (g.a + dt)) < Math.abs(a - (g.a + dt))) a = Math.max(0, a2); b = a + len; }
  else if (D.edge === "l") a = Math.max(0, Math.min(g.b - 0.1, ztSnap(g.a + dt, D.pts)));
  else b = Math.max(g.a + 0.1, Math.min(T, ztSnap(g.b + dt, D.pts)));
  D.a = a; D.b = b;
  D.el.style.left = X(a) + "px"; D.el.style.width = Math.max(2, (Math.min(T, b) - a) * P) + "px";
  $("#etLabel").textContent = `${fmtT(a)} – ${fmtT(Math.min(T, b))}`;
}
function ztUp(e) {
  const D = ZT.drag;
  if (!D) return;
  ZT.drag = null;
  if (D.mode === "seek") return;
  if (D.mode === "reg") { ztDraw(); if (ZT.reg) addMsg("bot", `◼ Bölge seçildi: ${fmtT(ZT.reg[0])} – ${fmtT(ZT.reg[1])}. Üstteki ◼ Bölge ile sadece bu kısmı oynat.`); return; }
  const d = ed();
  if (!D.moved) {                                         // tıklama: seç
    const same = ZT.sel && ZT.sel.kind === D.kind && ZT.sel.i === D.i;
    ZT.sel = {kind: D.kind, i: D.i};
    if (D.kind === "klip") { S.edClip = D.i; if (!same) { renderEdInspector(); } }
    else if (typeof S.lySel !== "undefined" && ZT_ROWS.concat(ZT_AUDIO).some(r => r[0] === D.kind)) S.lySel = {kind: D.kind, i: D.i};
    const t = D.kind === "klip" ? S.edit.klipler[D.i].bas + 0.01 : D.kind === "muzik" ? d.muzik.giris
      : D.kind === "cap" ? ZT.capLines.list[D.i].bas : lyGeom(D.kind, d[D.kind][D.i], ztT()).a;
    if (!same) ztSeek(Math.max(D.t0, t) > t + 0.05 && D.kind !== "klip" ? D.t0 : t);
    ztDraw();
    return;
  }
  const r2 = ztR2;
  if (D.kind === "klip") return ztClipCommit(D);
  if (D.kind === "muzik") {
    const m = d.muzik, T = ztT(), olds = m.son > m.giris ? Math.min(T, m.son) : T;
    if (D.edge === "m") { const sh = D.a - m.giris; m.giris = r2(D.a); if (m.son) m.son = r2(m.son + sh); }
    else if (D.edge === "l") { const sh = D.a - m.giris; m.bas = r2(Math.max(0, m.bas + sh)); m.giris = r2(D.a); if (!m.son) m.son = 0; }
    else m.son = D.b >= T - 0.05 ? 0 : r2(D.b);
    if (m.son && m.son <= m.giris + 0.2) m.son = 0;
    void olds;
    return edQueueSave(D.edge === "l" ? `Müziğin başı kırpıldı (${fmtT(m.bas)})` : D.edge === "r" ? "Müziğin bitişi değişti" : `Müzik taşındı (${fmtT(m.giris)})`);
  }
  const it = d[D.kind][D.i];
  if (D.kind === "sesefektler") {
    if (D.edge === "r") it.sure = r2(Math.max(0.1, D.b - it.zaman));
    else if (D.edge === "l") { const nl = (it.sure || sfxLen(it.ad)) - (D.a - it.zaman); it.zaman = r2(D.a); it.sure = r2(Math.max(0.1, nl)); }
    else it.zaman = r2(D.a);
  } else if (D.kind === "ses_anahtar") it.zaman = r2(D.a);
  else {
    const g = lyGeom(D.kind, it, ztT());
    it.bas = r2(D.a);
    if (g.rs && !(g.open && D.edge !== "r")) it.son = r2(Math.min(ztT(), D.b));
    if (it.iz && D.edge === "m") { it.iz.an = r2(it.iz.an + (D.a - g.a)); }
  }
  edQueueSave(`Zamanı değişti: ${lyName(D.kind, it).slice(0, 30)} @ ${fmtT(D.a)}`, {kaydir: false});
}
function ztClipCommit(D) {
  const list = ed().klipler, c = S.edit.klipler[D.i], sc = list[D.i];
  if (D.edge === "m") {
    const center = c.bas + c.uzunluk / 2 + (D.dt || 0);
    let to = 0;
    S.edit.klipler.forEach((o, j) => { if (j !== D.i && o.bas + o.uzunluk / 2 < center) to++; });
    if (to === D.i) return ztDraw();
    const item = list.splice(D.i, 1)[0];
    list.splice(to, 0, item);
    if (to === 0 && list[1]) { list[0].gecis = "kesme"; }
    S.edClip = to; ZT.sel = {kind: "klip", i: to};
    return edQueueSave(`Klip taşındı: ${D.i + 1}. → ${to + 1}.`);
  }
  const dt = D.dt || 0;
  if (Math.abs(dt) < 0.02) return ztDraw();
  if (sc.kare >= 0) { sc.kare_sure = ztR2(Math.max(0.3, sc.kare_sure + (D.edge === "l" ? -dt : dt))); return edQueueSave("Donmuş kare süresi"); }
  const hz = sc.hiz || 1, dur = c.sure, k = sc.kes, end = k.son > k.bas ? k.son : dur;
  const fromStart = (D.edge === "l") !== !!sc.ters;          // tersten oynayan klipte sol kenar kaynağın sonudur
  const ds = (D.edge === "l" ? dt : -dt) * hz;               // kaynakta kesilen (+) / geri açılan (-) saniye
  if (fromStart) k.bas = ztR2(Math.max(0, Math.min(end - 0.2, k.bas + ds)));
  else { const ne = Math.max(k.bas + 0.2, Math.min(dur, end - ds)); k.son = ne >= dur - 0.02 ? 0 : ztR2(ne); }
  edQueueSave(`${D.i + 1}. klip kırpıldı (${D.edge === "l" ? "baş" : "son"})`);
}

// ------------------------------------------------------------------ araç çubuğu
async function ztClick(e) {
  const b = e.target.closest("[data-zt]");
  const gb = e.target.closest("[data-gecis]");
  if (gb) { ZT.sel = {kind: "gecis", i: +gb.dataset.gecis}; ztSeek(S.edit.klipler[+gb.dataset.gecis].bas); ztDraw(); return; }
  const pa = e.target.closest("[data-zp]");
  if (pa) return ztPropAction(pa.dataset.zp, pa);
  if (!b) return;
  const a = b.dataset.zt, d = ed();
  if (a === "oynat") {
    if (window.LIVE && LIVE.on) lvToggle(); else if (playingPrev()) { const p = $("#player"); p.paused ? p.play() : p.pause(); } else { lvStart(ztTime()); lvPlay(); }
  } else if (a === "geri5" || a === "ileri5") ztSeek(ztTime() + (a === "geri5" ? -5 : 5));
  else if (a === "snap") { ZT.snap = !ZT.snap; localStorage.setItem("ztSnap", ZT.snap ? "1" : "0"); b.classList.toggle("on", ZT.snap); }
  else if (a === "sigdir") { ZT.fit = true; ztSetPps(0); }
  else if (a === "yakin" || a === "uzak") ztSetPps(ZT.pps * (a === "yakin" ? 1.5 : 0.67));
  else if (a === "bolge") {
    if (!ZT.reg) return addMsg("bot", "◼ Önce Shift'e basılı tutup cetvelde (en üst satır) sürükleyerek bir bölge seç.");
    ZT.regPlay = true; ZT.regLoop = e.shiftKey; lvStart(ZT.reg[0]); lvSeek(ZT.reg[0]); lvPlay();
  } else if (a === "bol") {
    const t = ztTime();
    edOp("/api/edit/bol", {zaman: t});
  } else if (a === "bas" || a === "son") ztTrimTo(a);
  else if (a === "sil") ztDelete();
  else if (a === "kopya") ztCopy();
  else if (a === "caplines") ztLoadCaps();
  else if (a === "sessiz") ztSilenceScan();
  else if (a === "ritim") ztBeatScan();
}
function ztTrimTo(which) {
  const s = ZT.sel, t = ztR2(ztTime()), d = ed();
  if (!s) return addMsg("bot", "Önce zaman çizelgesinde bir klip ya da öğe seç.");
  if (s.kind === "klip") {
    const c = S.edit.klipler[s.i];
    if (t <= c.bas || t >= c.bas + c.uzunluk) return addMsg("bot", "Oynatma çizgisi seçili klibin içinde olmalı.");
    return ztClipCommit({i: s.i, edge: which === "bas" ? "l" : "r", dt: which === "bas" ? t - c.bas : t - (c.bas + c.uzunluk)});
  }
  const it = d[s.kind] && d[s.kind][s.i];
  if (!it) return;
  if (s.kind === "sesefektler") { if (which === "bas") it.zaman = t; else it.sure = ztR2(Math.max(0.1, t - it.zaman)); }
  else if ("bas" in it) { if (which === "bas") { it.bas = t; if (it.son && it.son <= t) it.son = ztR2(t + 1); } else if (t > it.bas) it.son = t; }
  edQueueSave(which === "bas" ? "Başlangıç = oynatma çizgisi" : "Bitiş = oynatma çizgisi", {kaydir: false});
}
function ztDelete() {
  const s = ZT.sel, d = ed();
  if (!s) return false;
  if (s.kind === "klip") { ZT.sel = null; edRemoveClip(s.i); return true; }
  if (s.kind === "gecis") { d.klipler[s.i].gecis = "kesme"; ZT.sel = null; edQueueSave("Geçiş kaldırıldı"); return true; }
  if (s.kind === "muzik") { d.muzik.dosya = ""; ZT.sel = null; edQueueSave("Müzik kaldırıldı"); return true; }
  if (s.kind === "cap") { ztCapDelete(s.i); return true; }
  if (s.kind === "beat" || s.kind === "sessiz") return false;
  const list = d[s.kind];
  if (!list || !list[s.i]) return false;
  const nm = lyName(s.kind, list[s.i]);
  list.splice(s.i, 1);
  ZT.sel = null; S.lySel = null;
  edQueueSave(`Silindi: ${nm.slice(0, 30)}`, {kaydir: false});
  return true;
}
function ztCopy() {
  const s = ZT.sel, d = ed();
  if (!s) return;
  if (s.kind === "klip") { const c = JSON.parse(JSON.stringify(d.klipler[s.i])); c.id = ""; d.klipler.splice(s.i + 1, 0, c); return edQueueSave(`${s.i + 1}. klip kopyalandı`); }
  const list = d[s.kind];
  if (!list || !list[s.i]) return;
  const c = JSON.parse(JSON.stringify(list[s.i])), g = lyGeom(s.kind, c, ztT()), sh = g.b - g.a + 0.1;
  if ("zaman" in c) c.zaman = ztR2(c.zaman + sh); else { c.bas = ztR2(c.bas + sh); if (c.son) c.son = ztR2(c.son + sh); }
  list.push(c);
  edQueueSave("Kopyalandı: " + lyName(s.kind, c).slice(0, 30), {kaydir: false});
}
function ztKey(e) {
  if (S.mode !== "duzenle" || !S.edit || !$("#zt")) return;
  const tg = e.target;
  if (tg && (tg.tagName === "INPUT" || tg.tagName === "TEXTAREA" || tg.tagName === "SELECT" || tg.isContentEditable)) return;
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if ((e.key === "Delete" || e.key === "Backspace") && ZT.sel && ZT.sel.kind !== "beat") { if (ztDelete()) { e.preventDefault(); e.stopImmediatePropagation(); } return; }
  if (e.key === "s" || e.key === "S") { e.preventDefault(); e.stopImmediatePropagation(); edOp("/api/edit/bol", {zaman: ztTime()}); return; }
  if (e.key === "[" || e.key === "]") { e.preventDefault(); e.stopImmediatePropagation(); ztTrimTo(e.key === "[" ? "bas" : "son"); return; }
  if (e.key === "Escape" && ZT.sel) { ZT.sel = null; ztDraw(); }
}
function ztInput(e) {
  if (e.target.id === "ztZoom") {
    const fit = ztFitPps(), v = +e.target.value / 100;
    ZT.pps = fit * Math.pow(Math.max(1.01, 400 / fit), v); ZT.fit = v === 0; ztDraw();
    return;
  }
  const k = e.target.dataset.zk;
  if (!k) return;
  const out = e.target.parentElement.querySelector(".val");
  if (out) out.textContent = (+e.target.value).toFixed(e.target.step < 1 ? 2 : 0);
}
function ztChange(e) {
  const k = e.target.dataset.zk;
  if (!k) return;
  let v = e.target.type === "checkbox" ? e.target.checked : e.target.type === "range" || e.target.type === "number" ? +e.target.value : e.target.value;
  const s = ZT.sel, d = ed();
  const it = s.kind === "muzik" ? d.muzik : s.kind === "klip" || s.kind === "gecis" ? d.klipler[s.i] : (d[s.kind] || [])[s.i];
  if (!it) return;
  if (k.startsWith("iz.")) { if (!it.iz) return; it.iz[k.slice(3)] = v; }
  else it[k] = v;
  if (s.kind === "yazilar" && k === "hazir" && S.cat?.yazi_hazir?.[v]) { delete it.hazir; Object.assign(it, S.cat.yazi_hazir[v][1]); }
  edQueueSave(null, {kaydir: s.kind === "klip" || s.kind === "gecis"});
}

// ------------------------------------------------------------------ seçilenin ayarları (alt panel)
const zsel = (k, label, opts, v) => `<label class="zp"><span>${label}</span><select data-zk="${k}">${optList(opts, v)}</select></label>`;
const zrng = (k, label, a, b, st, v) => `<label class="zp"><span>${label}</span><input type="range" data-zk="${k}" min="${a}" max="${b}" step="${st}" value="${v}"><span class="val">${(+v).toFixed(st < 1 ? 2 : 0)}</span></label>`;
const zchk = (k, label, v) => `<label class="zp chk"><input type="checkbox" data-zk="${k}" ${v ? "checked" : ""}> ${label}</label>`;
const ztxt = (k, label, v, ph = "") => `<label class="zp wide"><span>${label}</span><input type="text" data-zk="${k}" value="${esc(v)}" placeholder="${esc(ph)}"></label>`;
function ztProp() {
  const box = $("#ztProp");
  if (!box) return;
  const s = ZT.sel, d = ed(), cat = S.cat || {};
  let h = "";
  if (!s) {
    h = ZT.sessiz ? ztSilencePanel() : ZT.ritim ? `<span class="hint">🥁 ${ZT.ritim.bpm ? ZT.ritim.bpm + " BPM · " : ""}${ZT.ritim.vuruslar.length} vuruş, ${ZT.ritim.droplar.length} drop, ${ZT.ritim.sahneler.length} sahne değişimi işaretlendi. Bir vuruşa tıkla → orada böl / geçiş / efekt. Öneriler sağdaki ✨ Rüzo › Ritim panelinde.</span> <button class="ghost sm" data-zp="ritimgizle">İşaretleri gizle</button>`
      : `<span class="hint">Tıkla → seç · sürükle → taşı · kenar → kırp · Delete → sil · S → böl · Shift+cetvel → bölge · Ctrl+tekerlek → yakınlaştır</span>`;
  } else if (s.kind === "klip") {
    const c = d.klipler[s.i], ci = S.edit.klipler[s.i];
    if (!c) return (box.innerHTML = "");
    h = `<b>${c.hook ? "🪝 " : "🎬 "}${s.i + 1}. klip</b><span class="hint">${esc(ci.ad)} · ${fmtT(ci.uzunluk)}</span>`
      + (c.kare >= 0 ? zrng("kare_sure", "Süre", 0.3, 10, 0.1, c.kare_sure)
        : zrng("hiz", "Hız", 0.25, 4, 0.05, c.hiz) + zsel("rampa", "Rampa", [["yok", "Sabit"], ...Object.entries(cat.rampalar || {})], c.rampa)
          + zrng("seviye", "Ses", 0, 2, 0.05, c.seviye ?? 1) + zchk("ters", "⏪ Ters", c.ters) + zchk("sessiz", "🔇 Sessiz", c.sessiz)
          + zsel("hareket", "Kamera", [["yok", "Yok"], ...Object.entries(cat.hareketler || {})], c.hareket))
      + `<button class="ghost sm" data-zp="bol">✂ Böl</button><button class="ghost sm" data-zp="dondur">⏸ Dondur</button><button class="ghost sm" data-zt="kopya">⧉</button><button class="ghost sm danger" data-zt="sil">🗑</button>`;
  } else if (s.kind === "gecis") {
    const c = d.klipler[s.i];
    if (!c) return (box.innerHTML = "");
    h = `<b>✦ ${s.i}→${s.i + 1}. klip geçişi</b>` + `<div class="chips">${ED_OPT.gecis.map(([o, l]) => `<button class="chip ${o === c.gecis ? "on" : ""}" data-zp="gecis" data-v="${o}">${l}</button>`).join("")}</div>`
      + zrng("gecis_suresi", "Süre", 0.1, 2, 0.05, c.gecis_suresi) + `<button class="ghost sm danger" data-zt="sil">Geçişi kaldır</button>`;
  } else if (s.kind === "muzik") {
    const m = d.muzik;
    const mus = [...S.edit.muzikler.filter(x => !x.kutuphane).map(x => [x.yol, "📁 " + x.ad]), ...(cat.muzik || []).map(x => [x.anahtar, "🎼 " + x.ad])];
    h = `<b>🎵 Müzik</b>` + zsel("dosya", "Parça", mus, m.dosya) + zrng("seviye", "Ses", 0, 2, 0.05, m.seviye)
      + `<label class="zp"><span>Parçanın kaçıncı sn'sinden</span><input type="number" data-zk="bas" min="0" step="0.5" value="${m.bas}"></label>`
      + zrng("fade_giris", "Fade in", 0, 10, 0.1, m.fade_giris) + zrng("fade_cikis", "Fade out", 0, 10, 0.1, m.fade_cikis)
      + `<button class="ghost sm" data-zp="mzdinle">${S.mzPlaying === m.dosya ? "■" : "▶"} Dinle</button><button class="ghost sm" data-zp="mzsona">Videoya sığdır</button><button class="ghost sm danger" data-zt="sil">🗑</button>`;
  } else if (s.kind === "sesefektler") {
    const it = d.sesefektler[s.i];
    if (!it) return (box.innerHTML = "");
    const opts = (cat.yerlesik || []).map(x => [x.anahtar, `${x.kategori} · ${x.ad}`]);
    if (!opts.some(o => o[0] === it.ad)) opts.unshift([it.ad, it.ad.split("/").pop()]);
    h = `<b>🔔 Ses efekti</b>` + zsel("ad", "Ses", opts, it.ad) + zrng("seviye", "Ses düzeyi", 0, 3, 0.05, it.seviye)
      + zrng("sure", "Uzunluk (0 = tamamı)", 0, Math.max(4, sfxLen(it.ad)), 0.05, it.sure || 0)
      + `<button class="ghost sm" data-zp="sfxdinle">▶ Dinle</button><button class="ghost sm" data-zt="kopya">⧉</button><button class="ghost sm danger" data-zt="sil">🗑</button>`;
  } else if (s.kind === "yazilar") {
    const y = d.yazilar[s.i];
    if (!y) return (box.innerHTML = "");
    const hz = Object.entries(cat.yazi_hazir || {}).map(([k, v]) => [k, v[0]]);
    h = `<b>🅣 Yazı</b>` + ztxt("metin", "Metin", y.metin)
      + zsel("hazir", "Hazır stil", [["", "— seç —"], ...hz], "")
      + zsel("stil", "Görünüm", Object.entries(cat.yazi_stilleri || {kontur: "Konturlu"}), y.stil)
      + zsel("font", "Yazı tipi", Object.entries(cat.fontlar || {arial_kalin: "Arial kalın"}), y.font)
      + zsel("renk", "Renk", colorOpts(y.renk), y.renk) + zsel("kenar", "Kenar", colorOpts(y.kenar || "siyah"), y.kenar || "siyah")
      + zsel("arka", "Arka", [["", "Yok"], ...colorOpts(y.arka || "")], y.arka || "")
      + zrng("boyut", "Boyut", 20, 220, 1, y.boyut) + zrng("kalinlik", "Kalınlık", 0, 3, 0.1, y.kalinlik ?? 1)
      + zchk("golge", "Gölge", y.golge) + zchk("buyuk_harf", "BÜYÜK HARF", y.buyuk_harf)
      + zsel("konum", "Konum", Object.entries(cat.yazi_konumlari || {orta: "orta"}), y.konum)
      + zsel("animasyon", "Giriş", Object.entries(cat.animasyonlar || {yok: "Sade"}), y.animasyon)
      + zsel("cikis", "Çıkış", Object.entries(cat.cikis_animasyonlari || {yok: "Yok"}), y.cikis || "yok")
      + ztTrackHtml(y) + `<button class="ghost sm" data-zt="kopya">⧉</button><button class="ghost sm danger" data-zt="sil">🗑</button>`;
  } else if (s.kind === "cikartmalar" || s.kind === "katmanlar") {
    const it = d[s.kind][s.i];
    if (!it) return (box.innerHTML = "");
    h = `<b>${s.kind === "cikartmalar" ? "😀 " + esc(stkName(it.ad)) : "🖼 " + esc(it.yol.split("/").pop())}</b>`
      + zrng("boyut", "Boyut", s.kind === "cikartmalar" ? 5 : 10, s.kind === "cikartmalar" ? 90 : 100, 1, it.boyut)
      + (s.kind === "cikartmalar" ? zsel("animasyon", "Animasyon", [["pop", "Pop"], ["zipla", "Zıpla"], ["salla", "Salla"], ["yok", "Sabit"]], it.animasyon) + (it.ad === "konusma" ? ztxt("metin", "Balon", it.metin) : "")
        : zrng("opaklik", "Opaklık", 0.1, 1, 0.05, it.opaklik) + zchk("yesil_ekran", "Yeşil ekran", it.yesil_ekran) + zchk("sessiz", "Sessiz", it.sessiz))
      + ztTrackHtml(it) + `<button class="ghost sm" data-zt="kopya">⧉</button><button class="ghost sm danger" data-zt="sil">🗑</button>`;
  } else if (s.kind === "efektler") {
    const it = d.efektler[s.i];
    if (!it) return (box.innerHTML = "");
    h = `<b>✨ ${esc((cat.efektler || {})[it.ad] || it.ad)}</b>` + zsel("ad", "Efekt", Object.entries(cat.efektler || {}), it.ad) + zrng("guc", "Güç", 0.2, 3, 0.1, it.guc)
      + `<button class="ghost sm" data-zt="kopya">⧉</button><button class="ghost sm danger" data-zt="sil">🗑</button>`;
  } else if (s.kind === "sansurler") {
    const it = d.sansurler[s.i];
    if (!it) return (box.innerHTML = "");
    h = `<b>🙈 Sansür${it.ad ? " · " + esc(it.ad) : ""}</b>` + zsel("tip", "Tip", Object.entries(cat.sansur_tipleri || {}), it.tip) + zchk("takip", "🎯 Nesneyi takip et", it.takip)
      + `<button class="ghost sm" data-zp="csciz">✏ Yeniden çiz</button><button class="ghost sm danger" data-zt="sil">🗑</button>`;
  } else if (s.kind === "ses_anahtar") {
    const it = d.ses_anahtar[s.i];
    if (!it) return (box.innerHTML = "");
    h = `<b>📈 Ses noktası · ${fmtT(it.zaman)}</b>` + zrng("seviye", "Seviye", 0, 3, 0.05, it.seviye) + `<button class="ghost sm danger" data-zt="sil">🗑</button>`;
  } else if (s.kind === "cap") {
    const l = ZT.capLines && ZT.capLines.list[s.i], a = d.altyazi;
    if (!l) return (box.innerHTML = "");
    const an = Object.entries(cat.altyazi_animasyonlari || {yok: "Yok"});
    h = `<b>💬 “${esc(l.metin)}”</b><span class="hint">${fmtT(l.bas)}–${fmtT(l.son)}</span>`
      + `<label class="zp"><span>Giriş</span><select data-zp-cap="giris">${optList([["", "Genel (" + ((cat.altyazi_animasyonlari || {})[a.giris] || a.giris) + ")"], ...an], (a.satirlar[l.k] || {}).giris || "")}</select></label>`
      + `<label class="zp"><span>Çıkış</span><select data-zp-cap="cikis">${optList([["", "Genel (" + ((cat.altyazi_animasyonlari || {})[a.cikis] || a.cikis) + ")"], ...an], (a.satirlar[l.k] || {}).cikis || "")}</select></label>`
      + `<button class="ghost sm" data-zp="capduz">✏ Kelimeleri düzenle</button><button class="ghost sm danger" data-zt="sil">🗑 Satırı sil</button>`;
  } else if (s.kind === "beat") {
    h = `<b>🥁 Vuruş · ${fmtT(s.t)}</b><span class="hint">Videoda hiçbir şey kendiliğinden değişmez; seçtiğin işlem uygulanır.</span>
      <button class="ghost sm" data-zp="beat" data-v="bol">✂ Bu vuruşta böl</button>
      <button class="ghost sm" data-zp="beat" data-v="flash">✦ Flash geçiş</button><button class="ghost sm" data-zp="beat" data-v="zoom">⊕ Zoom geçiş</button>
      <button class="ghost sm" data-zp="beat" data-v="efekt">💥 Zoom vuruşu efekti</button><button class="ghost sm" data-zp="beat" data-v="sfx">🔔 Bass drop sesi</button>`;
  }
  box.innerHTML = h;
  box.querySelectorAll("[data-zp-cap]").forEach(el => el.onchange = () => ztCapAnim(el.dataset.zpCap, el.value));
}
function ztTrackHtml(it) {
  if (!it.iz) return `<button class="ghost sm" data-zp="iz" title="Canlı önizlemede nesnenin etrafına kutu çiz; bu öğe nesneyle birlikte hareket eder">🎯 Nesneye yapıştır</button>`;
  return `<span class="zp-iz">🎯 Takipte</span>` + zrng("iz.hassas", "Hassasiyet", 0.5, 2.5, 0.1, it.iz.hassas ?? 1)
    + `<button class="ghost sm" data-zp="izdur" title="Takip oynatma çizgisinde dursun (öğe orada sabit kalır)">⏹ Burada dur${it.iz.dur ? " (" + fmtT(it.iz.dur) + ")" : ""}</button>`
    + `<button class="ghost sm" data-zp="izciz" title="Nesnenin etrafına yeniden kutu çiz">✏ Yeniden seç</button>`
    + `<button class="ghost sm" data-zp="izsil" title="Takibi kaldır, öğe sabit kalsın">✕ Takibi kaldır</button>`
    + `<span class="hint">Kayarsa: canlı önizlemede öğeyi o anda doğru yere sürükle → düzeltme eklenir${(it.iz_duz || []).length ? ` (${it.iz_duz.length} düzeltme)` : ""}.</span>`;
}
async function ztPropAction(a, el) {
  const s = ZT.sel, d = ed();
  if (a === "ritimgizle") { ZT.ritim = null; return ztDraw(); }
  if (a === "bol") return edOp("/api/edit/bol", {zaman: ztTime()});
  if (a === "dondur") return edOp("/api/edit/dondur", {zaman: ztTime(), sure: S.frzSn || 2});
  if (a === "gecis") { const c = d.klipler[s.i]; c.gecis = el.dataset.v; if (c.gecis !== "kesme" && (c.gecis_suresi || 0) < 0.1) c.gecis_suresi = 0.4; return edQueueSave("Geçiş: " + el.dataset.v); }
  if (a === "mzdinle") return playMusic(d.muzik.dosya);
  if (a === "mzsona") { d.muzik.giris = 0; d.muzik.son = 0; if ((d.muzik.fade_cikis || 0) < 1) d.muzik.fade_cikis = 1.5; return edQueueSave("Müzik videoya sığdırıldı"); }
  if (a === "sfxdinle") return playSfx(d.sesefektler[s.i].ad);
  if (a === "csciz") { lvStart(ztTime()); return lvDrawStart(s.i); }
  if (a === "capduz") { S.edTab = "yazi"; S.gClosed.delete("altyazi"); renderEdInspector(); return api("/api/edit/kelimeler", {yol: S.edit.kaynak}).then(watchEdJob); }
  if (a === "beat") return ztBeatAction(el.dataset.v, s.t);
  if (a === "iz" || a === "izciz") { lvStart(ztTime()); return lvAttachStart(s.kind, s.i); }
  if (a === "izsil") { const it = d[s.kind][s.i]; it.iz = null; it.iz_duz = []; return edQueueSave("Takip kaldırıldı", {kaydir: false}); }
  if (a === "izdur") { const it = d[s.kind][s.i]; it.iz.dur = it.iz.dur ? 0 : ztR2(ztTime()); return edQueueSave(it.iz.dur ? "Takip burada duruyor" : "Takip sonuna kadar", {kaydir: false}); }
  if (a === "silsec") { ZT.sessizSec = ZT.sessizSec.size === ZT.sessiz.length ? new Set() : new Set(ZT.sessiz.map((_, k) => k)); return ztDraw(); }
  if (a === "silonizle") return ztSilencePreview();
  if (a === "siluygula") return ztSilenceApply();
  if (a === "silkapat") { ZT.sessiz = null; ZT.sessizSec = new Set(); return ztDraw(); }
  if (a === "siltara") return ztSilenceScan();
  if (a === "silgit") { const x = ZT.sessiz[+el.dataset.v]; return ztSeek(Math.max(0, x.bas - 0.8)); }
}
async function ztBeatAction(v, t) {
  if (v === "sfx") { ed().sesefektler.push({ad: "bass_drop", zaman: ztR2(t), seviye: 1, sure: 0}); return edQueueSave(`${fmtT(t)} vuruşuna bass drop`, {kaydir: false}); }
  const item = v === "bol" ? {tur: "bol", zaman: t} : v === "efekt" ? {tur: "efekt", zaman: t, efekt: "zoom_vurus"} : {tur: "gecis_ekle", zaman: t, gecis: v, sure: 0.3};
  try { const r = await api("/api/edit/ritim_uygula", {yol: S.edit.kaynak, secilen: [item]}); applyEdit(r); addMsg("bot", r.mesaj); maybeAutoPrev(); }
  catch (e) { addMsg("bot", "⚠️ " + e.message); }
}

// ------------------------------------------------------------------ altyazı satırları
function ztLoadCaps() {
  api("/api/edit/kelimeler", {yol: S.edit.kaynak}).then(job => watchJob(job, "Altyazı satırları", res => {
    ZT.capLines = {kaynak: S.edit.kaynak, list: res.satirlar || []};
    S.kw = {kaynak: S.edit.kaynak, list: res.kelimeler};
    ztDraw();
    addMsg("bot", `💬 ${(res.satirlar || []).length} altyazı satırı zaman çizelgesinde. Bir satıra tıkla → giriş / çıkış animasyonu ya da sil.`);
  })).catch(e => addMsg("bot", "⚠️ " + e.message));
}
function ztCapDelete(k) {
  const l = ZT.capLines.list[k], kw = ed().altyazi.kelimeler;
  for (const key of l.anahtarlar) kw[key] = "";
  ZT.capLines.list.splice(k, 1);
  ZT.sel = null;
  edQueueSave(`Altyazı satırı silindi: “${l.metin.slice(0, 24)}”`, {kaydir: false});
}
function ztCapAnim(which, v) {
  const l = ZT.capLines.list[ZT.sel.i], sr = ed().altyazi.satirlar;
  const o = {...(sr[l.k] || {})};
  if (v) o[which] = v; else delete o[which];
  if (Object.keys(o).length) sr[l.k] = o; else delete sr[l.k];
  edQueueSave("Altyazı satırı animasyonu", {kaydir: false});
}

// ------------------------------------------------------------------ sessizlik (öneri → onay)
ZT.silAyar = JSON.parse(localStorage.getItem("silAyar") || '{"esik":0.5,"min_sure":0.45,"nefes":0.15}');
function ztSilenceScan() {
  const a = ZT.silAyar;
  api("/api/edit/sessizlik", {yol: S.edit.kaynak, ...a}).then(job => watchJob(job, "Sessizlik", res => {
    ZT.sessiz = res.sessizlik; ZT.sessizSec = new Set(res.sessizlik.map((_, k) => k)); ZT.sel = null;
    ztDraw();
    addMsg("bot", res.sessizlik.length ? `🔇 ${res.sessizlik.length} sessiz yer bulundu (toplam ${res.toplam} sn), kırmızıyla işaretlendi. HİÇBİRİ SİLİNMEDİ: istemediklerine tıklayıp bırak, ▶ ile dinle, sonra “Seçilenleri kes”.`
      : "🔇 Belirgin bir sessizlik bulunamadı. Eşiği artırıp yeniden tarayabilirsin.");
  })).catch(e => addMsg("bot", "⚠️ " + e.message));
}
function ztSilencePanel() {
  const a = ZT.silAyar, n = ZT.sessizSec.size, tot = ZT.sessiz.filter((_, k) => ZT.sessizSec.has(k)).reduce((x, s) => x + s.sure, 0);
  return `<b>🔇 Sessizlik önerileri</b><span class="hint">${ZT.sessiz.length} yer · seçili ${n} (${tot.toFixed(1)} sn)</span>
    <label class="zp"><span>Eşik</span><input type="range" id="silEsik" min="0" max="1" step="0.05" value="${a.esik}"><span class="val">${a.esik}</span></label>
    <label class="zp"><span>En kısa (sn)</span><input type="number" id="silMin" min="0.2" max="3" step="0.05" value="${a.min_sure}"></label>
    <label class="zp"><span>Nefes payı (sn)</span><input type="number" id="silNefes" min="0" max="0.6" step="0.05" value="${a.nefes}"></label>
    <button class="ghost sm" data-zp="siltara">↻ Yeniden tara</button><button class="ghost sm" data-zp="silsec">${n === ZT.sessiz.length ? "Hiçbiri" : "Hepsini seç"}</button>
    <button class="ghost sm" data-zp="silonizle" title="Seçili kısımların çevresini dinle">▶ Önizle</button>
    <button class="accent sm" data-zp="siluygula" ${n ? "" : "disabled"}>✂ Seçilenleri kes (${n})</button><button class="ghost sm" data-zp="silkapat">✕</button>
    <div class="zp-list">${ZT.sessiz.map((s, k) => `<span class="zp-sil ${ZT.sessizSec.has(k) ? "on" : ""}"><input type="checkbox" data-silk="${k}" ${ZT.sessizSec.has(k) ? "checked" : ""}><button class="lnk" data-zp="silgit" data-v="${k}">${fmtT(s.bas)} · ${s.sure} sn</button></span>`).join("")}</div>`;
}
document.addEventListener("change", e => {
  if (e.target.dataset && e.target.dataset.silk != null) { const k = +e.target.dataset.silk; e.target.checked ? ZT.sessizSec.add(k) : ZT.sessizSec.delete(k); ztDraw(); }
  if (["silEsik", "silMin", "silNefes"].includes(e.target.id)) {
    ZT.silAyar = {esik: +$("#silEsik").value, min_sure: +$("#silMin").value, nefes: +$("#silNefes").value};
    localStorage.setItem("silAyar", JSON.stringify(ZT.silAyar));
    ztSilenceScan();
  }
});
function ztSilencePreview() {
  const list = ZT.sessiz.filter((_, k) => ZT.sessizSec.has(k));
  if (!list.length) return;
  ZT.reg = [Math.max(0, list[0].bas - 1), Math.min(ztT(), list[0].son + 1)];
  ZT.regPlay = true; lvStart(ZT.reg[0]); lvSeek(ZT.reg[0]); lvPlay(); ztDraw();
  addMsg("bot", `▶ İlk seçili sessizliğin çevresi çalıyor (${fmtT(ZT.reg[0])}–${fmtT(ZT.reg[1])}). Kırmızı kısım kesilecek kısım.`);
}
async function ztSilenceApply() {
  const sec = ZT.sessiz.filter((_, k) => ZT.sessizSec.has(k)).map(s => ({klip: s.klip, a: s.a, b: s.b}));
  try {
    const r = await api("/api/edit/sessizlik_uygula", {yol: S.edit.kaynak, secilen: sec});
    ZT.sessiz = null; ZT.sessizSec = new Set();
    applyEdit(r); addMsg("bot", r.mesaj); maybeAutoPrev();
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
}

// ------------------------------------------------------------------ ritim
function ztBeatScan(cb) {
  api("/api/edit/ritim", {yol: S.edit.kaynak}).then(job => watchJob(job, "Ritim analizi", res => {
    ZT.ritim = res.ritim; ZT.showBeats = true; ztDraw();
    if (typeof ruzoBeats === "function") ruzoBeats(res.ritim);
    const r = res.ritim;
    addMsg("bot", r.muzik ? `🥁 ${r.bpm} BPM · ${r.vuruslar.length} vuruş, ${r.droplar.length} drop, ${r.sahneler.length} sahne değişimi işaretlendi. ${r.oneriler.length} öneri hazır (✨ Rüzo › Ritim). Hiçbir şey kendiliğinden değişmedi.`
      : `🎬 ${r.sahneler.length} sahne değişimi bulundu. Vuruşlar için önce bir müzik ekle.`);
    cb && cb(r);
  })).catch(e => addMsg("bot", "⚠️ " + e.message));
}

// ------------------------------------------------------------------ nesneye yapıştır (yazı / emoji / logo / ok / resim)
function lvAttachStart(kind, i) {
  const it = ed()[kind][i], t0 = ztTime(), b0 = it ? it.bas || 0 : 0, e0 = it && it.son > b0 ? it.son : 1e9;
  if (!LIVE.on) lvStart(t0);
  lvPause();
  if (t0 < b0 || t0 > e0) lvSeek(Math.min(b0 + 0.05, e0));     // kutu, öğenin göründüğü bir karede çizilsin
  LIVE.draw = {i: null, attach: {kind, i}};
  lvRefresh();
  $("#lvOv").classList.add("drawing");
  $("#lvDraw") && $("#lvDraw").classList.add("on");
  addMsg("bot", "🎯 Canlı önizlemede takip edilecek nesnenin etrafına bir kutu çiz. Öğe bu nesneyle birlikte hareket edecek (Esc → vazgeç).");
}

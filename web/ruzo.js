// Gorildev Edit · RÜZO SPECIAL, platform profilleri, hızlı komutlar, kurtarma, sorun bildir, bağlantıdan video
// Kural: yükleyince hiçbir şey kendiliğinden yapılmaz. Analiz → öneri → kullanıcı seçer → EDIT → izle → tek tek sil → aktar.

// =============================================================== RÜZO
S.rz = null;          // {kaynak, oneriler: [...], ayar}
S.rzRitim = null;     // {kaynak, ritim, sec: Set(id)}
const RZ_GECIS = [["karartma", "Kararma"], ["fade", "Fade"], ["flash", "Flash"], ["zoom", "Zoom"], ["kaydirma", "Kaydırma"], ["glitch", "Glitch"], ["kesme", "Kesme (yok)"]];
const rzOpts = (o, v) => optList(o, v);
const rzNum = (id, f, v, a, b, st) => `<input type="number" class="rz-n" data-rzf="${id}" data-f="${f}" min="${a}" max="${b}" step="${st}" value="${v}">`;

function ruzoHtml() {
  const cat = S.cat || {}, has = S.edit && S.edit.klipler.length;
  const R = S.rz && S.rz.kaynak === S.edit.kaynak ? S.rz : null;
  const applied = R && R.uygulandi;
  let h = grp("💎 RÜZO SPECIAL · Instagram / TikTok", `
    <div class="rz-steps">
      <div class="rz-step ${has ? "ok" : ""}"><b>1</b><span>Videoları ekle, alttaki zaman çizelgesinde kes ve sırala. <i>Yükleyince hiçbir şey otomatik yapılmaz.</i></span></div>
      <div class="rz-step ${R ? "ok" : ""}"><b>2</b><span>Yapay zeka videoyu inceler ve önerir.</span><button class="accent sm" data-rz="analiz" ${has ? "" : "disabled"}>🔍 Analiz et</button></div>
      <div class="rz-step ${R ? "ok" : ""}"><b>3</b><span>Önerileri incele: istemediklerinin işaretini kaldır, sürelerini / yazılarını değiştir.</span></div>
      <div class="rz-step ${applied ? "ok" : ""}"><b>4</b><span>EDIT'e bas: sadece işaretli öneriler uygulanır.</span><button class="primary sm rz-edit" data-rz="edit" ${R && !applied ? "" : "disabled"}>✂ EDIT</button></div>
      <div class="rz-step"><b>5</b><span>İzle; istemediğin geçişi, yazıyı, altyazı satırını zaman çizelgesinde seçip 🗑 / Delete ile tek tek sil. Sonra kaydet.</span>
        <button class="ghost sm" data-rz="izle" ${has ? "" : "disabled"}>▶ İzle</button><button class="ghost sm" data-rz="aktar" ${has ? "" : "disabled"}>💾 Aktar</button></div>
    </div>`, "ruzo");
  if (R) {
    const rows = R.oneriler.map(o => {
      const on = o.secili !== false, id = esc(o.id);
      let f = "";
      if (o.tur === "fade") f = `<div class="rz-f">🎞 Görüntü in ${rzNum(id, "giris", o.giris, 0, 5, 0.1)} out ${rzNum(id, "cikis", o.cikis, 0, 5, 0.1)}
        · 🔊 Ses in ${rzNum(id, "ses_giris", o.ses_giris, 0, 5, 0.1)} out ${rzNum(id, "ses_cikis", o.ses_cikis, 0, 5, 0.1)} sn</div>`;
      else if (o.tur === "kesim") f = `<div class="rz-f"><button class="lnk" data-rz="git" data-t="${o.zaman}">${fmtT(o.zaman)}</button>
        <select data-rzf="${id}" data-f="gecis">${rzOpts(RZ_GECIS, o.gecis)}</select> ${rzNum(id, "sure", o.sure, 0.1, 2, 0.05)} sn</div>`;
      else if (o.tur === "altyazi") f = `<div class="rz-f"><select data-rzf="${id}" data-f="stil">${rzOpts(Object.entries(cat.altyazi_stilleri || {}), o.stil)}</select>
        <select data-rzf="${id}" data-f="mod">${rzOpts(OPT.capmod, o.mod)}</select>
        <select data-rzf="${id}" data-f="giris" title="Giriş">${rzOpts(Object.entries(cat.altyazi_animasyonlari || {}).map(([k, v]) => [k, "Giriş: " + v]), o.giris)}</select>
        <select data-rzf="${id}" data-f="cikis" title="Çıkış">${rzOpts(Object.entries(cat.altyazi_animasyonlari || {}).map(([k, v]) => [k, "Çıkış: " + v]), o.cikis)}</select>
        <select data-rzf="${id}" data-f="konum">${rzOpts([["alt", "Altta"], ["orta", "Ortada"], ["ust", "Üstte"]], o.konum)}</select></div>`;
      else if (o.tur === "hook") f = `<div class="rz-f">Hangi an: <select data-rzf="${id}" data-f="aday">${(o.adaylar || []).map((a, k) => `<option value="${k}" ${a.klip === o.klip && a.a === o.a ? "selected" : ""}>${k ? "" : "⭐ "}${a.zaman != null ? fmtT(a.zaman) : (a.a + " sn")} · ${(a.b - a.a).toFixed(1)} sn</option>`).join("")}</select>
        <button class="ghost sm" data-rz="git" data-t="${o.zaman ?? 0}">▶ Bu anı izle</button></div>`;
      else if (o.tur === "baslik") f = `<div class="rz-f"><input class="rz-t" data-rzf="${id}" data-f="metin_yazi" value="${esc(o.metin_yazi)}" maxlength="80">
        <select data-rzf="${id}" data-f="stil">${rzOpts(Object.entries(cat.yazi_stilleri || {}), o.stil)}</select>
        <select data-rzf="${id}" data-f="renk">${rzOpts(colorOpts(o.renk), o.renk)}</select> ${rzNum(id, "son", o.son, 0.5, 10, 0.5)} sn</div>`;
      else if (o.tur === "kapak") f = `<div class="rz-f"><input class="rz-t" data-rzf="${id}" data-f="baslik" value="${esc(o.baslik)}" maxlength="80" placeholder="Kapak başlığı">
        <select data-rzf="${id}" data-f="renk">${rzOpts(RENK_OPT, o.renk)}</select></div>`;
      const ic = {fade: "◐", kesim: "●", altyazi: "💬", hook: "🪝", baslik: "🅣", kapak: "🖼"}[o.tur] || "•";
      return `<div class="rz-o ${on ? "" : "off"}"><label class="rz-c"><input type="checkbox" data-rzsel="${id}" ${on ? "checked" : ""}><span>${ic} ${esc(o.metin)}</span></label>${f}</div>`;
    }).join("");
    const nk = R.oneriler.filter(o => o.tur === "kesim").length;
    h += grp(`✨ Öneriler <span class="cnt">${R.oneriler.filter(o => o.secili !== false).length}/${R.oneriler.length}</span>`,
      `${applied ? `<div class="rz-done">✅ Uygulandı. Beğenmediğini zaman çizelgesinden tek tek sil ya da ↶ Geri al ile hepsini geri al.</div>` : ""}
      <div class="rz-bulk">${nk > 1 ? `<button class="ghost sm" data-rz="kesimhepsi">Tüm kesimler: aynı geçiş</button>` : ""}<button class="ghost sm" data-rz="hepsi">Hepsini seç / bırak</button></div>
      ${rows}<button class="primary full rz-edit" data-rz="edit" ${applied ? "disabled" : ""}>✂ EDIT · işaretli ${R.oneriler.filter(o => o.secili !== false).length} öneriyi uygula</button>`, "ruzooneri");
  }
  h += ruzoRitimHtml();
  // varsayılanlar
  const a = (S.rz && S.rz.ayar) || S.rzAyar || {};
  if (Object.keys(a).length) h += grp("⚙ RÜZO varsayılanları", `<div class="hint">Bundan sonraki her videoda bu değerlerle önerilir.</div>
    <div class="rz-grid">
      <label>Görüntü fade in<input type="number" data-rza="fade_giris" min="0" max="5" step="0.1" value="${a.fade_giris}"></label>
      <label>Görüntü fade out<input type="number" data-rza="fade_cikis" min="0" max="5" step="0.1" value="${a.fade_cikis}"></label>
      <label>Ses fade in<input type="number" data-rza="ses_giris" min="0" max="5" step="0.1" value="${a.ses_giris}"></label>
      <label>Ses fade out<input type="number" data-rza="ses_cikis" min="0" max="5" step="0.1" value="${a.ses_cikis}"></label>
      <label>Kesim geçişi<select data-rza="kesim_gecis">${rzOpts(RZ_GECIS, a.kesim_gecis)}</select></label>
      <label>Geçiş süresi<input type="number" data-rza="kesim_sure" min="0.1" max="2" step="0.05" value="${a.kesim_sure}"></label>
      <label>Altyazı stili<select data-rza="altyazi_stil">${rzOpts(Object.entries(cat.altyazi_stilleri || {}), a.altyazi_stil)}</select></label>
      <label>Altyazı girişi<select data-rza="altyazi_giris">${rzOpts(Object.entries(cat.altyazi_animasyonlari || {}), a.altyazi_giris)}</select></label>
      <label>Altyazı çıkışı<select data-rza="altyazi_cikis">${rzOpts(Object.entries(cat.altyazi_animasyonlari || {}), a.altyazi_cikis)}</select></label>
      <label>Altyazı konumu<select data-rza="altyazi_konum">${rzOpts([["alt", "Altta"], ["orta", "Ortada"], ["ust", "Üstte"]], a.altyazi_konum)}</select></label>
      <label>Hook süresi<input type="number" data-rza="hook_sure" min="1" max="5" step="0.5" value="${a.hook_sure}"></label>
      <label>Başlık stili<select data-rza="baslik_stil">${rzOpts(Object.entries(cat.yazi_stilleri || {}), a.baslik_stil)}</select></label>
    </div><button class="ghost full" data-rz="ayarkaydet">💾 Varsayılan olarak kaydet</button>`, "ruzoayar");
  return h;
}
function ruzoRitimHtml() {
  const has = S.edit && S.edit.klipler.length;
  const RR = S.rzRitim && S.rzRitim.kaynak === S.edit.kaynak ? S.rzRitim : null;
  return grp("🥁 Müzik ritmi + sahne eşleme", `<div class="hint">Vuruşları, drop'ları ve sahne değişimlerini bulur; kesimleri vuruşa oturtmayı, güçlü vuruşlara geçiş koymayı,
      müziğin drop'unu en çarpıcı ana denk getirmeyi ÖNERİR. Onaylamadan hiçbir şey değişmez. Vuruşlar zaman çizelgesinde de görünür; birine tıklayıp orada böl / geçiş koy.</div>
    <button class="accent full" data-rz="ritim" ${has ? "" : "disabled"}>🥁 Ritim ve sahneleri analiz et</button>
    ${RR ? (RR.ritim.oneriler.length ? `<div class="rz-list">${RR.ritim.oneriler.map(o => `<label class="rz-c"><input type="checkbox" data-rzr="${esc(o.id)}" ${RR.sec.has(o.id) ? "checked" : ""}><span>${esc(o.metin)}</span></label>`).join("")}</div>
      <button class="primary full" data-rz="ritimuygula">✓ Seçili ${RR.sec.size} öneriyi uygula</button>` : `<div class="hint">${RR.ritim.muzik ? "Kesimler zaten ritimle uyumlu, öneri yok." : "Vuruş önerileri için önce 🎵 Ses sekmesinden müzik ekle."}</div>`) : ""}`, "ruzoritim");
}
const rzTab = () => S.ruzo ? "ruzo" : "hizli";
api("/api/ruzo/ayar").then(a => { S.rzAyar = a; }).catch(() => {});

function rzFind(id) { return S.rz && S.rz.oneriler.find(o => o.id === id); }
document.addEventListener("change", e => {
  const t = e.target;
  if (!t.closest || !t.closest("#edInspector")) return;
  if (t.dataset.rzsel != null) { const o = rzFind(t.dataset.rzsel); if (o) { o.secili = t.checked; t.closest(".rz-o").classList.toggle("off", !t.checked); rzCount(); } return; }
  if (t.dataset.rzf != null) {
    const o = rzFind(t.dataset.rzf), f = t.dataset.f;
    if (!o) return;
    if (f === "aday") { const a = o.adaylar[+t.value]; Object.assign(o, {ci: a.ci, klip: a.klip, a: a.a, b: a.b, zaman: a.zaman}); return; }
    o[f] = t.type === "number" ? +t.value : t.value;
    if (o.tur === "baslik" && f === "metin_yazi") { const k = rzFind("kapak"); if (k && !k.elle) { k.baslik = t.value; renderEdInspector(); } }
    if (o.tur === "kapak" && f === "baslik") o.elle = true;
    return;
  }
  if (t.dataset.rzr != null) { t.checked ? S.rzRitim.sec.add(t.dataset.rzr) : S.rzRitim.sec.delete(t.dataset.rzr); renderEdInspector(); return; }
  if (t.dataset.rza != null) { const a = S.rz?.ayar || S.rzAyar; a[t.dataset.rza] = t.type === "number" ? +t.value : t.value; }
});
function rzCount() { const b = $$("#edInspector .rz-edit"); const n = S.rz.oneriler.filter(o => o.secili !== false).length; b.forEach(x => { if (x.classList.contains("full")) x.textContent = `✂ EDIT · işaretli ${n} öneriyi uygula`; }); }

document.addEventListener("click", async e => {
  const b = e.target.closest && e.target.closest("[data-rz]");
  if (!b || !b.closest("#edInspector")) return;
  const a = b.dataset.rz;
  if (a === "analiz") return rzAnaliz();
  if (a === "edit") return rzEdit();
  if (a === "izle") { ZT.reg = null; lvStart(0); lvSeek(0); return lvPlay(); }
  if (a === "aktar") { S.edTab = "aktar"; return renderEdInspector(); }
  if (a === "git") { const t = +b.dataset.t; return ztSeek(t); }
  if (a === "hepsi") { const all = S.rz.oneriler.every(o => o.secili !== false); S.rz.oneriler.forEach(o => o.secili = !all); return renderEdInspector(); }
  if (a === "kesimhepsi") { const first = S.rz.oneriler.find(o => o.tur === "kesim"); S.rz.oneriler.filter(o => o.tur === "kesim").forEach(o => { o.gecis = first.gecis; o.sure = first.sure; }); return renderEdInspector(); }
  if (a === "ritim") return ztBeatScan();
  if (a === "ritimuygula") return rzRitimUygula();
  if (a === "ayarkaydet") {
    try { S.rzAyar = await api("/api/ruzo/ayar", S.rz?.ayar || S.rzAyar); addMsg("bot", "💾 RÜZO varsayılanları kaydedildi. Bundan sonraki videolarda bu değerlerle önerilecek."); }
    catch (err) { addMsg("bot", "⚠️ " + err.message); }
  }
});
function rzAnaliz() {
  api("/api/edit/ruzo_analiz", {yol: S.edit.kaynak, ayar: S.rzAyar}).then(job => watchJob(job, "RÜZO analiz", res => {
    S.rz = {kaynak: S.edit.kaynak, ...res.ruzo};
    if (!S.ruzo) setMode("ruzo"); S.edTab = "ruzo"; S.gClosed.delete("ruzooneri"); renderEdInspector();
    addMsg("bot", `💎 RÜZO önerileri hazır (${res.ruzo.oneriler.length}). Videoda HİÇBİR ŞEY değişmedi. Sağda incele: istemediğinin işaretini kaldır, değerleri değiştir, sonra ✂ EDIT'e bas.`);
  })).catch(err => addMsg("bot", "⚠️ " + err.message));
}
async function rzEdit() {
  const sec = S.rz.oneriler.filter(o => o.secili !== false);
  if (!sec.length) return addMsg("bot", "Hiç öneri seçili değil.");
  try {
    const r = await api("/api/edit/ruzo_uygula", {yol: S.edit.kaynak, secilen: sec});
    S.rz.uygulandi = true;
    ZT.sessiz = null; ZT.sessizSec.clear(); ZT.sel = null;
    applyEdit(r); addMsg("bot", r.mesaj); renderEdInspector();
    if (r.is) watchEdJob(r.is);
    ZT.capLines = null;
    lvStart(0);
  } catch (err) { addMsg("bot", "⚠️ " + err.message); }
}
function ruzoBeats(r) {
  S.rzRitim = {kaynak: S.edit.kaynak, ritim: r, sec: new Set(r.oneriler.filter(o => o.tur !== "bol").map(o => o.id))};
  if (S.edTab === rzTab()) renderEdInspector();
}
async function rzRitimUygula() {
  const R = S.rzRitim, sec = R.ritim.oneriler.filter(o => R.sec.has(o.id));
  if (!sec.length) return addMsg("bot", "Hiç öneri seçilmedi.");
  try {
    const r = await api("/api/edit/ritim_uygula", {yol: S.edit.kaynak, secilen: sec});
    S.rzRitim = null; ZT.ritim = null; ZT.sessiz = null; ZT.sel = null; applyEdit(r); renderEdInspector(); addMsg("bot", r.mesaj); maybeAutoPrev();
  } catch (err) { addMsg("bot", "⚠️ " + err.message); }
}

// =============================================================== PLATFORM PROFİLLERİ (çoklu dışa aktarma)
S.prof = JSON.parse(localStorage.getItem("profiller") || "null") || {reels: {on: true}, tiktok: {on: true}, shorts: {on: false}, youtube: {on: false}};
function profHtml() {
  const P = (S.cat && S.cat.profiller) || {};
  const row = ([k, p]) => {
    const c = S.prof[k] || {};
    return `<div class="pf ${c.on ? "on" : ""}"><label class="rz-c"><input type="checkbox" data-pf="${k}" data-pff="on" ${c.on ? "checked" : ""}><b>${esc(p.ad)}</b></label>
      <select data-pf="${k}" data-pff="oran">${optList([["9:16", "9:16"], ["16:9", "16:9"], ["1:1", "1:1"], ["4:5", "4:5"]], c.oran || p.oran)}</select>
      <select data-pf="${k}" data-pff="fps" title="Kare hızı">${optList([["24", "24 fps"], ["25", "25 fps"], ["30", "30 fps"], ["50", "50 fps"], ["60", "60 fps"]], String(c.fps || p.fps))}</select>
      <input type="number" data-pf="${k}" data-pff="bitrate" min="1000" max="80000" step="500" value="${c.bitrate || p.bitrate}" title="Video bit hızı (kbps)"><span class="hint">kbps</span>
      <button class="ghost sm" data-pfprev="${k}" title="Bu platformda nasıl görüneceğini canlı önizlemede göster (güvenli alanlarla)">👁</button>
      <span class="hint pf-not">${esc(p.not || "")}</span></div>`;
  };
  const n = Object.values(S.prof).filter(x => x.on).length;
  return grp(`📱 Platformlara kaydet <span class="cnt">${n}</span>`, `<div class="hint">Her platform kendi oranı, FPS'i ve bit hızıyla ayrı MP4 olarak kaydedilir (ses 192 kbps AAC). Aynı anda birden çok seçebilirsin.</div>
    <div class="pf-list">${Object.entries(P).map(row).join("")}</div>
    <div class="row gap6"><button class="primary grow" data-pfgo="1" ${n ? "" : "disabled"}>💾 Seçili ${n} platform için kaydet</button>${LIVE.oranOverride ? `<button class="ghost" data-pfprev="">✕ Önizlemeden çık</button>` : ""}</div>`, "platform");
}
document.addEventListener("change", e => {
  const t = e.target;
  if (!t.dataset || t.dataset.pf == null) return;
  const k = t.dataset.pf, f = t.dataset.pff, c = S.prof[k] = S.prof[k] || {};
  c[f] = f === "on" ? t.checked : f === "oran" ? t.value : +t.value;
  localStorage.setItem("profiller", JSON.stringify(S.prof));
  if (f === "on") renderEdInspector();
});
document.addEventListener("click", async e => {
  const pv = e.target.closest && e.target.closest("[data-pfprev]");
  if (pv) {
    const k = pv.dataset.pfprev, P = (S.cat && S.cat.profiller) || {};
    if (!k) { LIVE.oranOverride = null; LIVE.safe = null; if (LIVE.on) lvRefresh(); renderEdInspector(); return; }
    LIVE.oranOverride = (S.prof[k] && S.prof[k].oran) || P[k].oran; LIVE.safe = k;
    lvStart(typeof ztTime === "function" ? ztTime() : 0); lvRefresh(); renderEdInspector();
    addMsg("bot", `👁 ${P[k].ad} önizlemesi (${LIVE.oranOverride}). Gri alanlar platformun düğmelerinin / yazılarının kapladığı yerler: önemli yazıları oraya koyma.`);
    return;
  }
  if (e.target.closest && e.target.closest("[data-pfgo]")) {
    const list = Object.entries(S.prof).filter(([, c]) => c.on).map(([k, c]) => ({profil: k, oran: c.oran, fps: c.fps, bitrate: c.bitrate}));
    try {
      const job = await api("/api/edit/coklu", {yol: S.edit.kaynak, ciktilar: list, kalite: ed().cikis.kalite === "taslak" ? "normal" : ed().cikis.kalite});
      watchEdJob({...job, tur: "duzenle"});
    } catch (err) { addMsg("bot", "⚠️ " + err.message); }
  }
});

// =============================================================== HIZLI KOMUT ÇİPLERİ + SON KOMUTU TEKRARLA
const CHIPS = [["✂ Şu anda böl", () => edOp("/api/edit/bol", {zaman: ztTime()})], ["🔇 Sessizlikleri bul", () => ztSilenceScan()],
  ["🥁 Ritim önerileri", () => { S.edTab = rzTab(); renderEdInspector(); ztBeatScan(); }], ["💎 RÜZO analiz", () => { if (!S.ruzo) setMode("ruzo"); S.edTab = "ruzo"; renderEdInspector(); rzAnaliz(); }],
  ["💬 Altyazı ekle", "altyazı ekle"], ["🎵 Müzik ekle", "müzik ekle"], ["📱 9:16 yap", "9:16 yap"], ["🐢 Ağır çekim", "ağır çekim yap"],
  ["🙈 Yüzü sansürle", "yüzü sansürle"], ["👁 Önizle", () => edRender(true)]];
function chipsDraw() {
  let box = $("#chips");
  if (!box) {
    box = document.createElement("div"); box.id = "chips"; box.className = "chips-row edit-only";
    $("#pane-asistan .chat-input").before(box);
    box.addEventListener("click", e => {
      const b = e.target.closest("[data-chip]");
      if (!b || !S.edit) return b && addMsg("bot", "Önce soldan bir video seç.");
      if (b.dataset.chip === "son") { const t = S.lastCmd || localStorage.getItem("sonKomut"); return t ? edSend(t) : addMsg("bot", "Henüz komut yazmadın."); }
      const c = CHIPS[+b.dataset.chip][1];
      typeof c === "function" ? c() : edSend(c);
    });
  }
  const last = S.lastCmd || localStorage.getItem("sonKomut");
  box.innerHTML = (last ? `<button class="chipq last" data-chip="son" title="Son komutu tekrarla: ${esc(last)}">⟳ ${esc(last.length > 26 ? last.slice(0, 26) + "…" : last)}</button>` : "")
    + CHIPS.map(([l], i) => `<button class="chipq" data-chip="${i}">${l}</button>`).join("");
}
const _origEdSend = edSend;
// son komut çipi her gönderimde yenilensin
document.addEventListener("click", e => { if (e.target.id === "btnSend") setTimeout(chipsDraw, 50); });
$("#chatText").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) setTimeout(chipsDraw, 50); });
chipsDraw();
void _origEdSend;

// =============================================================== SON ÇALIŞMAYI GERİ YÜKLE
async function recoverOffer() {
  try {
    const r = await api("/api/son_calisma");
    if (!r.var || (S.edit && S.edit.kaynak === r.yol)) return;
    const when = new Date(r.zaman * 1000).toLocaleString("tr-TR", {day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit"});
    const el = document.createElement("div");
    el.className = "msg bot recover";
    el.innerHTML = `<div class="bubble">${r.beklenmedik ? "⚠️ Uygulama geçen sefer beklenmedik şekilde kapanmış. Endişelenme, çalışman her değişiklikte otomatik kaydediliyordu.<br>" : "📂 "}Son çalışman: <b>${esc(r.ad)}</b> · ${fmtT(r.sure)} · ${when}
      <div class="row gap6" style="margin-top:6px"><button class="primary sm" id="btnRecover">↩ Kaldığın yerden devam et</button><button class="ghost sm" id="btnRecoverNo">Kapat</button></div></div>`;
    $("#chatLog").appendChild(el);
    $("#chatLog").scrollTop = 1e9;
    $("#btnRecover").onclick = async () => { if (S.mode !== "duzenle") setMode("duzenle"); await loadEdit(r.yol); el.remove(); addMsg("bot", "↩ Son çalışman açıldı. Tüm düzenlemelerin ve geri alma geçmişin yerinde."); };
    $("#btnRecoverNo").onclick = () => el.remove();
  } catch (e) {}
}
setTimeout(recoverOffer, 1200);

// =============================================================== SORUN BİLDİR
(function () {
  const box = document.createElement("div");
  box.className = "upd-box";
  box.innerHTML = `<div class="row gap6"><b>🐞 Sorun bildir</b><span class="spacer"></span><button class="ghost sm" id="btnReport">📋 Kayıtları kopyala</button></div>
    <div class="hint" id="reportText">Bir şey ters giderse bu düğmeye bas: sürüm, sistem ve son işlemlerin kayıtları panoya kopyalanır. Bana yapıştırman yeterli (kişisel dosyaların içeriği eklenmez).</div>`;
  const ref = $("#modal .reset-box");
  ref && ref.after(box);
  $("#btnReport").onclick = async () => {
    try {
      const r = await api("/api/sorun");
      const ok = await panoYaz(r.metin);
      $("#reportText").textContent = ok ? `✅ ${r.metin.split("\n").length} satır kayıt panoya kopyalandı. Şimdi bana yapıştır (Ctrl+V).` : "Kopyalanamadı; kayıtlar aşağıdaki kutuda, elle seçip kopyala.";
      if (!ok) { const ta = document.createElement("textarea"); ta.value = r.metin; ta.rows = 8; ta.className = "report-ta"; box.appendChild(ta); }
    } catch (e) { $("#reportText").textContent = "⚠️ " + e.message; }
  };
})();

// =============================================================== BAĞLANTIDAN VİDEO (Instagram / TikTok / YouTube)
(function () {
  const head = $(".folder-head .row");
  if (!head) return;
  const btn = document.createElement("button");
  btn.className = "ghost sm"; btn.id = "btnUrl"; btn.title = "Instagram / TikTok / YouTube bağlantısından video ekle"; btn.textContent = "🔗";
  head.prepend(btn);
  const row = document.createElement("div");
  row.className = "url-row hidden"; row.id = "urlRow";
  row.innerHTML = `<input id="urlIn" placeholder="Instagram / TikTok / YouTube bağlantısını yapıştır"><button class="accent sm" id="btnUrlGo">İndir</button>
    <div class="hint">Platform izin verirse video Ham Videolar'a iner. Gizli / giriş gerektiren videolarda kendin indirip ＋ ile eklemen gerekir. Yalnızca kullanma hakkın olan videoları indir.</div>`;
  $(".folder-head").after(row);
  btn.onclick = () => { row.classList.toggle("hidden"); if (!row.classList.contains("hidden")) $("#urlIn").focus(); };
  const go = async () => {
    const url = $("#urlIn").value.trim();
    if (!url) return $("#urlIn").focus();
    try {
      const job = await api("/api/baglanti", {url});
      watchJob(job, "Bağlantıdan video", async res => {
        $("#urlIn").value = ""; row.classList.add("hidden");
        await refresh();
        addMsg("bot", `🔗 İndirildi: ${res.ad} (Ham Videolar). ${S.mode === "duzenle" ? "Projeye ekledim; zaman çizelgesinde düzenleyebilirsin. Hiçbir düzenleme otomatik yapılmadı." : ""}`);
        if (S.mode === "duzenle") edAddClip(res.indirilen);
      });
    } catch (e) { addMsg("bot", "⚠️ " + e.message); }
  };
  $("#btnUrlGo").onclick = go;
  $("#urlIn").addEventListener("keydown", e => { if (e.key === "Enter") go(); });
})();

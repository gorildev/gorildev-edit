// Gorildev Edit arayüzü
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const api = async (url, body) => {
  const r = await fetch(url, body !== undefined ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.hata || r.statusText);
  return j;
};
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const fmt = t => (+t).toFixed(2);

const S = {state: null, sid: localStorage.getItem("stil") || "degisken", cur: null, folder: "ham",
           selected: null, selClip: null, tab: "asistan", saveT: null, clipT: null};

const FOLDER_HINTS = {
  ref: "Bu stilin örnek editleri. Koyduktan sonra sağda \"Referanslardan öğren\" de.",
  ham: "Editlenecek ham videoların. Sürükle-bırak ile ekleyebilirsin.",
  muzik: "Edit müziği. Kesimler bu müziğin ritmine oturur. Tıklayarak seç.",
  cikti: "Bitmiş editler. Tıklayınca timeline'ı da açılır.",
  gorsel: "Resimler, logolar ve yeşil ekran videoları. ＋ ile videoya katman olarak ekle, 🏷 ile logo yap.",
  sfx: "Kendi ses efektlerin (mp3/wav). ▶ dinle, ＋ ile oynatıcıdaki ana ekle. Hazır efektler sağdaki 🔊 Ses sekmesinde.",
  lut: "Kendi renk paketlerin (.cube LUT). \"Kullan\" ile videoya uygula. Hazır LUT'lar sağdaki ✂ Kurgu › Renk bölümünde.",
};
const MODE_DESC = {
  sabit: "<b>Sabit</b>: şablon her videoya birebir aynı uygulanır. Kilitlersen komutlar şablonu değiştirmez.",
  degisken: "<b>Değişken</b>: her editte geçişler, kesim noktaları, efektler ve klip sırası değişir; komutlarınla şekillenir.",
};
const TR_NAMES = {kesme: "Kesme", fade: "Fade", flash: "Flash", zoom: "Zoom", kaydirma: "Kaydırma", glitch: "Glitch", karartma: "Karartma", karisik: "Karışık"};
const TR_ICON = {fade: "◐", flash: "✦", zoom: "⊕", kaydirma: "»", glitch: "▦", karartma: "●"};

// --------------------------------------------------------------- stil denetçisi tanımı
const OPT = {
  en_boy: [["9:16", "9:16 Dikey"], ["16:9", "16:9 Yatay"], ["1:1", "1:1 Kare"], ["4:5", "4:5"], ["orijinal", "Orijinal"]],
  klip_secimi: [["hareket", "En hareketli anlar"], ["sirali", "Sıralı"], ["rastgele", "Rastgele"]],
  gecis: Object.entries(TR_NAMES),
  hazir: [["yok", "Yok"], ["sinematik", "Sinematik"], ["sicak", "Sıcak"], ["soguk", "Soğuk"], ["siyah_beyaz", "S/B"], ["vintage", "Vintage"], ["canli", "Canlı"], ["soluk", "Soluk"]],
  konum: [["ust", "Üst"], ["orta", "Orta"], ["alt", "Alt"]],
  capmod: [["kelime", "Tek kelime"], ["grup", "3 kelime + vurgu"], ["cumle", "Cümle"], ["birikerek", "Kelime kelime birikerek"]],
  dil: [["tr", "Türkçe"], ["en", "İngilizce"], ["otomatik", "Otomatik"]],
};
const GROUPS = [
  {t: "Kurgu", items: [
    ["select", "en_boy", "Oran", OPT.en_boy],
    ["range", "hedef_sure", "Süre (sn, 0=oto)", 0, 120, 1],
    ["range", "klip_min", "Min. plan (sn)", 0.2, 8, 0.05],
    ["range", "klip_max", "Maks. plan (sn)", 0.3, 12, 0.05],
    ["toggle", "ritme_kes", "Müziğin ritmine göre kes"],
    ["range", "vurus_basina_kesim", "Vuruş / kesim", 1, 8, 1],
    ["select", "klip_secimi", "Klip seçimi", OPT.klip_secimi],
    ["range", "hiz", "Hız", 0.25, 3, 0.05],
    ["toggle", "agir_cekim", "Ara ara ağır çekim"],
  ]},
  {t: "Geçiş", items: [["chips", "gecis", null, OPT.gecis], ["range", "gecis_suresi", "Geçiş süresi", 0.05, 1.2, 0.05]]},
  {t: "Renk", items: [
    ["chips", "renk.hazir", null, OPT.hazir],
    ["range", "renk.parlaklik", "Parlaklık", -0.3, 0.3, 0.01],
    ["range", "renk.kontrast", "Kontrast", 0.5, 2, 0.01],
    ["range", "renk.doygunluk", "Doygunluk", 0, 2.5, 0.01],
    ["range", "renk.sicaklik", "Sıcaklık (K)", 2500, 12000, 100],
    ["toggle", "renk.vinyet", "Vinyet"],
  ]},
  {t: "Efektler", items: [
    ["toggle", "efektler.zoom_vurus", "Zoom darbesi (kesimde)"],
    ["toggle", "efektler.titreme", "Kamera sarsıntısı"],
    ["toggle", "efektler.rgb_kayma", "RGB kayma / glitch"],
    ["toggle", "efektler.parlama", "Glow (parlama)"],
    ["toggle", "efektler.film_grenli", "Film greni"],
    ["toggle", "efektler.sinema_seridi", "Sinema şeritleri"],
  ]},
  {t: "Altyazı", items: [
    ["toggle", "altyazi.aktif", "Otomatik altyazı"],
    ["select", "altyazi.mod", "Görünüm", OPT.capmod],
    ["select", "altyazi.konum", "Konum", OPT.konum],
    ["range", "altyazi.boyut", "Boyut", 30, 160, 1],
    ["text", "altyazi.renk", "Renk"],
    ["text", "altyazi.vurgu", "Vurgu rengi"],
    ["toggle", "altyazi.buyuk_harf", "BÜYÜK HARF"],
    ["select", "altyazi.dil", "Dil", OPT.dil],
  ]},
  {t: "Sabit yazı", items: [
    ["toggle", "yazi.aktif", "Yazı göster"],
    ["text", "yazi.metin", "Metin"],
    ["select", "yazi.konum", "Konum", OPT.konum],
    ["range", "yazi.boyut", "Boyut", 20, 160, 1],
    ["text", "yazi.renk", "Renk"],
  ]},
  {t: "Ses", items: [
    ["toggle", "ses.orijinal_ses", "Videoların kendi sesi"],
    ["range", "ses.orijinal_seviye", "Orijinal ses", 0, 2, 0.05],
    ["range", "ses.muzik_seviye", "Müzik sesi", 0, 2, 0.05],
    ["toggle", "ses.sonda_kis", "Sonda yavaşça kapan"],
  ]},
];
const getP = (o, p) => p.split(".").reduce((a, k) => a?.[k], o);
const setP = (o, p, v) => { const ks = p.split("."); const last = ks.pop(); ks.reduce((a, k) => a[k], o)[last] = v; };
const st = () => S.cur.stil;

function ctlHtml([type, k, label, a, b, c], v) {
  if (type === "range") return `<div class="ctl"><label>${label}</label><input type="range" data-k="${k}" min="${a}" max="${b}" step="${c}" value="${v}"><span class="val">${(+v).toFixed(c < 1 ? 2 : 0)}</span></div>`;
  if (type === "select") return `<div class="ctl"><label>${label}</label><select data-k="${k}">${a.map(([o, l]) => `<option value="${o}" ${o === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>`;
  if (type === "toggle") return `<label class="toggle">${label}<input type="checkbox" data-k="${k}" ${v ? "checked" : ""}></label>`;
  if (type === "text") return `<div class="ctl"><label>${label}</label><input type="text" data-k="${k}" value="${esc(v)}"></div>`;
  if (type === "chips") return `<div class="chips">${a.map(([o, l]) => `<button class="chip ${o === v ? "on" : ""}" data-k="${k}" data-v="${o}">${l}</button>`).join("")}</div>`;
  return "";
}
function renderInspector() {
  let html = `<div class="group"><div class="desc">${esc(st().aciklama || "Açıklama yok. Referanslardan öğrendiğinde burası dolar.")}</div></div>`;
  for (const g of GROUPS) {
    html += `<div class="group"><div class="gt">${g.t}</div>${g.items.map(it => ctlHtml(it, getP(st(), it[1]))).join("")}</div>`;
  }
  $("#inspector").innerHTML = html;
}
$("#inspector").addEventListener("input", e => {
  const el = e.target, k = el.dataset.k;
  if (!k) return;
  let v = el.type === "checkbox" ? el.checked : el.value;
  if (el.type === "range") { v = parseFloat(v); el.nextElementSibling.textContent = v.toFixed(el.step < 1 ? 2 : 0); }
  setP(st(), k, v);
  queueSave();
});
$("#inspector").addEventListener("click", e => {
  const el = e.target.closest(".chip");
  if (!el) return;
  setP(st(), el.dataset.k, el.dataset.v);
  el.parentElement.querySelectorAll(".chip").forEach(c => c.classList.toggle("on", c === el));
  queueSave();
});
function queueSave(extra) {
  clearTimeout(S.saveT);
  S.saveT = setTimeout(async () => {
    const r = await api(`/api/style/${S.sid}`, {stil: st(), ...extra});
    S.cur.gecmis = r.gecmis;
    S.cur.kilitli = r.kilitli; S.cur.tur = r.tur;
    renderHistory();
    if (extra) refreshStyles();
  }, 350);
}

// --------------------------------------------------------------- stil seçimi / yönetimi
async function loadStyle(sid) {
  try { S.cur = await api(`/api/style/${sid}`); }
  catch { sid = S.state.stiller[0].id; S.cur = await api(`/api/style/${sid}`); }
  S.sid = sid;
  localStorage.setItem("stil", sid);
  S.selClip = null;
  renderStyle();
  drawTimeline(S.cur.plan);
  renderClipEditor();
  renderCaptions();
  renderFolders();
}
function renderStyle() {
  $("#styleSel").innerHTML = S.state.stiller.map(s => `<option value="${s.id}" ${s.id === S.sid ? "selected" : ""}>${s.tur === "sabit" ? "🔒" : "🎲"} ${esc(s.ad)}</option>`).join("");
  $("#styleName").value = st().ad;
  $$("#modeSwitch button").forEach(b => b.classList.toggle("on", b.dataset.m === S.cur.tur));
  $("#modeDesc").innerHTML = MODE_DESC[S.cur.tur];
  $("#lockWrap").classList.toggle("hidden", S.cur.tur !== "sabit");
  $("#chkLock").checked = !!S.cur.kilitli;
  $("#refInfo").textContent = `${S.cur.referanslar.length} referans video · klasör: ${S.cur.ref_klasor}`;
  $("#chkCapOn").checked = st().altyazi.aktif;
  renderInspector();
  renderHistory();
}
function renderHistory() {
  const g = S.cur.gecmis;
  if (S.mode === "duzenle") return;
  $("#btnUndo").disabled = !g.geri; $("#btnRedo").disabled = !g.ileri;
  $("#btnUndo").title = g.son[0] ? `Geri al: ${g.son[0].etiket}` : "Geri alınacak adım yok";
  $("#historyList").innerHTML = g.son.length ? g.son.map(h => `<div class="hitem"><span>${esc(h.etiket)}</span><span class="hint">${new Date(h.zaman * 1000).toLocaleTimeString("tr-TR", {hour: "2-digit", minute: "2-digit"})}</span></div>`).join("") : `<div class="hint">Henüz değişiklik yok.</div>`;
}
async function refreshStyles() { S.state.stiller = (await api("/api/state")).stiller; renderStyle(); }
$("#styleSel").onchange = e => loadStyle(e.target.value);
$("#styleName").addEventListener("change", e => { st().ad = e.target.value.trim() || st().ad; queueSave({}); });
$$("#modeSwitch button").forEach(b => b.onclick = () => { S.cur.tur = b.dataset.m; renderStyle(); queueSave({tur: b.dataset.m}); });
$("#chkLock").onchange = e => { S.cur.kilitli = e.target.checked; queueSave({kilitli: e.target.checked}); addMsg("bot", e.target.checked ? "🔒 Stil kilitlendi. Komutlar artık şablonu değiştirmez." : "🔓 Kilit açıldı."); };
async function undo(ileri) {
  if (S.mode === "duzenle") return edUndo(ileri);
  try { S.cur = await api(`/api/style/${S.sid}/undo`, {ileri}); renderStyle(); addMsg("bot", ileri ? "↷ İleri alındı." : "↶ Geri alındı."); }
  catch (e) { addMsg("bot", e.message); }
}
$("#btnUndo").onclick = () => undo(false);
$("#btnRedo").onclick = () => undo(true);
document.addEventListener("keydown", e => {
  const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName) && !["checkbox", "range", "radio"].includes(document.activeElement.type);
  if (typing || document.querySelector(".modal:not(.hidden)")) return;
  if (S.mode === "duzenle" && edShortcut(e)) return;
  if (!(e.ctrlKey || e.metaKey)) return;
  if (e.key.toLowerCase() === "z") { e.preventDefault(); undo(e.shiftKey); }
  if (e.key.toLowerCase() === "y") { e.preventDefault(); undo(true); }
});
$("#btnReset").onclick = async () => {
  if (!confirm("Bu stil varsayılana dönsün mü? (Geri al ile geri getirebilirsin)")) return;
  S.cur = await api(`/api/style/${S.sid}/reset`, {}); renderStyle();
};
$("#btnDelStyle").onclick = async () => {
  if (!confirm(`"${st().ad}" stili silinsin mi? (Referans klasörü silinmez)`)) return;
  try { const r = await api(`/api/style/${S.sid}/delete`, {}); S.state.stiller = r.stiller; loadStyle(r.stiller[0].id); }
  catch (e) { alert(e.message); }
};
// yeni stil
let newType = "degisken";
$("#btnNewStyle").onclick = () => { $("#newStyleName").value = ""; $("#modalStyle").classList.remove("hidden"); $("#newStyleName").focus(); };
$$("#newStyleType button").forEach(b => b.onclick = () => { newType = b.dataset.m; $$("#newStyleType button").forEach(x => x.classList.toggle("on", x === b)); });
$("#btnCancelStyle").onclick = () => $("#modalStyle").classList.add("hidden");
$("#btnCreateStyle").onclick = async () => {
  const ad = $("#newStyleName").value.trim();
  if (!ad) return $("#newStyleName").focus();
  const r = await api("/api/styles", {ad, tur: newType, kopya: $("#chkCopy").checked ? S.sid : null});
  S.state.stiller = r.stiller;
  $("#modalStyle").classList.add("hidden");
  S.folder = "ref";
  await loadStyle(r.id);
  addMsg("bot", `"${ad}" stili oluşturuldu. Soldaki Referanslar sekmesine örnek editlerini koy, sonra "Referanslardan öğren" de.`);
};

// --------------------------------------------------------------- klasörler
const FOLDER_ICON = {ref: "★", ham: "🎞", muzik: "🎵", gorsel: "🖼", sfx: "🔔", lut: "🎨", cikti: "✅"};
function folderData(k) {
  if (k === "ref" && !S.cur) return null;
  if (k === "ref") return {etiket: `Referanslar · ${st().ad}`, dosyalar: S.cur.referanslar, klasor: S.cur.ref_yol};
  return S.state.klasorler[k];
}
const folderKey = k => k === "ref" ? `ref:${S.sid}` : k;
function renderFolders() {
  const keys = S.mode === "duzenle" ? ["ham", "muzik", "gorsel", "sfx", "lut", "cikti"] : ["ref", "ham", "muzik", "cikti"];
  if (!keys.includes(S.folder) || !folderData(S.folder)) S.folder = "ham";
  $("#folderTabs").innerHTML = keys.map(k => { const f = folderData(k); return `<button data-f="${k}" class="${k === S.folder ? "on" : ""}"><span>${esc(k === "ref" ? "Referanslar (bu stil)" : f.etiket)}</span><span class="count">${f.dosyalar.length}</span></button>`; }).join("");
  $$("#folderTabs button").forEach(b => b.onclick = () => { S.folder = b.dataset.f; renderFolders(); });
  const cur = folderData(S.folder);
  $("#folderTitle").textContent = cur.etiket;
  $("#folderHint").textContent = FOLDER_HINTS[S.folder];
  const list = $("#dropZone");
  if (!cur.dosyalar.length) {
    list.innerHTML = `<div class="empty">Boş.<br>Dosyaları buraya sürükle ya da <b>＋</b> ile ekle.<br><br><span class="hint">${esc(cur.klasor)}</span></div>`;
    return;
  }
  if (S.folder === "sfx") {
    list.innerHTML = cur.dosyalar.map(d => `<div class="file audio" data-yol="${esc(d.yol)}">
      <button class="ico pl" data-sfx-play="${esc(d.yol)}" title="Dinle">▶</button><div class="meta grow"><div class="name">${esc(d.ad)}</div><div class="hint">${d.sure} sn</div></div>
      <button class="add2" data-sfx-here="${esc(d.yol)}" data-name="${esc(d.ad)}" title="Oynatıcıdaki ana ekle">＋</button><button class="del" data-del="${esc(d.yol)}">✕</button></div>`).join("");
    return;
  }
  if (S.folder === "lut") {
    const curL = S.edit ? ed().renk.lut : "";
    list.innerHTML = cur.dosyalar.map(d => `<div class="file audio ${d.yol === curL ? "sel" : ""}" data-yol="${esc(d.yol)}">
      <span class="ico">🎨</span><div class="meta grow"><div class="name">${esc(d.ad)}</div><div class="hint">${d.yol === curL ? "kullanılıyor" : "LUT"}</div></div>
      <button class="add2" data-lut-use="${esc(d.yol)}" title="Videoya uygula">${d.yol === curL ? "✓" : "Kullan"}</button><button class="del" data-del="${esc(d.yol)}">✕</button></div>`).join("");
    return;
  }
  if (S.folder === "gorsel") {
    list.innerHTML = cur.dosyalar.map(d => `<div class="file" data-yol="${esc(d.yol)}" data-name="${esc(d.ad)}" data-info="${d.resim ? "resim" : d.boyut + " · " + d.sure + " sn"}">
      <img loading="lazy" src="/api/thumb?yol=${encodeURIComponent(d.yol)}&t=${d.zaman}">
      ${d.resim ? `<span class="dur">🖼</span>` : `<span class="dur">${d.sure}s</span>`}<button class="del" data-del="${esc(d.yol)}">✕</button>
      <button class="add" data-layer="${esc(d.yol)}" title="Videoya katman (resim içinde resim) olarak ekle">＋</button>
      ${d.resim ? `<button class="add logo-btn" data-logo="${esc(d.yol)}" title="Logo / filigran yap">🏷</button>` : `<button class="add logo-btn" data-green="${esc(d.yol)}" title="Yeşil ekran olarak ekle">🟩</button>`}
      <div class="meta"><div class="name">${esc(d.ad)}</div></div></div>`).join("");
    return;
  }
  if (S.folder === "muzik") {
    const sel = S.state.muzik_secili;
    list.innerHTML = `<div class="file audio ${!sel ? "sel" : ""}" data-music="__yok__"><span class="ico">🔇</span><div class="meta"><div class="name">Müziksiz</div></div></div>` +
      cur.dosyalar.map(d => `<div class="file audio ${d.ad === sel ? "sel" : ""}" data-music="${esc(d.ad)}" data-yol="${esc(d.yol)}">
      <span class="ico">🎵</span><div class="meta grow"><div class="name">${esc(d.ad)}</div><div class="hint">${d.sure} sn</div></div>
      <button class="del" data-del="${esc(d.yol)}">✕</button></div>`).join("");
  } else {
    const canAdd = S.folder !== "ref";
    list.innerHTML = cur.dosyalar.map(d => `<div class="file ${S.selected === d.yol ? "sel" : ""}" draggable="true" data-yol="${esc(d.yol)}" data-name="${esc(d.ad)}" data-info="${d.boyut} · ${d.mb} MB">
      <img loading="lazy" src="/api/thumb?yol=${encodeURIComponent(d.yol)}&t=${d.zaman}">
      <span class="dur">${d.sure}s</span><button class="del" data-del="${esc(d.yol)}">✕</button>${canAdd ? `<button class="add" data-add="${esc(d.yol)}" title="Düzenlenen projeye klip olarak ekle">＋</button>` : ""}
      <div class="meta"><div class="name">${esc(d.ad)}</div></div></div>`).join("");
  }
}
$("#dropZone").addEventListener("click", async e => {
  const del = e.target.closest("[data-del]");
  if (del) {
    e.stopPropagation();
    if (confirm("Bu dosya silinsin mi?\n" + del.dataset.del)) { await api("/api/delete", {yol: del.dataset.del}); refresh(); }
    return;
  }
  const add = e.target.closest("[data-add]");
  if (add) { e.stopPropagation(); return edAddClip(add.dataset.add); }
  const sp = e.target.closest("[data-sfx-play]");
  if (sp) { e.stopPropagation(); return playSfx(sp.dataset.sfxPlay); }
  const lu = e.target.closest("[data-lut-use]");
  if (lu) {
    e.stopPropagation();
    if (S.mode !== "duzenle" || !S.edit) return addMsg("bot", "Önce ✂️ Video Düzenle modunda bir videoya tıkla.");
    const v = lu.dataset.lutUse, on = ed().renk.lut === v;
    ed().renk.lut = on ? "" : v;
    edQueueSave(on ? "LUT kaldırıldı" : `LUT: ${v.split("/").pop()}`);
    return setTimeout(renderFolders, 300);
  }
  const extra = e.target.closest("[data-sfx-here],[data-layer],[data-logo],[data-green]");
  if (extra) {
    e.stopPropagation();
    if (S.mode !== "duzenle" || !S.edit) return addMsg("bot", "Önce ✂️ Video Düzenle modunda bir videoya tıkla.");
    const d = ed(), x = extra.dataset, z = simdiOut();
    if (x.sfxHere) { d.sesefektler.push({ad: x.sfxHere, zaman: z, seviye: 1, sure: 0}); edQueueSave(`Ses efekti: ${x.name} @ ${fmtT(z)}`); }
    else if (x.logo) { d.logo.dosya = x.logo; edQueueSave(`Logo: ${x.logo.split("/").pop()}`); }
    else if (x.layer) { d.katmanlar.push({yol: x.layer, bas: z, son: 0, konum: "sag_ust", boyut: 35, yesil_ekran: false, opaklik: 1, sessiz: true}); edQueueSave(`Katman: ${x.layer.split("/").pop()} @ ${fmtT(z)}`); }
    else if (x.green) { d.katmanlar.push({yol: x.green, bas: z, son: 0, konum: "tam", boyut: 100, yesil_ekran: true, opaklik: 1, sessiz: false}); edQueueSave(`Yeşil ekran: ${x.green.split("/").pop()} @ ${fmtT(z)}`); }
    return;
  }
  const m = e.target.closest("[data-music]");
  if (m) {
    await api("/api/settings", {muzik: m.dataset.music});
    if (m.dataset.yol) play(m.dataset.yol, m.dataset.music, "müzik");
    return refresh();
  }
  const f = e.target.closest(".file");
  if (f) {
    S.selected = f.dataset.yol;
    if (S.mode === "duzenle") loadEdit(f.dataset.yol);
    else play(f.dataset.yol, f.dataset.name, f.dataset.info);
    renderFolders();
  }
});
let segEnd = null;
function play(yol, name, info, start, end, rate) {
  if (window.LIVE && LIVE.on) lvStop();
  const p = $("#player");
  const src = "/api/media?yol=" + encodeURIComponent(yol);
  segEnd = end ?? null;
  const go = () => { p.playbackRate = rate || 1; if (start != null) p.currentTime = start; p.play().catch(() => {}); };
  if (!p.src.endsWith(src)) { p.src = src; p.onloadedmetadata = () => { go(); p.onloadedmetadata = null; }; } else go();
  S.playingOutput = yol.includes("4_Ciktilar");
  $("#stageEmpty").classList.add("hidden");
  $("#stageImg").classList.add("hidden");
  $("#viewerName").textContent = name;
  $("#viewerInfo").textContent = info || "";
  if (S.playingOutput && start == null && !yol.includes("_duzenlendi_")) fetch("/api/media?yol=" + encodeURIComponent(yol.replace(/\.mp4$/, ".plan.json")))
    .then(r => r.ok ? r.json() : null).then(j => j && drawTimeline(j.plan, true)).catch(() => {});
}
const dz = $("#dropZone");
["dragenter", "dragover"].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add("drag"); }));
["dragleave", "drop"].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove("drag"); }));
dz.addEventListener("drop", e => { if (e.dataTransfer.files.length) upload(e.dataTransfer.files); });
dz.addEventListener("dragstart", e => { const f = e.target.closest(".file[data-yol]"); if (f) e.dataTransfer.setData("text/gorildev-video", f.dataset.yol); });
$("#fileInput").onchange = e => upload(e.target.files);
async function upload(files) {
  if (!files.length) return;
  const fd = new FormData();
  fd.append("klasor", folderKey(S.folder));
  for (const f of files) fd.append("dosyalar", f);
  showJob("Yükleniyor", `${files.length} dosya`, 30);
  await fetch("/api/upload", {method: "POST", body: fd});
  hideJob(800, "Yüklendi");
  await refresh();
  if (S.folder === "ref") loadStyle(S.sid);
}
$("#btnOpenFolder").onclick = () => api("/api/open_folder", {klasor: folderKey(S.folder)});

// --------------------------------------------------------------- timeline
function rawPath(name) { return S.state.klasorler.ham.dosyalar.find(d => d.ad === name); }
function drawTimeline(plan, readOnly) {
  const tv = $("#trackV"), ta = $("#trackA"), tc = $("#trackC"), ruler = $("#ruler");
  tv.innerHTML = '<span class="track-label">Video</span>';
  ta.innerHTML = '<span class="track-label">Müzik</span>';
  tc.innerHTML = '<span class="track-label">Altyazı</span>';
  ruler.innerHTML = "";
  S.viewPlan = plan; S.readOnly = !!readOnly;
  if (!plan) { $("#planInfo").textContent = "Henüz plan yok — \"🎲 Yeni plan\" ya da \"Editle\" de."; S.planTotal = 0; return; }
  const total = plan.toplam || 1;
  const pct = t => (100 * t / total) + "%";
  const hues = {};
  plan.klipler.forEach((c, i) => {
    const start = c.cikis_bas ?? 0;
    const h = hues[c.kaynak] ??= (Object.keys(hues).length * 67 + 200) % 360;
    const fx = [c.efekt?.zoom_vurus ? "Z" : "", c.efekt?.titreme ? "S" : "", c.hiz < 0.9 ? "🐢" : c.hiz > 1.1 ? "⚡" : ""].join(" ");
    tv.insertAdjacentHTML("beforeend", `<div class="clip ${c.kilit ? "locked" : ""} ${S.selClip === i && !readOnly ? "sel" : ""}" draggable="${!readOnly}" data-i="${i}" data-t="${start}"
      style="left:${pct(start)};width:${pct(c.sure)};background:hsl(${h} 35% 25%);border-color:hsl(${h} 40% 42%)"
      title="${esc(c.kaynak)}\n${fmt(c.baslangic)} sn'den · ${fmt(c.sure)} sn · hız ${c.hiz}x\ngeçiş: ${TR_NAMES[c.gecis] || c.gecis}">
      <div class="t">${c.kilit ? "🔒 " : ""}${esc(c.kaynak)}</div><div class="fx">${fx}</div></div>`);
    if (i && c.gecis !== "kesme") tv.insertAdjacentHTML("beforeend", `<div class="trans" style="left:${pct(start + c.gecis_suresi / 2)}" title="${TR_NAMES[c.gecis]}">${TR_ICON[c.gecis] || "•"}</div>`);
  });
  (plan.altyazi || []).forEach((c, i) => tc.insertAdjacentHTML("beforeend",
    `<div class="capblk" data-ci="${i}" style="left:${pct(c.bas)};width:${pct(Math.max(0.05, c.son - c.bas))}" title="${esc(c.metin)}">${esc(c.metin)}</div>`));
  if (!plan.altyazi) tc.insertAdjacentHTML("beforeend", `<div class="capempty">${st().altyazi.aktif ? "Render sırasında otomatik oluşturulacak" : "Kapalı"}</div>`);
  if (plan.muzik_adi) {
    ta.insertAdjacentHTML("beforeend", `<div class="music">🎵 ${esc(plan.muzik_adi)} · ${plan.bpm} BPM</div>`);
    (plan.vuruslar || []).filter(b => b < total).forEach(b => ta.insertAdjacentHTML("beforeend", `<div class="beat" style="left:${pct(b)}"></div>`));
  } else ta.insertAdjacentHTML("beforeend", `<div class="music" style="opacity:.4">Müzik yok</div>`);
  const step = total > 40 ? 5 : total > 15 ? 2 : 1;
  for (let s = 0; s <= total; s += step) ruler.insertAdjacentHTML("beforeend", `<span style="left:${pct(s)}">${s}s</span>`);
  const locked = plan.klipler.filter(c => c.kilit).length;
  $("#planInfo").textContent = `${readOnly ? "📼 Çıktının planı (salt okunur) · " : ""}${plan.klipler.length} klip · ${fmt(total)} sn${locked ? ` · ${locked} kilitli` : ""}`;
  S.planTotal = total;
}
$("#trackV").addEventListener("click", e => {
  const c = e.target.closest(".clip");
  if (!c) return;
  const i = +c.dataset.i;
  if (S.readOnly) { if (S.playingOutput) $("#player").currentTime = parseFloat(c.dataset.t); return; }
  S.selClip = i;
  setTab("klip");
  renderClipEditor();
  drawTimeline(S.cur.plan);
  previewClip(i);
});
$("#trackC").addEventListener("click", e => {
  const c = e.target.closest(".capblk");
  if (!c || S.readOnly) return;
  setTab("altyazi");
  const inp = document.querySelector(`#capList input[data-ci="${c.dataset.ci}"]`);
  if (inp) { inp.scrollIntoView({block: "center"}); inp.focus(); }
});
// sürükle-bırak: içerik takası
$("#trackV").addEventListener("dragstart", e => { const c = e.target.closest(".clip"); if (c) { e.dataTransfer.setData("text/plain", c.dataset.i); c.classList.add("dragging"); } });
$("#trackV").addEventListener("dragover", e => { const c = e.target.closest(".clip"); if (c) { e.preventDefault(); $$(".clip.drop").forEach(x => x.classList.remove("drop")); c.classList.add("drop"); } });
$("#trackV").addEventListener("dragend", () => $$(".clip.drop,.clip.dragging").forEach(x => x.classList.remove("drop", "dragging")));
$("#trackV").addEventListener("drop", async e => {
  e.preventDefault();
  const c = e.target.closest(".clip"), a = +e.dataTransfer.getData("text/plain");
  if (!c || +c.dataset.i === a) return;
  await planEdit({islem: "degistir", i: a, j: +c.dataset.i});
  S.selClip = +c.dataset.i; renderClipEditor(); drawTimeline(S.cur.plan);
});
$("#player").addEventListener("timeupdate", () => {
  const p = $("#player"), ph = $("#playhead");
  if (segEnd != null && p.currentTime >= segEnd) { p.pause(); segEnd = null; }
  if (!S.planTotal || !S.playingOutput) { ph.style.display = "none"; return; }
  const tl = $("#timeline"), w = tl.clientWidth - 68;
  ph.style.display = "block";
  ph.style.left = (60 + w * Math.min(1, p.currentTime / S.planTotal)) + "px";
});

async function planEdit(body) {
  try { const r = await api(`/api/plan/${S.sid}/edit`, body); S.cur.plan = r.plan; drawTimeline(r.plan); renderCaptions(); return r.plan; }
  catch (e) { addMsg("bot", "⚠️ " + e.message); }
}
$("#btnPlanNew").onclick = async () => {
  try { watchJob(await api(`/api/plan/${S.sid}/new`, {}), "Plan", r => { S.cur.plan = r.plan; S.selClip = null; drawTimeline(r.plan); renderClipEditor(); renderCaptions(); }); }
  catch (e) { addMsg("bot", "⚠️ " + e.message); }
};
$("#btnReroll").onclick = () => planEdit({islem: "kilitsizleri_yenile"});
$("#btnLockAll").onclick = () => { const all = S.cur.plan && S.cur.plan.klipler.every(c => c.kilit); planEdit({islem: "hepsini_kilitle", deger: !all}).then(renderClipEditor); };
$("#btnRenderPlan").onclick = () => startRender($("#chkPreview").checked, false);

// --------------------------------------------------------------- klip düzenleyici
function previewClip(i) {
  const c = S.cur.plan?.klipler[i];
  const raw = c && rawPath(c.kaynak);
  if (raw) play(raw.yol, `Klip ${i + 1} · ${c.kaynak}`, `${fmt(c.baslangic)}–${fmt(c.baslangic + c.sure * c.hiz)} sn · ${c.hiz}x`, c.baslangic, c.baslangic + c.sure * c.hiz, c.hiz);
}
function renderClipEditor() {
  const box = $("#clipEditor");
  const plan = S.cur.plan;
  if (!plan || S.selClip == null || !plan.klipler[S.selClip]) {
    box.innerHTML = `<div class="hint pad">Timeline'da bir klibe tıkla. Burada kaynağını, başlangıç anını, süresini, hızını ve geçişini değiştirebilir, kilitleyebilirsin.</div>`;
    return;
  }
  const i = S.selClip, c = plan.klipler[i], raw = rawPath(c.kaynak);
  const maxStart = Math.max(0, (raw?.sure || 0) - c.sure * c.hiz);
  box.innerHTML = `
    <div class="ce-head"><b>Klip ${i + 1} / ${plan.klipler.length}</b>
      <span class="spacer"></span>
      <button class="ghost sm" data-op="sol" ${i === 0 ? "disabled" : ""} title="Sola taşı">◀</button>
      <button class="ghost sm" data-op="sag" ${i === plan.klipler.length - 1 ? "disabled" : ""} title="Sağa taşı">▶</button>
      <button class="ghost sm" data-op="oynat">▷ Oynat</button>
      <button class="ghost sm" data-op="yeniden_sec">🎲 Yeniden seç</button>
      <button class="ghost sm" data-op="kopyala">⧉ Kopyala</button>
      <button class="ghost sm danger" data-op="sil">🗑</button>
    </div>
    <div class="ce-grid">
      <div class="ctl"><label>Kaynak video</label><select data-f="kaynak">${S.state.klasorler.ham.dosyalar.map(d => `<option ${d.ad === c.kaynak ? "selected" : ""}>${esc(d.ad)}</option>`).join("")}</select></div>
      <div class="ctl"><label>Başlangıç (sn)</label><input type="range" data-f="baslangic" min="0" max="${maxStart.toFixed(2)}" step="0.05" value="${c.baslangic}"><span class="val">${fmt(c.baslangic)}</span></div>
      <div class="ctl"><label>Süre (sn)</label><input type="range" data-f="sure" min="0.2" max="8" step="0.05" value="${c.sure}"><span class="val">${fmt(c.sure)}</span></div>
      <div class="ctl"><label>Hız</label><input type="range" data-f="hiz" min="0.25" max="3" step="0.05" value="${c.hiz}"><span class="val">${(+c.hiz).toFixed(2)}x</span></div>
      <div class="ctl"><label>Giriş geçişi</label><select data-f="gecis" ${i === 0 ? "disabled" : ""}>${Object.entries(TR_NAMES).filter(([k]) => k !== "karisik").map(([k, l]) => `<option value="${k}" ${k === c.gecis ? "selected" : ""}>${l}</option>`).join("")}</select></div>
      <div class="row gap12 wrap">
        <label class="chk big"><input type="checkbox" data-f="kilit" ${c.kilit ? "checked" : ""}> 🔒 Kilitle (yeni planlarda korunur)</label>
        <label class="chk"><input type="checkbox" data-fx="zoom_vurus" ${c.efekt?.zoom_vurus ? "checked" : ""}> Zoom darbesi</label>
        <label class="chk"><input type="checkbox" data-fx="titreme" ${c.efekt?.titreme ? "checked" : ""}> Sarsıntı</label>
      </div>
    </div>`;
}
$("#clipEditor").addEventListener("input", e => {
  const el = e.target;
  if (el.type === "range") el.nextElementSibling.textContent = (+el.value).toFixed(2) + (el.dataset.f === "hiz" ? "x" : "");
});
$("#clipEditor").addEventListener("change", async e => {
  const el = e.target, i = S.selClip;
  let deg;
  if (el.dataset.fx) deg = {efekt: {[el.dataset.fx]: el.checked}};
  else if (el.dataset.f) deg = {[el.dataset.f]: el.type === "checkbox" ? el.checked : el.type === "range" ? parseFloat(el.value) : el.value};
  else return;
  await planEdit({islem: "guncelle", i, degisiklik: deg});
  renderClipEditor();
  if (deg.baslangic != null || deg.kaynak || deg.hiz != null || deg.sure != null) previewClip(i);
});
$("#clipEditor").addEventListener("click", async e => {
  const b = e.target.closest("[data-op]");
  if (!b) return;
  const i = S.selClip, op = b.dataset.op;
  if (op === "oynat") return previewClip(i);
  if (op === "sol" || op === "sag") { const j = op === "sol" ? i - 1 : i + 1; await planEdit({islem: "tasi", i, j}); S.selClip = j; }
  else if (op === "sil") { if (!confirm("Bu klip timeline'dan çıkarılsın mı?")) return; await planEdit({islem: "sil", i}); S.selClip = null; }
  else if (op === "kopyala") { await planEdit({islem: "kopyala", i}); S.selClip = i + 1; }
  else { await planEdit({islem: op, i}); previewClip(i); }
  renderClipEditor(); drawTimeline(S.cur.plan);
});

// --------------------------------------------------------------- altyazı
function renderCaptions() {
  const caps = S.cur.plan?.altyazi;
  $("#chkCapOn").checked = st().altyazi.aktif;
  if (!S.cur.plan) { $("#capList").innerHTML = `<div class="hint pad">Önce bir plan oluştur (🎲 Yeni plan).</div>`; return; }
  if (!caps) { $("#capList").innerHTML = `<div class="hint pad">Henüz altyazı yok. "✨ Konuşmayı yazıya dök" de ya da altyazıyı açıp editle; render sırasında otomatik oluşturulur. Yazıya döküldükten sonra her satırı burada düzeltebilirsin.</div>`; return; }
  if (!caps.length) { $("#capList").innerHTML = `<div class="hint pad">Bu plandaki kliplerde konuşma bulunamadı.</div>`; return; }
  $("#capList").innerHTML = caps.map((c, i) => `<div class="caprow"><span class="hint mono">${fmt(c.bas)}–${fmt(c.son)}</span>
    <input data-ci="${i}" value="${esc(c.metin)}"><button class="ghost sm" data-cplay="${i}" title="Bu ana git">▷</button><button class="ghost sm danger" data-cdel="${i}">✕</button></div>`).join("");
}
$("#capList").addEventListener("change", async e => {
  const i = e.target.dataset.ci;
  if (i == null) return;
  const r = await api(`/api/plan/${S.sid}/captions`, {islem: "duzenle", i: +i, metin: e.target.value});
  S.cur.plan = r.plan; drawTimeline(r.plan);
});
$("#capList").addEventListener("click", async e => {
  const d = e.target.closest("[data-cdel]"), p = e.target.closest("[data-cplay]");
  if (d) { const r = await api(`/api/plan/${S.sid}/captions`, {islem: "sil", i: +d.dataset.cdel}); S.cur.plan = r.plan; drawTimeline(r.plan); renderCaptions(); }
  if (p && S.playingOutput) $("#player").currentTime = S.cur.plan.altyazi[+p.dataset.cplay].bas;
});
$("#chkCapOn").onchange = e => { st().altyazi.aktif = e.target.checked; renderInspector(); queueSave(); drawTimeline(S.cur.plan); };
$("#btnCapGen").onclick = async () => {
  try {
    if (!S.cur.plan) { addMsg("bot", "Önce bir plan oluştur."); return; }
    watchJob(await api(`/api/plan/${S.sid}/captions`, {islem: "olustur"}), "Altyazı", r => {
      S.cur.plan = r.plan; drawTimeline(r.plan); renderCaptions();
      if (!st().altyazi.aktif) { st().altyazi.aktif = true; renderInspector(); queueSave(); $("#chkCapOn").checked = true; }
      addMsg("bot", `💬 ${r.plan.altyazi.length} altyazı satırı hazır. Altyazı sekmesinden düzeltebilirsin.`);
    });
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
};

// --------------------------------------------------------------- sekmeler
function setTab(t) {
  S.tab = t;
  $$("#bottomTabs button").forEach(b => b.classList.toggle("on", b.dataset.tab === t));
  $$(".tabpane").forEach(p => p.classList.toggle("hidden", p.id !== "pane-" + t));
}
$$("#bottomTabs button").forEach(b => b.onclick = () => setTab(b.dataset.tab));

// --------------------------------------------------------------- işler
let jobTimer = null;
function showJob(title, msg, p, err) {
  $("#jobBar").classList.remove("hidden");
  $("#jobBar").classList.toggle("err", !!err);
  $("#jobTitle").textContent = title;
  $("#jobMsg").textContent = msg;
  $("#jobProg").style.width = (p || 0) + "%";
}
function hideJob(delay, msg) { if (msg) $("#jobMsg").textContent = msg; setTimeout(() => $("#jobBar").classList.add("hidden"), delay || 0); }
function watchJob(job, title, onDone) {
  clearInterval(jobTimer);
  showJob(title, job.mesaj, job.yuzde);
  setBusy(true);
  jobTimer = setInterval(async () => {
    const j = await api(`/api/job/${job.id}`);
    showJob(title, j.mesaj, j.yuzde, j.durum === "hata" || j.durum === "iptal");
    if (j.durum === "bitti" || j.durum === "hata" || j.durum === "iptal") {
      clearInterval(jobTimer);
      setBusy(false);
      if (j.durum === "iptal") { hideJob(1500, "Durduruldu"); return; }
      if (j.durum === "hata") { addMsg("bot", "⚠️ " + j.hata); hideJob(6000); setTab("asistan"); }
      else { hideJob(2500); onDone && onDone(j.sonuc); }
    }
  }, 700);
}
async function stopAll() {
  try {
    const r = await api("/api/isler/durdur", {});
    clearInterval(jobTimer); setBusy(false);
    hideJob(1200, "Durduruldu");
    S.kuyruk = r.kuyruk; try { renderQueue(); } catch (e) {}
    if (window.LIVE) { LIVE.izStop = typeof lvStopSig === "function" ? lvStopSig() : null; LIVE.izBusy = false; clearTimeout(LIVE.izT); const n = $("#lvIzNote"); n && n.classList.add("hidden"); }
    const gr = r.geri_alinan || [];
    if (gr.length && S.edit) { try { await loadEdit(S.edit.kaynak); } catch (e) {} }
    const msg = r.durdurulan ? `⏹ ${r.durdurulan} işlem durduruldu. Sıradaki işler iptal edildi.` +
      (gr.length ? `\n↩️ Durdurulan komut${gr.length > 1 ? "lar" : ""} geri alındı: ${gr.map(t => "“" + t + "”").join(", ")}. Yeni komutun temiz başlar.` : "") : "Çalışan ya da sırada bekleyen işlem yoktu.";
    addMsg("bot", msg);
    if ($("#stopText")) $("#stopText").textContent = msg.replace("⏹ ", "").split("\n")[0];
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
}
$("#btnStopAll").onclick = stopAll;
$("#btnJobStop").onclick = stopAll;
function setBusy(b) { S.busy = b; ["#btnRender", "#btnRenderPrev", "#btnLearn", "#btnPlanNew", "#btnRenderPlan", "#btnBatch", "#btnCapGen", "#btnEdSave", "#btnEdPrev"].forEach(s => $(s).disabled = b); }
async function onRendered(res) {
  addMsg("bot", `✅ Edit hazır: ${res.ad}`);
  S.cur.plan = res.plan; drawTimeline(res.plan); renderCaptions(); renderClipEditor();
  S.folder = "cikti";
  await refresh();
  play(res.cikti, res.ad, "Yeni edit");
}
async function startRender(preview, newPlan = true) {
  try { watchJob(await api(`/api/render/${S.sid}`, {onizleme: preview, yeni_plan: newPlan}), preview ? "Önizleme" : "Edit", onRendered); }
  catch (e) { addMsg("bot", "⚠️ " + e.message); }
}
$("#btnRender").onclick = () => startRender(false);
$("#btnRenderPrev").onclick = () => startRender(true);
$("#btnBatch").onclick = async () => {
  const n = S.state.klasorler.ham.dosyalar.length;
  if (!n) return addMsg("bot", "Ham videolar klasörü boş.");
  if (!confirm(`${n} ham videonun her biri "${st().ad}" stiliyle ayrı ayrı editlenecek. Devam?`)) return;
  try {
    watchJob(await api(`/api/batch/${S.sid}`, {onizleme: $("#chkPreview").checked}), "Toplu edit", async r => {
      addMsg("bot", `📦 Toplu edit bitti: ${r.ciktilar.length} video hazır.` + (r.hatalar.length ? `\n⚠️ Atlananlar:\n${r.hatalar.join("\n")}` : ""));
      S.folder = "cikti"; await refresh();
      if (r.ciktilar[0]) play(r.ciktilar[0].cikti, r.ciktilar[0].ad, "Toplu edit");
    });
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
};
$("#btnLearn").onclick = async () => {
  try {
    const job = await api(`/api/learn/${S.sid}`, {not: $("#learnNote").value});
    addMsg("bot", "Referans videoları inceliyorum...");
    watchJob(job, "Referanslar öğreniliyor", async res => {
      await loadStyle(S.sid);
      addMsg("bot", "✨ " + res.cevap + (st().aciklama ? "\n\n" + st().aciklama : ""));
    });
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
};

// --------------------------------------------------------------- sohbet
function addMsg(who, text, src) {
  const log = $("#chatLog");
  log.insertAdjacentHTML("beforeend", `<div class="msg ${who}"><span class="mt">${esc(text)}</span>${src ? `<span class="src">${src}</span>` : ""}<span class="mact"><button data-mcopy="1" title="Kopyala">⧉</button>${who === "user" ? `<button data-medit="1" title="Komut kutusuna geri al, düzenle">✎</button>` : ""}</span></div>`);
  log.scrollTop = log.scrollHeight;
}
async function send() {
  const text = $("#chatText").value.trim();
  if (!text) return;
  $("#chatText").value = ""; chatGrow();
  if (S.mode === "duzenle") return edSend(text);
  addMsg("user", `[${st().ad}] ${text}`);
  $("#btnSend").disabled = true;
  try {
    const r = await api("/api/command", {stil_id: S.sid, metin: text, onizleme: $("#chkPreview").checked});
    addMsg("bot", r.cevap, r.kaynak === "claude" ? "Claude" : "Yerel asistan");
    S.cur = {...S.cur, ...r};
    renderStyle();
    if (r.is) watchJob(r.is, "Edit", onRendered);
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
  $("#btnSend").disabled = false;
}
$("#btnSend").onclick = send;
$("#chatText").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
function chatGrow() { const c = $("#chatText"); c.style.height = "auto"; c.style.height = Math.min(160, c.scrollHeight + 2) + "px"; }
$("#chatText").addEventListener("input", chatGrow);
$("#chatLog").addEventListener("click", e => {
  const m = e.target.closest(".msg");
  if (!m) return;
  const txt = m.querySelector(".mt").textContent.replace(/^\[✂️ [^\]]*\] /, "");
  if (e.target.closest("[data-mcopy]")) { panoYaz(txt); e.target.textContent = "✓"; setTimeout(() => { e.target.textContent = "⧉"; }, 1200); }
  if (e.target.closest("[data-medit]")) { const c = $("#chatText"); c.value = txt; chatGrow(); c.focus(); c.setSelectionRange(txt.length, txt.length); }
});

// --------------------------------------------------------------- ayarlar
$("#btnSettings").onclick = () => {
  const m = S.state.klasorler.muzik.dosyalar;
  $("#musicSel").innerHTML = `<option value="">İlk müzik (otomatik)</option><option value="__yok__">Müziksiz</option>` +
    m.map(d => `<option value="${esc(d.ad)}">${esc(d.ad)}</option>`).join("");
  $("#musicSel").value = S.state.muzik_ayar || "";
  $("#whisperSel").innerHTML = Object.entries(S.state.whisper_boyutlar).map(([k, v]) => `<option value="${k}">${k} (${v})${k === "small" ? " · önerilen" : ""}</option>`).join("");
  $("#whisperSel").value = S.state.whisper_model;
  $("#dataDir").textContent = S.state.veri_klasoru;
  gpuInfo(S.state.donanim);
  renderUpdInfo(S.state.guncelleme);
  $("#modal").classList.remove("hidden");
};
$("#btnCloseModal").onclick = () => $("#modal").classList.add("hidden");
function gpuInfo(g) {
  g = g || {};
  $("#gpuSel").value = g.mod === "acik" ? "acik" : "kapali";
  $("#gpuText").textContent = g.mod !== "acik" ? "Kaydetme işlemciyle yapılır (en sorunsuz). İstersen ekran kartını açıp deneyebilirsin."
    : !g.denetlendi ? "Ekran kartı henüz denetlenmedi; ↻ Denetle'ye bas." : g.kodlayici ? `✅ Bulundu: ${g.ad}. Kaydetme ekran kartıyla hızlanır.`
    : "Uygun ekran kartı kodlayıcısı bulunamadı; işlemci ile kaydedilir.";
}
$("#btnGpuCheck").onclick = async () => {
  $("#gpuText").textContent = "Denetleniyor…";
  try { const g = await api("/api/donanim/denetle", {}); S.state.donanim = g; gpuInfo(g); } catch (e) { $("#gpuText").textContent = e.message; }
};
$("#btnSaveSettings").onclick = async () => {
  const body = {muzik: $("#musicSel").value, whisper_model: $("#whisperSel").value, donanim: $("#gpuSel").value};
  if ($("#apiKey").value.trim()) body.api_key = $("#apiKey").value.trim();
  await api("/api/settings", body);
  $("#apiKey").value = "";
  $("#modal").classList.add("hidden");
  refresh();
};

// --------------------------------------------------------------- başlat
async function refresh() {
  S.state = await api("/api/state");
  const pill = $("#aiPill");
  pill.className = "pill " + (S.state.ai ? "on" : "off");
  pill.textContent = S.state.ai ? "● Claude bağlı" : "● Yerel asistan";
  pill.title = S.state.ai ? "" : "Ayarlar'dan Claude API anahtarı eklersen serbest konuşabilirsin";
  const ff = (S.state.bilesenler || {}).ffmpeg;
  if (ff && ff.durum === "indiriliyor") {
    showJob("İlk kurulum", ff.mesaj, ff.yuzde); S.compWait = true;
    clearTimeout(S.compT); S.compT = setTimeout(refresh, 1500);
  } else if (S.compWait) {
    S.compWait = false;
    if (ff && ff.durum === "hata") { showJob("İlk kurulum", ff.mesaj, 0, true); addMsg("bot", "⚠️ " + ff.mesaj + "\nUygulamayı internete bağlıyken yeniden açınca tekrar denenir."); }
    else { hideJob(1500, "FFmpeg hazır ✓"); addMsg("bot", "✅ İlk kurulum tamamlandı, FFmpeg hazır."); }
  }
  renderUpdInfo(S.state.guncelleme);
  if (!S.cur) return;
  try { const c = await api(`/api/style/${S.sid}`); S.cur.referanslar = c.referanslar; } catch {}
  renderFolders();
}
// =============================================================== VİDEO DÜZENLE MODU
S.mode = localStorage.getItem("mod") || "sablon";
S.ruzo = S.mode === "ruzo";
if (S.ruzo) S.mode = "duzenle";
S.edit = null; S.edSaveT = null; S.markA = null; S.lastPrev = null; S.edClip = 0;
const ED_OPT = {
  oran: [["orijinal", "Orijinal"], ["9:16", "9:16 Dikey"], ["16:9", "16:9 Yatay"], ["1:1", "1:1 Kare"], ["4:5", "4:5"]],
  dolgu: [["bulanik", "Bulanık arka plan"], ["siyah", "Siyah kenar"], ["kirp", "Kırp (doldur)"], ["takip", "🎯 Akıllı kadraj"]],
  filtre: [["yok", "Yok"], ["siyah_beyaz", "S/B"], ["sepya", "Sepya"], ["sinematik", "Sinematik"], ["sicak", "Sıcak"], ["soguk", "Soğuk"], ["vintage", "Vintage"], ["canli", "Canlı"], ["soluk", "Soluk"], ["dram", "Dramatik"]],
  gecis: [["kesme", "Kesme"], ["fade", "Fade"], ["flash", "Flash"], ["zoom", "Zoom"], ["kaydirma", "Kaydırma"], ["karartma", "Karartma"], ["glitch", "Glitch"]],
};
const GECIS_ICON = {fade: "◐", flash: "✦", zoom: "⊕", kaydirma: "»", karartma: "●", glitch: "▦"};
const ed = () => S.edit.durum;
const curClip = () => S.edit && S.edit.klipler[S.edClip];
const fmtT = x => { x = +x; return x >= 60 ? `${Math.floor(x / 60)}:${(x % 60).toFixed(1).padStart(4, "0")}` : `${x.toFixed(1)} sn`; };

function setMode(m) {
  const rz = m === "ruzo";
  if (rz) m = "duzenle";
  const wasRz = S.ruzo;
  S.ruzo = rz;
  ED_TABS = rz ? RUZO_TABS : DUZ_TABS;
  if (rz && !wasRz) S.edTab = "ruzo";
  if (!ED_TABS.some(t => t[0] === S.edTab)) S.edTab = ED_TABS[0][0];
  S.mode = m;
  localStorage.setItem("mod", rz ? "ruzo" : m);
  document.body.classList.toggle("m-duzenle", m === "duzenle");
  document.body.classList.toggle("m-ruzo", rz);
  $$("#appMode button").forEach(b => b.classList.toggle("on", b.dataset.mode === (rz ? "ruzo" : m)));
  $("#chatText").placeholder = m === "duzenle"
    ? 'Komut yaz… örn: "ilk 3 saniyeyi sil, b_roll\'u sona ekle, klipler arasına fade koy, 9:16 yap, kaydet"'
    : 'Komut yaz… örn: "daha hızlı kes, flash geçiş, siyah beyaz, altyazı ekle, editle"';
  if (m === "duzenle") {
    setTab("asistan");
    if (S.folder === "ref") { S.folder = "ham"; }
    renderFolders();
    renderEdit();
  } else if (S.cur) { renderFolders(); renderHistory(); }
}
$$("#appMode button").forEach(b => b.onclick = () => {
  if (b.dataset.mode === (S.ruzo ? "ruzo" : S.mode)) return;
  setMode(b.dataset.mode);
  addMsg("bot", b.dataset.mode === "ruzo"
    ? "💎 RÜZO SPECIAL · Instagram / TikTok modu. Videolarını yüklediğinde hiçbir şey otomatik yapılmaz.\n1) Soldan videolarına tıkla / ＋ ile ekle, alttaki zaman çizelgesinde sırala ve kes.\n2) Sağda “🔍 Analiz et”: fade, kesim kararmaları, animasyonlu altyazı, hook + başlık ve Reels kapağı ÖNERİLİR.\n3) İstemediğinin işaretini kaldır, değerleri değiştir.\n4) “✂ EDIT”e bas: yalnız işaretliler uygulanır.\n5) İzle, beğenmediğini zaman çizelgesinden tek tek sil, “💾 Aktar”dan Reels / TikTok için kaydet."
    : b.dataset.mode === "duzenle"
    ? "✂️ Video Düzenle modu. Soldan bir videoya tıkla. Başka videoları eklemek için kartlarındaki ＋'ya bas ya da aşağıdaki klip şeridine sürükle.\nSonra ne istediğini yaz: \"ilk 3 saniyeyi sil\", \"2. klibi 2 kat hızlandır\", \"klipler arasına fade koy\", \"9:16 yap\", \"müzik ekle\", \"başa 'Merhaba' yazısı ekle\"… Bitince \"kaydet\" de."
    : "✨ Şablon Edit modu. Stil seç, ham videoları ekle ve \"editle\" de.");
});

async function loadEdit(yol) {
  try {
    S.edit = await api("/api/edit?yol=" + encodeURIComponent(yol));
    S.markA = null; S.lastPrev = null; S.edClip = 0;
    renderEdit();
    playClip(0);
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
}
function applyEdit(r) {
  S.edit = r;
  S.edClip = Math.max(0, Math.min(S.edClip, r.klipler.length - 1));
  renderEdit();
}
function playClip(i, t) {
  const c = S.edit && S.edit.klipler[i];
  if (!c) return;
  play(c.yol, c.ad, `${S.edit.klipler.length > 1 ? (i + 1) + ". klip · " : ""}${c.boyut} · ${fmtT(c.sure)} · orijinal`, t);
}

function renderEdit() {
  const has = !!S.edit;
  ["#btnEdReset", "#btnInHere", "#btnOutHere", "#btnMarkA", "#btnCutB", "#btnShowSrc", "#btnLive"].forEach(s => $(s).disabled = !has || !curClip());
  if (!S.busy) ["#btnEdSave", "#btnEdPrev"].forEach(s => $(s).disabled = !has || !S.edit.klipler.length);
  $("#btnShowPrev").disabled = !S.lastPrev;
  if (!has) {
    $("#edSummary").innerHTML = `<div class="hint">Henüz video seçilmedi.</div>`;
    $("#edInspector").innerHTML = ""; $("#edHistory").innerHTML = ""; $("#etBar").innerHTML = ""; $("#edCount").textContent = "";
    $("#etLayers").classList.add("hidden");
    $("#etClips").innerHTML = `<div class="eadd">Soldan bir videoya tıkla</div>`; $("#etLabel").textContent = "";
    if (typeof ztDraw === "function") ztDraw();
    $("#btnUndo").disabled = $("#btnRedo").disabled = true;
    if (window.LIVE && LIVE.on) lvStop();
    return;
  }
  const E = S.edit, n = E.klipler.length;
  $("#edName").textContent = "✂️ " + E.ad;
  $("#edMeta").textContent = n ? `${n} klip · sonuç ${fmtT(E.cikis_suresi)}` + (n === 1 ? ` · orijinal ${E.klipler[0].boyut}, ${fmtT(E.klipler[0].sure)}` : "")
    : "Projede klip yok. Soldaki videolardan ＋ ile ekle.";
  $("#editInfo").textContent = n ? `${n} klip · sonuç ${fmtT(E.cikis_suresi)}` : "Projede klip yok";
  $("#edCount").textContent = E.ozet.length || "";
  $("#edSummary").innerHTML = E.ozet.length ? E.ozet.map(o => `<div class="ed-item"><span>${esc(o.metin)}</span><button data-rm="${esc(o.anahtar)}" title="Bunu geri al">✕</button></div>`).join("")
    : `<div class="hint">Henüz değişiklik yok. Aşağıdan ayarla ya da asistana yaz.</div>`;
  const g = E.gecmis;
  $("#btnUndo").disabled = !g.geri; $("#btnRedo").disabled = !g.ileri;
  $("#btnUndo").title = g.son[0] ? `Geri al: ${g.son[0].etiket}` : "Geri alınacak adım yok";
  $("#edHistory").innerHTML = g.son.length ? g.son.map(h => `<div class="hitem"><span>${esc(h.etiket)}</span><span class="hint">${new Date(h.zaman * 1000).toLocaleTimeString("tr-TR", {hour: "2-digit", minute: "2-digit"})}</span></div>`).join("") : `<div class="hint">Henüz değişiklik yok.</div>`;
  renderEdInspector();
  drawClipStrip();
  drawLayers();
  drawEditTrack();
  if (typeof ztDraw === "function") ztDraw();
  if (window.LIVE && LIVE.on) lvRefresh();
  if (S.folder === "lut") renderFolders();
}

// ---- klip şeridi
function drawClipStrip() {
  const E = S.edit, tot = Math.max(0.1, E.cikis_suresi);
  const box = $("#etClips");
  const wrapW = Math.max(300, box.clientWidth - 140);
  box.innerHTML = E.klipler.map((c, i) => {
    const w = Math.max(84, Math.round(wrapW * c.uzunluk / tot));
    const tr = i && c.gecis !== "kesme" ? `<span class="tr" title="Geçiş: ${esc(c.gecis)}">${GECIS_ICON[c.gecis] || "✦"}</span>` : "";
    return `<div class="eclip ${i === S.edClip ? "sel" : ""} ${c.yok ? "missing" : ""}" draggable="true" data-i="${i}" style="width:${w}px;background-image:url('/api/thumb?yol=${encodeURIComponent(c.yol)}')" title="${esc(c.ad)}">
      ${tr}<span class="no">${i + 1}</span><button class="x" data-x="${i}" title="Klibi projeden çıkar">✕</button>
      <span class="nm">${esc(c.ad)}</span><span class="du">${c.yok ? "dosya bulunamadı" : fmtT(c.uzunluk)}</span></div>`;
  }).join("") + `<div class="eadd" title="Soldaki videoyu buraya sürükle ya da kartındaki ＋'ya bas">＋ Video sürükle</div>`;
  const c = curClip();
  $("#etLabel").textContent = c ? `${E.klipler.length > 1 ? S.edClip + 1 + ". klip · " : ""}${c.ad} · kaynak ${fmtT(c.sure)} → ${fmtT(c.uzunluk)}` : "";
}
$("#etClips").addEventListener("click", e => {
  const x = e.target.closest("[data-x]");
  if (x) { e.stopPropagation(); return edRemoveClip(+x.dataset.x); }
  const c = e.target.closest(".eclip");
  if (!c) return;
  S.edClip = +c.dataset.i; S.markA = null;
  renderEdit();
  if (window.LIVE && LIVE.on) lvSeek(S.edit.klipler[S.edClip].bas + 0.01);
  else playClip(S.edClip);
});
let dragClip = null;
$("#etClips").addEventListener("dragstart", e => { const c = e.target.closest(".eclip"); if (c) { dragClip = +c.dataset.i; e.dataTransfer.setData("text/plain", "klip"); } });
$("#etClips").addEventListener("dragover", e => {
  e.preventDefault();
  $$("#etClips .eclip").forEach(x => x.classList.remove("over"));
  const c = e.target.closest(".eclip");
  if (c) c.classList.add("over"); else $("#etClips").classList.add("drag");
});
$("#etClips").addEventListener("dragleave", e => { if (!e.relatedTarget || !$("#etClips").contains(e.relatedTarget)) { $("#etClips").classList.remove("drag"); $$("#etClips .eclip").forEach(x => x.classList.remove("over")); } });
$("#etClips").addEventListener("drop", e => {
  e.preventDefault();
  $("#etClips").classList.remove("drag");
  $$("#etClips .eclip").forEach(x => x.classList.remove("over"));
  if (!S.edit) return;
  const target = e.target.closest(".eclip");
  const to = target ? +target.dataset.i : ed().klipler.length;
  const vid = e.dataTransfer.getData("text/gorildev-video");
  if (vid) return edAddClip(vid, to);
  if (dragClip == null || dragClip === to) return;
  const list = ed().klipler, item = list.splice(dragClip, 1)[0];
  const at = to > dragClip ? to - 1 : to;
  list.splice(Math.min(at, list.length), 0, item);
  S.edClip = Math.min(at, list.length - 1);
  dragClip = null;
  edQueueSave("Klip sırası değişti");
});
function edAddClip(yol, at) {
  if (!S.edit) return loadEdit(yol);
  const list = ed().klipler;
  const pos = at == null ? list.length : at;
  const g = list[1] ? list[1].gecis : "kesme";          // önceki geçişlerle aynı geçişi kullan
  list.splice(pos, 0, {yol, gecis: g});
  S.edClip = pos;
  edQueueSave(`Klip eklendi: ${yol.split("/").pop()}`);
  addMsg("bot", `➕ ${yol.split("/").pop()} projeye ${pos + 1}. klip olarak eklendi.`);
}
function edRemoveClip(i) {
  const c = S.edit.klipler[i];
  ed().klipler.splice(i, 1);
  if (S.edClip >= ed().klipler.length) S.edClip = Math.max(0, ed().klipler.length - 1);
  edQueueSave(`Klip çıkarıldı: ${c.ad}`);
}

const DUZ_TABS = [["hizli", "🪄", "Hızlı"], ["kurgu", "✂", "Kurgu"], ["ses", "🎵", "Ses"], ["yazi", "🅣", "Yazı"], ["efekt", "✨", "Efekt"], ["aktar", "💾", "Aktar"]];
const RUZO_TABS = [["ruzo", "💎", "RÜZO"], ["kurgu", "✂", "Kurgu"], ["ses", "🎵", "Müzik"], ["yazi", "🅣", "Yazı"], ["efekt", "✨", "Efekt"], ["aktar", "💾", "Aktar"]];
let ED_TABS = S.ruzo ? RUZO_TABS : DUZ_TABS;
S.edTab = ({duzenle: "kurgu"})[localStorage.getItem("edTab")] || localStorage.getItem("edTab") || "hizli";
if (!ED_TABS.some(t => t[0] === S.edTab)) S.edTab = ED_TABS[0][0];
S.cat = null;
S.pg = {yazi: "orta", stk: "sag_ust"};
S.gClosed = new Set(JSON.parse(localStorage.getItem("gKapali") || '["solma","goruntu","sesdeg","logo","katman","kisayol","gecmis"]'));
async function loadCat() { try { S.cat = await api("/api/sfx"); if (S.edit && S.mode === "duzenle") { renderEdInspector(); drawLayers(); } } catch (e) { S.cat = null; } }
const MOMENTARY = {sallanma: 1, zoom_vurus: 1, flas: 1, glitch: 1};
const VFX_ICON = {sallanma: "📳", zoom_vurus: "💥", flas: "⚡", glitch: "▦", rgb: "🌈", bulanik: "🌫", siyah_beyaz: "◑", negatif: "🔄", film: "🎞", parlama: "✨"};
const SFX_ICON = {"Geçiş": "💨", "Vurgu": "🔔", "Darbe": "💥", "Sinematik": "🎬", "Elektronik": "⚡", "Komik": "😂", "Ortam": "🌿", "Diğer": "🎚"};
const KONUM_OPT = [["sag_ust", "Sağ üst"], ["sol_ust", "Sol üst"], ["sag_alt", "Sağ alt"], ["sol_alt", "Sol alt"], ["orta", "Orta"], ["tam", "Tam ekran"]];
const RENK_OPT = [["beyaz", "Beyaz"], ["sari", "Sarı"], ["kirmizi", "Kırmızı"], ["#2E9BFF", "Mavi"], ["yesil", "Yeşil"], ["pembe", "Pembe"], ["turuncu", "Turuncu"]];
const colorOpts = v => RENK_OPT.some(o => o[0] === v) || !v ? RENK_OPT : [...RENK_OPT, [v, v]];
const POS9 = ["sol_ust", "ust", "sag_ust", "sol", "orta", "sag", "sol_alt", "alt", "sag_alt"];
const SABLON_RENK = ["#ff3d7f", "#ffb020", "#22c55e", "#2e9bff", "#ff6bd5", "#8b6cff", "#ffd23f"];

function grp(title, body, id, cls = "") {
  const open = !(id && S.gClosed.has(id));
  return `<details class="group fold ${cls}" ${id ? `data-g="${id}"` : ""} ${open ? "open" : ""}><summary class="gt">${title}</summary><div class="gb">${body}</div></details>`;
}
function optList(pairs, sel) { return pairs.map(([v, l]) => `<option value="${esc(v)}" ${v === sel ? "selected" : ""}>${esc(l)}</option>`).join(""); }
function posGrid(id, sel) {
  return `<div class="posgrid" data-pg="${id}" title="Ekrandaki konum">${POS9.map(p => `<button class="${p === sel ? "on" : ""}" data-pos="${p}" title="${esc((S.cat?.yazi_konumlari || {})[p] || p)}"><i></i></button>`).join("")}</div>`;
}
const stkName = ad => ad === "geri_sayim" ? "⏱ Geri sayım" : ((S.cat?.cikartmalar || []).find(c => c.anahtar === ad)?.ad || ad);

function renderEdInspector() {
  const d = ed(), c = curClip(), n = S.edit.klipler.length, cat = S.cat || {};
  const mus = [["", "Müzik yok"], ...S.edit.muzikler.filter(m => !m.kutuphane).map(m => [m.yol, "📁 " + m.ad]), ...(cat.muzik || []).map(m => [m.anahtar, "🎼 " + m.ad])];
  const tabs = `<div class="ed-tabs">${ED_TABS.map(([k, ic, l], i) => `<button data-etab="${k}" class="${k === S.edTab ? "on" : ""}" title="${l} (${i + 1})"><span class="ic">${ic}</span>${l}</button>`).join("")}</div>`;
  let html = "";
  const T = S.edTab;
  if (T === "ruzo" && typeof ruzoHtml === "function") html += ruzoHtml();
  if (T === "hizli" && S.rzRitim && typeof ruzoRitimHtml === "function") html += ruzoRitimHtml();
  if (T === "hizli") {
    html += grp("🪄 Tek tıkla şablon", `<div class="hint">Videona hazır bir tarz uygular: format, geçişler, müzik, efektler, altyazı. Beğenmezsen ↶ Geri al.</div>
      <div class="tpl-grid">${(cat.sablonlar || []).map((s, i) => `<button class="tpl" data-sablon="${s.anahtar}" style="--c:${SABLON_RENK[i % SABLON_RENK.length]}"><b>${esc(s.ad)}</b><span>${esc(s.aciklama)}</span></button>`).join("")}</div>`, "sablon");
    html += grp("🧠 Akıllı kurgu", `<div class="smart-grid">
        <button class="smart" data-zt-run="sessiz"><b>🔇 Boşlukları bul</b><span>Sessiz yerleri işaretler, sen onaylayınca keser</span></button>
        <button class="smart" data-ozet="1"><b>⭐ Özet çıkar</b><span>En hareketli / sesli anlar</span></button>
        <button class="smart" data-zt-run="ritim"><b>🥁 Ritim önerileri</b><span>Vuruş, drop, sahne · onaylayınca uygulanır</span></button>
        <button class="smart" data-cmd="her geçişe whoosh sesi koy"><b>💨 Geçiş sesleri</b><span>Her geçişe whoosh</span></button>
        <button class="smart" data-hook="1"><b>🪝 Hook ekle</b><span>En çarpıcı anı başa koyar</span></button>
        <button class="smart" data-cmd="akıllı kadraj"><b>🎯 Akıllı kadraj</b><span>Dikeyde konuyu takip eder</span></button>
      </div>
      <div class="row gap6 smart-row"><span class="hint">Özet süresi</span><input type="number" id="ozetSn" min="5" max="180" step="5" value="30"><span class="hint">sn</span></div>`, "akilli");
    const kp = S.lastKapak && S.lastKapak.kaynak === S.edit.kaynak ? S.lastKapak : null;
    html += grp("🖼 Kapak resmi (thumbnail)", `<div class="ed-add">
      <input class="full" id="kpBaslik" placeholder="Başlık (örn. İNANILMAZ GOL!)" value="${esc(S.kpBaslik || "")}">
      <select id="kpRenk">${optList(RENK_OPT, S.kpRenk || "sari")}</select>
      <select id="kpKonum">${optList([["alt", "Başlık altta"], ["ust", "Başlık üstte"], ["orta", "Başlık ortada"]], S.kpKonum || "alt")}</select>
      <select class="full" id="kpStk">${optList([["", "Çıkartma yok"], ...(cat.cikartmalar || []).filter(s => !s.metinli && s.anahtar !== "abone").map(s => [s.anahtar, s.ad])], S.kpStk || "")}</select>
      <button class="accent full" id="btnKapak">🖼 Kapak oluştur</button></div>
      <div class="hint">Videodaki en net, en canlı kareyi seçer, başlığı büyük ve okunaklı yazar. Çıktılar klasörüne JPG kaydedilir.</div>
      ${kp ? `<div class="kapak-prev" data-kapak-show="1"><img src="/api/resim?yol=${encodeURIComponent(kp.cikti)}&t=${kp.ts}"><span class="hint">${esc(kp.ad)}</span></div>` : ""}`, "kapak");
  }
  if (T === "kurgu") {
    if (c && c.kare >= 0) {
      const i = S.edClip, p = `klipler.${i}`;
      html += grp(`<span>⏸ ${i + 1}. klip · donmuş kare</span><span class="hint gt-r">${esc(c.ad)}</span>`, `
        <div class="hint">Kaynağın ${fmtT(c.kare)} anındaki kare ekranda duruyor.</div>
        ${ctlHtml(["range", `${p}.kare_sure`, "Süre (sn)", 0.3, 10, 0.1], (d.klipler[i] || {}).kare_sure)}
        ${i > 0 ? `<div class="sub">✦ Geçiş</div>${ctlHtml(["chips", `${p}.gecis`, null, ED_OPT.gecis], d.klipler[i].gecis)}` : ""}
        <div class="ed-row">${n > 1 ? `<button class="ghost sm" data-mv="-1" ${i === 0 ? "disabled" : ""}>◀</button><button class="ghost sm" data-mv="1" ${i === n - 1 ? "disabled" : ""}>▶</button>` : ""}
        <button class="ghost sm danger" data-del-clip="1">🗑 Çıkar</button></div>`, "klip");
    } else if (c) {
      const i = S.edClip, D = Math.max(1, c.sure), p = `klipler.${i}`;
      const sc = d.klipler[i] || {};
      const hareket = [["yok", "Yok"], ...Object.entries(cat.hareketler || {})];
      const rampa = [["yok", "Sabit"], ...Object.entries(cat.rampalar || {})];
      html += grp(`<span>${n > 1 ? `🎬 ${i + 1}. klip` : "✂ Kes ve hız"}</span><span class="hint gt-r">${esc(c.ad)}</span>`, `
        ${[["range", `${p}.kes.bas`, "Başlangıç (sn)", 0, D, 0.1], ["range", `${p}.kes.son`, "Bitiş (0 = son)", 0, D, 0.1],
           ["range", `${p}.hiz`, "Hız", 0.25, 4, 0.05]].map(it => ctlHtml(it, getP(d, it[1]))).join("")}
        <div class="sub">📈 Hız rampası ${sc.rampa && sc.rampa !== "yok" ? `<span class="badge">açık</span>` : ""}</div>${ctlHtml(["chips", `${p}.rampa`, null, rampa], sc.rampa || "yok")}
        <div class="row gap12 wrap toggles2">${ctlHtml(["toggle", `${p}.ters`, "⏪ Tersten"], sc.ters)}${ctlHtml(["toggle", `${p}.sessiz`, "🔇 Sessiz"], sc.sessiz)}</div>
        ${ctlHtml(["range", `${p}.seviye`, "🔊 Klip sesi", 0, 2, 0.05], sc.seviye ?? 1)}
        <div class="clip-tools"><button class="ghost sm" data-split="1" title="Oynatıcıdaki anda klibi ikiye böl">✂ Şu anda böl</button>
          <button class="ghost sm" data-freeze="1" title="Oynatıcıdaki kareyi dondur">⏸ Kareyi dondur</button>
          <input type="number" id="frzSn" min="0.3" max="10" step="0.5" value="${S.frzSn || 2}" title="Donma süresi (sn)"><span class="hint">sn · an: ${fmtT(simdiOut())}</span></div>
        <div class="sub">🎥 Kamera hareketi</div>${ctlHtml(["chips", `${p}.hareket`, null, hareket], sc.hareket)}
        ${i > 0 ? `<div class="sub">✦ Geçiş (${i}. → ${i + 1}. klip)</div>${ctlHtml(["chips", `${p}.gecis`, null, ED_OPT.gecis], sc.gecis)}${ctlHtml(["range", `${p}.gecis_suresi`, "Geçiş süresi", 0.1, 2, 0.05], sc.gecis_suresi)}` : ""}
        <div class="ed-row">${n > 1 ? `<button class="ghost sm" data-mv="-1" ${i === 0 ? "disabled" : ""}>◀</button><button class="ghost sm" data-mv="1" ${i === n - 1 ? "disabled" : ""}>▶</button>` : ""}
        <button class="ghost sm" data-dup="1">⧉ Kopyala</button><button class="ghost sm danger" data-del-clip="1">🗑 Çıkar</button></div>
        ${n > 1 ? `<div class="ed-row"><button class="ghost sm" data-allgecis="1">Geçişi hepsine uygula</button><button class="ghost sm" data-allhareket="1">Hareketi hepsine uygula</button></div>` : ""}`, "klip");
    }
    html += grp("▭ Format", ctlHtml(["chips", "format.oran", null, ED_OPT.oran], d.format.oran) + `<div class="sub">Kenarlar</div>` + ctlHtml(["chips", "format.dolgu", null, ED_OPT.dolgu], d.format.dolgu)
      + (d.format.dolgu === "takip" ? `<div class="hint">🎯 Akıllı kadraj: dikey/kare çıktıda kadraj hareketi ve konuyu otomatik takip eder (ilk kayıtta video analiz edilir).</div>` : ""), "format");
    const luts = [["", "Yok"], ...(cat.lutler || []).map(l => [l.anahtar, l.ad])];
    if (d.renk.lut && !luts.some(l => l[0] === d.renk.lut)) luts.push([d.renk.lut, "🎨 " + d.renk.lut.split("/").pop()]);
    html += grp("🎞 Renk paketi (LUT)", ctlHtml(["select", "renk.lut", "LUT", luts], d.renk.lut) + ctlHtml(["range", "renk.lut_guc", "Güç", 0, 1, 0.05], d.renk.lut_guc ?? 1)
      + ctlHtml(["toggle", "renk_esitle", "🎨 Klip renklerini birbirine eşitle"], d.renk_esitle)
      + `<div class="hint">Kendi .cube dosyaların için soldaki 🎨 LUT klasörünü kullan. Farklı kameralardan gelen klipler için "eşitle" renkleri 1. klibe benzetir.</div>`, "lut");
    html += grp("🎨 Renk", [["chips", "renk.filtre", null, ED_OPT.filtre],
      ["range", "renk.parlaklik", "Parlaklık", -0.5, 0.5, 0.01], ["range", "renk.kontrast", "Kontrast", 0.3, 2.5, 0.01],
      ["range", "renk.doygunluk", "Doygunluk", 0, 3, 0.01], ["range", "renk.sicaklik", "Sıcaklık (K)", 2000, 12000, 100],
      ["range", "renk.keskinlik", "Keskinlik", 0, 2, 0.05], ["toggle", "renk.vinyet", "Vinyet"]].map(it => ctlHtml(it, getP(d, it[1]))).join(""), "renk");
    html += grp("⟳ Görüntü", `<div class="ed-row"><button class="ghost sm" data-rot="-90">⟲ Sola</button><button class="ghost sm" data-rot="90">⟳ Sağa</button><span class="hint">${d.dondur}°</span></div>` +
      [["toggle", "aynala", "Aynala (yatay çevir)"], ["toggle", "dikey_cevir", "Baş aşağı"],
       ["range", "yakinlastir", "Yakınlaştır", 1, 3, 0.05], ["toggle", "sabitle", "Titremeyi azalt (sabitle)"]].map(it => ctlHtml(it, getP(d, it[1]))).join(""), "goruntu");
    html += grp("◐ Fade in / out (görüntü ve ses ayrı)", `<div class="sub">🎞 Görüntü</div>` + [["range", "solma.giris", "Fade in (sn)", 0, 5, 0.1], ["range", "solma.cikis", "Fade out (sn)", 0, 5, 0.1]].map(it => ctlHtml(it, getP(d, it[1]))).join("")
      + `<div class="sub">🔊 Ses</div>` + [["range", "solma.ses_giris", "Fade in (sn)", 0, 5, 0.1], ["range", "solma.ses_cikis", "Fade out (sn)", 0, 5, 0.1]].map(it => ctlHtml(it, getP(d, it[1]))).join(""), "solma");
  }
  if (T === "ses") {
    const curM = d.muzik.dosya || "";
    html += grp("🎼 Müzik kütüphanesi", `<div class="hint">Telifsiz, uygulamanın kendi ürettiği parçalar. ▶ dinle · Kullan → videoya ekle.</div>
      <div class="mz-list">${(cat.muzik || []).map(m => `<div class="mz ${m.anahtar === curM ? "on" : ""}">
        <button class="pl" data-mz-play="${m.anahtar}" title="Dinle">${S.mzPlaying === m.anahtar ? "■" : "▶"}</button>
        <div class="grow"><b>${esc(m.ad)}</b><span>${esc(m.aciklama)}</span></div>
        ${m.anahtar === curM ? `<button class="ghost sm" data-mz-use="">✓ Kaldır</button>` : `<button class="ghost sm" data-mz-use="${m.anahtar}">Kullan</button>`}</div>`).join("")}</div>`, "kutuphane");
    html += grp("🔊 Ses ve müzik", [
      ["select", "muzik.dosya", "Müzik", mus], ["range", "muzik.seviye", "Müzik sesi", 0, 2, 0.05],
      ["range", "muzik.bas", "Parçanın kaçıncı sn'sinden", 0, 120, 0.5], ["range", "muzik.giris", "Videoda başlama (sn)", 0, Math.max(1, Math.floor(S.edit.cikis_suresi)), 0.1],
      ["range", "muzik.fade_giris", "Fade in (sn)", 0, 10, 0.1], ["range", "muzik.fade_cikis", "Fade out (sn)", 0, 10, 0.1],
      ["toggle", "ses.ducking", "Konuşma olunca müziği kıs"],
      ["range", "ses.seviye", "Video sesi", 0, 4, 0.05], ["toggle", "ses.sessiz", "Orijinal sesleri kapat"],
      ["toggle", "ses.gurultu_azalt", "Gürültü azalt"], ["toggle", "ses.normalle", "Ses seviyesini dengele"],
      ["toggle", "ses.netlik", "🎙 Podcast sesi (konuşmayı netleştir)"]].map(it => ctlHtml(it, getP(d, it[1]))).join(""), "ses");
    const vk = d.ses_anahtar || [];
    html += grp(`📈 Ses seviyesi eğrisi ${vk.length ? `<span class="cnt">${vk.length}</span>` : ""}`, `<div class="hint">Videonun belli anlarında sesi kıs / aç; noktalar arası yumuşak geçer. Alttaki şeritte sürükleyebilirsin.</div>
      ${vk.map((k, i) => `<div class="vk-row"><span class="hint">${fmtT(k.zaman)}</span><input type="range" min="0" max="2" step="0.05" value="${k.seviye}" data-k="ses_anahtar.${i}.seviye"><span class="val">${Math.round(k.seviye * 100)}%</span><button class="ghost sm x" data-vkdel="${i}">✕</button></div>`).join("")}
      <div class="row gap6 vk-add"><select id="vkLv">${optList([["0", "Sessiz"], ["0.3", "%30"], ["0.6", "%60"], ["1", "Normal"], ["1.5", "%150"]], S.vkLv || "0.3")}</select>
      <button class="ghost sm" id="btnVk">＋ Şu ana (${fmtT(simdiOut())}) nokta</button></div>`, "sesegri");
    const byCat = {};
    for (const e of cat.yerlesik || []) (byCat[e.kategori] = byCat[e.kategori] || []).push(e);
    const user = ((S.state.klasorler.sfx || {}).dosyalar || []).map(f => ({yol: f.yol, ad: f.ad}));
    const gsel = [["", "Yok"], ...(cat.yerlesik || []).map(e => [e.anahtar, e.ad]), ...user.map(u => [u.yol, "📁 " + u.ad])];
    html += grp("🔔 Ses efektleri", `<div class="hint">▶ dinle · isme bas → oynatıcıdaki ana (${fmtT(simdiOut())}) ekle</div>
      ${Object.entries(byCat).map(([k, list]) => `<div class="sub">${SFX_ICON[k] || "🎚"} ${k}</div><div class="sfx-list">${list.map(e => `<span class="sfx" title="${esc(e.aciklama)}"><button class="pl" data-sfx-play="${e.anahtar}">▶</button><button class="nm" data-sfx-add="${e.anahtar}" data-sfx-name="${esc(e.ad)}">${esc(e.ad)}</button></span>`).join("")}</div>`).join("")}
      ${user.length ? `<div class="sub">📁 Senin efektlerin</div><div class="sfx-list">${user.map(u => `<span class="sfx"><button class="pl" data-sfx-play="${esc(u.yol)}">▶</button><button class="nm" data-sfx-add="${esc(u.yol)}" data-sfx-name="${esc(u.ad)}">${esc(u.ad)}</button></span>`).join("")}</div>` : ""}
      <div class="sub">💨 Her geçişte otomatik</div>${ctlHtml(["select", "gecis_sesi", "Geçiş sesi", gsel], d.gecis_sesi)}`, "sfx");
    const voice = [["yok", "Yok"], ...Object.entries(cat.ses_efektleri || {})];
    html += grp("🎙 Ses değiştirici", ctlHtml(["chips", "ses.efekt", null, voice], d.ses.efekt) + `<div class="hint">Sadece konuşmanın sesini değiştirir.</div>`, "sesdeg");
  }
  if (T === "yazi") {
    const anims = Object.entries(cat.animasyonlar || {yok: "Sade"});
    html += grp("🅣 Yazı ekle", `<div class="ed-add">
      <input class="full" id="tTxt" placeholder="Yazı metni">
      <div class="full row gap12 pos-row">${posGrid("yazi", S.pg.yazi)}<div class="grow col gap6">
        <select id="tHazir" title="Hazır yazı stili">${optList([["", "✨ Hazır stil seç…"], ...Object.entries(cat.yazi_hazir || {}).map(([k, v]) => [k, v[0]])], S.tHazir || "")}</select>
        <select id="tRenk" title="Renk">${optList(RENK_OPT, "beyaz")}</select>
        <select id="tStil" title="Görünüm">${optList(Object.entries(cat.yazi_stilleri || {kontur: "Konturlu"}), "kontur")}</select>
        <select id="tFont" title="Yazı tipi">${optList(Object.entries(cat.fontlar || {arial_kalin: "Arial kalın"}), "arial_kalin")}</select>
        <select id="tBoy" title="Boyut">${optList([["55", "Küçük"], ["80", "Normal"], ["120", "Büyük"], ["170", "Dev"]], "80")}</select></div></div>
      <select id="tKenar" title="Kenar (kontur) rengi">${optList([["siyah", "Kenar: siyah"], ["beyaz", "Kenar: beyaz"], ["sari", "Kenar: sarı"], ["kirmizi", "Kenar: kırmızı"], ["#2E9BFF", "Kenar: mavi"]], "siyah")}</select>
      <select id="tArka" title="Arka plan rengi (kutulu stillerde)">${optList([["", "Arka: otomatik"], ["#000000", "Arka: siyah"], ["#ffffff", "Arka: beyaz"], ["#FFD400", "Arka: sarı"], ["#E1306C", "Arka: pembe"], ["#C8102E", "Arka: kırmızı"], ["#2E9BFF", "Arka: mavi"]], "")}</select>
      <select id="tKal" title="Kenar kalınlığı">${optList([["0.5", "İnce kenar"], ["1", "Normal kenar"], ["1.8", "Kalın kenar"], ["2.6", "Çok kalın"]], "1")}</select>
      <label class="chk"><input type="checkbox" id="tGolge"> Gölge</label><label class="chk"><input type="checkbox" id="tUpper"> BÜYÜK HARF</label>
      <select id="tAnim" title="Giriş animasyonu">${optList(anims, "pop")}</select>
      <select id="tCikis" title="Çıkış animasyonu">${optList(Object.entries(cat.cikis_animasyonlari || {yok: "Yok"}).map(([k, v]) => [k, "Çıkış: " + v]), "yok")}</select>
      <input id="tSure" type="number" step="0.5" min="0.5" value="3" title="Ekranda kalma süresi (sn)" placeholder="Süre sn">
      <label class="chk full"><input type="checkbox" id="tSes"> Çıkarken "pop" sesi</label>
      <button class="accent full" id="btnAddText">＋ Oynatıcıdaki ana (${fmtT(simdiOut())}) ekle</button></div>`, "yaziekle");
    if (d.yazilar.length) html += grp(`🅣 Yazılar <span class="cnt">${d.yazilar.length}</span>`, d.yazilar.map((y, i) => `<div class="txt-row"><span class="grow">"${esc(y.metin.slice(0, 20))}" <span class="hint">${fmtT(y.bas)}${y.son ? "–" + fmtT(y.son) : "→"}</span></span>
      <select data-k="yazilar.${i}.konum" title="Konum (canlı önizlemede yazıyı sürükleyerek her yere taşıyabilirsin)">${y.x >= 0 || y.y >= 0 ? `<option value="${y.konum}" selected>✋ Serbest</option>` : ""}${optList(Object.entries(cat.yazi_konumlari || {orta: "orta"}), y.x >= 0 || y.y >= 0 ? "" : y.konum)}</select>
      <select data-k="yazilar.${i}.animasyon" title="Animasyon">${optList(anims, y.animasyon)}</select><button class="ghost sm x" data-ydel="${i}" title="Sil">✕</button></div>`).join(""), "yazilar");
    html += grp("😀 Çıkartma & emoji", `<div class="stk-grid">${(cat.cikartmalar || []).filter(s => s.anahtar !== "abone").map(s => `<button class="stk" data-stk="${s.anahtar}" title="${esc(s.ad)}${s.metinli ? " (yazılı)" : ""}"><img loading="lazy" src="/api/cikartma?ad=${s.anahtar}&px=72" alt=""></button>`).join("")}</div>
      <div class="row gap12 pos-row">${posGrid("stk", S.pg.stk)}<div class="grow col gap6">
        <select id="stkAnim">${optList([["pop", "Pop (zıplayarak gelir)"], ["zipla", "Zıpla"], ["salla", "Salla"], ["yok", "Sabit"]], S.stkAnim || "pop")}</select>
        <select id="stkBoy">${optList([["14", "Küçük"], ["22", "Normal"], ["32", "Büyük"]], S.stkBoy || "22")}</select>
        <input id="stkMetin" placeholder="Balon yazısı (konuşma balonu)" maxlength="30"></div></div>
      <div class="sub">Hazır animasyonlar</div>
      <div class="smart-grid">
        <button class="smart" data-ozel="abone"><b>🔔 Abone ol</b><span>Buton + tık + zil sesi</span></button>
        <button class="smart" data-ozel="geri_sayim"><b>⏱ Geri sayım</b><span>3 · 2 · 1</span></button>
      </div>
      <div class="hint">Çıktı, oynatıcıdaki ana (${fmtT(simdiOut())}) eklenir. Zamanını alttaki şeritte sürükleyerek değiştir.</div>`, "cikartma");
    const a = d.altyazi;
    html += grp("💬 Altyazı", [["toggle", "altyazi.aktif", "Konuşmadan otomatik altyazı"]].map(it => ctlHtml(it, getP(d, it[1]))).join("") +
      `<div class="sub">Stil</div>${ctlHtml(["chips", "altyazi.stil", null, Object.entries(cat.altyazi_stilleri || {klasik: "Klasik"})], a.stil)}` +
      [["toggle", "altyazi.emoji", "Kelimeye uygun emoji ekle 😂🔥"], ["select", "altyazi.mod", "Görünüm", OPT.capmod],
       ["select", "altyazi.giris", "Giriş animasyonu", Object.entries(cat.altyazi_animasyonlari || {pop: "Pop-up"})],
       ["select", "altyazi.cikis", "Çıkış animasyonu", Object.entries(cat.altyazi_animasyonlari || {yok: "Yok"})],
       ["range", "altyazi.anim_sure", "Animasyon süresi (sn)", 0.05, 1, 0.05],
       ["select", "altyazi.konum", "Konum", OPT.konum], ["range", "altyazi.boyut", "Boyut", 30, 160, 1],
       ["select", "altyazi.renk", "Renk", colorOpts(a.renk)], ["select", "altyazi.vurgu", "Vurgu rengi", colorOpts(a.vurgu)],
       ["toggle", "altyazi.buyuk_harf", "BÜYÜK HARF"], ["select", "altyazi.dil", "Dil", OPT.dil]].map(it => ctlHtml(it, getP(d, it[1]))).join("") +
      `<div class="sub">✏ Yanlış kelimeleri düzelt</div>
      ${(a.duzeltmeler || []).map((x, i) => `<div class="fix-row"><s>${esc(x.eski)}</s> → <b>${esc(x.yeni)}</b><span class="spacer"></span><button class="ghost sm x" data-fixdel="${i}">✕</button></div>`).join("")}
      <div class="row gap6 fix-add"><input id="fxEski" placeholder="yanlış"><input id="fxYeni" placeholder="doğrusu"><button class="ghost sm" id="btnFix">＋</button></div>
      <div class="ed-row"><button class="ghost sm" data-kw="1">✏ Kelimeleri tek tek düzenle</button><button class="ghost sm" data-srt="1">📄 SRT dosyası indir</button></div>
      ${kwHtml()}`, "altyazi");
    const il = d.ilerleme;
    html += grp("▬ İlerleme çubuğu", ctlHtml(["toggle", "ilerleme.aktif", "Videonun ne kadarının kaldığını göster"], il.aktif) +
      ctlHtml(["chips", "ilerleme.konum", null, [["ust", "Üstte"], ["alt", "Altta"]]], il.konum) +
      [["select", "ilerleme.renk", "Renk", colorOpts(il.renk)], ["range", "ilerleme.kalinlik", "Kalınlık", 4, 30, 1]].map(it => ctlHtml(it, getP(d, it[1]))).join(""), "ilerleme");
  }
  if (T === "efekt") {
    const ef = cat.efektler || {};
    html += grp("✨ Görüntü efektleri", `<div class="vfx-grid">${Object.entries(ef).map(([k, l]) => `<button class="vfx" data-vfx="${k}"><span>${VFX_ICON[k] || "✨"}</span>${esc(l)}</button>`).join("")}</div>
      <div class="ctl"><label>Nereye</label><select id="vfxWhere"><option value="simdi">Oynatıcıdaki an</option><option value="gecis">Her klip geçişinde</option><option value="hepsi">Tüm video boyunca</option></select></div>
      <div class="ctl"><label>Güç</label><input type="range" id="vfxGuc" min="0.3" max="2.5" step="0.1" value="1"><span class="val">1.0</span></div>`, "vfx");
    const cs = d.sansurler || [], stip = Object.entries(cat.sansur_tipleri || {bulanik: "Bulanık", piksel: "Pikselli", siyah: "Siyah bant"});
    html += grp(`🙈 Sansür (yüz, plaka, ekran) ${cs.length ? `<span class="cnt">${cs.length}</span>` : ""}`, `<div class="chips">${stip.map(([k, l]) => `<button class="chip ${k === (S.csTip || "bulanik") ? "on" : ""}" data-cstip="${k}">${l}</button>`).join("")}</div>
      <div class="row gap6 cs-add"><input type="number" id="csSn" min="0.5" step="0.5" value="${S.csSn || 3}" title="Süre (sn)"><span class="hint">sn</span><button class="accent sm" data-cs-add="1">＋ ${fmtT(simdiOut())} anına sansür ekle</button></div>
      ${cs.map((x, i) => `<div class="cs-row"><span class="grow">🙈 ${x.ad ? `<b>${esc(x.ad)}</b> ` : ""}<span class="hint">${fmtT(x.bas)}–${fmtT(x.son)}${x.oto ? " · yerleştirilecek" : ""}</span></span><select data-k="sansurler.${i}.tip">${optList(stip, x.tip)}</select><button class="ghost sm ${x.takip ? "on" : ""}" data-cstakip="${i}" title="${x.takip ? "Kutu nesneyi takip ediyor (kapatmak için tıkla)" : "Kutu sabit (nesneyi takip etsin diye tıkla)"}">🎯</button><button class="ghost sm" data-csgo="${i}" title="Canlı önizlemede göster ve düzenle">✥</button><button class="ghost sm" data-csdraw="${i}" title="Canlı önizlemede bu kutuyu nesnenin etrafına yeniden çiz">✏</button><button class="ghost sm x" data-csdel="${i}">✕</button></div>`).join("")}
      <div class="hint">⚡ Canlı önizlemede ✏ ile nesnenin etrafına kutu çiz (ya da kutuyu sürükle, köşesinden boyutlandır). 🎯 açıkken kutu nesneyi video boyunca kendisi takip eder. Süresini alttaki şeritte değiştir.</div>`, "sansur");
    const gor = (S.state.klasorler.gorsel || {dosyalar: []}).dosyalar;
    const vids = S.state.klasorler.ham.dosyalar;
    const lyFiles = [...gor.map(f => [f.yol, (f.resim ? "🖼 " : "🎬 ") + f.ad]), ...vids.map(f => [f.yol, "🎞 " + f.ad])];
    html += grp("🖼 Resim içinde resim · yeşil ekran", lyFiles.length ? `<div class="ed-add">
      <select class="full" id="lyFile">${optList(lyFiles, "")}</select>
      <select id="lyPos">${optList(KONUM_OPT, "sag_ust")}</select>
      <select id="lyBoy"><option value="25">Küçük</option><option value="35" selected>Orta</option><option value="50">Büyük</option></select>
      <label class="chk full"><input type="checkbox" id="lyGreen"> Yeşil ekran (yeşil arka planı sil)</label>
      <label class="chk full"><input type="checkbox" id="lyNow" checked> Oynatıcıdaki andan başlasın</label>
      <button class="accent full" id="btnAddLayer">＋ Katman ekle</button></div>` : `<div class="hint">Soldaki "Görseller & logo" klasörüne resim ya da (yeşil ekran) video koy.</div>`, "katman");
    const imgs = gor.filter(f => f.resim).map(f => [f.yol, f.ad]);
    html += grp("🏷 Logo / filigran", imgs.length ? [
      ["select", "logo.dosya", "Logo", [["", "Yok"], ...imgs]], ["select", "logo.konum", "Konum", KONUM_OPT.slice(0, 5)],
      ["range", "logo.boyut", "Boyut (%)", 4, 60, 1], ["range", "logo.opaklik", "Opaklık", 0.1, 1, 0.05]].map(it => ctlHtml(it, getP(d, it[1]))).join("")
      : `<div class="hint">Logo için "Görseller & logo" klasörüne şeffaf arka planlı bir PNG koy.</div>`, "logo");
  }
  if (T === "aktar") {
    html += grp("🎚 Kalite", ctlHtml(["chips", "cikis.kalite", null, [["taslak", "⚡ Taslak 720p"], ["normal", "✔ Normal 1080p"], ["yuksek", "💎 Yüksek"]]], d.cikis.kalite), "kalite");
    const cur = d.format.oran;
    if (typeof profHtml === "function") html += profHtml();
    html += grp("📐 Sadece oran seçerek kaydet", `<div class="fmt-grid">${[["9:16", "📱 9:16", "TikTok · Reels · Shorts"], ["16:9", "🖥 16:9", "YouTube"], ["1:1", "⬛ 1:1", "Instagram kare"], ["4:5", "▯ 4:5", "Instagram dikey"], ["orijinal", "🎞 Orijinal", "kaynak oranı"]].map(([v, l, h]) => `<label class="fmt"><input type="checkbox" data-fmt="${v}" ${v === cur || (cur === "orijinal" && v === "9:16") ? "checked" : ""}><b>${l}</b><span>${h}</span></label>`).join("")}</div>
      <button class="primary full" id="btnMulti">💾 Seçili formatlarda kaydet</button>`, "coklu");
    html += grp("⏳ Kaydetme sırası", `<div class="hint">Birden çok projeyi sıraya ekle; sen düzenlemeye devam ederken arka arkaya kaydedilir.</div>
      <button class="ghost full" id="btnQueue">＋ Bu projeyi sıraya ekle (seçili formatlarda)</button>
      <div class="q-list" id="qList">${qHtml()}</div>`, "kuyruk");
    html += grp("📁 Projeler", `<div class="row gap6"><input id="projName" class="grow inp" placeholder="Proje adı" value="${esc((S.edit.ad || "").replace(/\.\w+( \+.*)?$/, ""))}"><button class="accent sm" id="btnProjSave">Kaydet</button></div>
      <div id="projList" class="proj-list"><div class="hint">Yükleniyor…</div></div>`, "proje");
    html += grp("⌨ Klavye kısayolları", SHORTCUTS.map(([k, t]) => `<div class="kbd-row"><kbd>${k}</kbd><span>${t}</span></div>`).join(""), "kisayol");
    setTimeout(loadProjects, 0);
    if (!S.qPolled) { S.qPolled = true; setTimeout(qPoll, 0); }
  }
  const box = $("#edInspector"), sc = box.closest(".right"), top = sc ? sc.scrollTop : 0;
  box.innerHTML = tabs + html;
  if (sc) sc.scrollTop = top;
}
$("#edInspector").addEventListener("toggle", e => {
  const g = e.target.dataset && e.target.dataset.g;
  if (!g) return;
  e.target.open ? S.gClosed.delete(g) : S.gClosed.add(g);
  localStorage.setItem("gKapali", JSON.stringify([...S.gClosed]));
}, true);

// ---- katman satırları (yazı, çıkartma, efekt, ses efekti, katman) — çıktı zamanında
const LY_ROWS = [["yazilar", "🅣", "Yazı"], ["cikartmalar", "😀", "Çıkartma"], ["efektler", "✨", "Efekt"], ["sesefektler", "🔔", "Ses"], ["katmanlar", "🖼", "Katman"], ["sansurler", "🙈", "Sansür"], ["ses_anahtar", "📈", "Seviye"]];
S.lySel = null;
function lyGeom(kind, it, T) {
  if (kind === "sesefektler") return {a: it.zaman, b: Math.min(T, it.zaman + Math.max(0.35, it.sure || 0.6)), rs: false};
  if (kind === "ses_anahtar") return {a: it.zaman, b: Math.min(T, it.zaman + 0.5), rs: false};
  if (kind === "efektler" && MOMENTARY[it.ad] && !it.son) return {a: it.bas, b: Math.min(T, it.bas + 0.4), rs: false};
  return {a: it.bas, b: it.son > it.bas ? Math.min(T, it.son) : T, rs: true, open: !(it.son > it.bas)};
}
function lyName(kind, it) {
  const cat = S.cat || {};
  if (kind === "yazilar") return `"${it.metin}"`;
  if (kind === "sansurler") return (cat.sansur_tipleri || {})[it.tip] || it.tip;
  if (kind === "ses_anahtar") return `${Math.round(it.seviye * 100)}%`;
  if (kind === "cikartmalar") return stkName(it.ad) + (it.metin ? ` "${it.metin}"` : "");
  if (kind === "efektler") return (VFX_ICON[it.ad] || "") + " " + ((cat.efektler || {})[it.ad] || it.ad);
  if (kind === "sesefektler") return ((cat.yerlesik || []).find(e => e.anahtar === it.ad)?.ad) || it.ad.split("/").pop();
  return (it.yesil_ekran ? "🟩 " : "") + it.yol.split("/").pop();
}
function drawLayers() {
  const box = $("#etLayers");
  if (!S.edit || !S.edit.klipler.length) { box.classList.add("hidden"); return; }
  const d = ed(), T = Math.max(0.1, S.edit.cikis_suresi);
  const rows = LY_ROWS.filter(([k]) => (d[k] || []).length);
  if (!rows.length) { box.classList.add("hidden"); box.innerHTML = ""; return; }
  box.classList.remove("hidden");
  const pct = t => `${(100 * Math.max(0, Math.min(T, t)) / T).toFixed(3)}%`;
  const step = T > 300 ? 60 : T > 120 ? 30 : T > 40 ? 10 : T > 15 ? 5 : T > 6 ? 2 : 1;
  let ruler = "";
  for (let t = step; t < T; t += step) ruler += `<span style="left:${pct(t)}">${t >= 60 ? Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0") : t + "s"}</span>`;
  const gec = S.edit.klipler.slice(1).map(c => `<i class="ly-cut" style="left:${pct(c.bas)}"></i>`).join("");
  box.innerHTML = `<div class="ly-row ly-ruler"><span class="ly-lab">${fmtT(T)}</span><div class="ly-lane" id="lyRuler">${ruler}${gec}</div></div>` +
    rows.map(([k, ic, l]) => {
      // çakışanları alt satırlara diz (en çok 4)
      const ends = [], lane = [];
      d[k].map((it, i) => [lyGeom(k, it, T), i]).sort((x, y) => x[0].a - y[0].a).forEach(([g, i]) => {
        let r = ends.findIndex(e => e <= g.a + 0.01);
        if (r < 0) r = ends.length < 4 ? ends.length : ends.indexOf(Math.min(...ends));
        ends[r] = g.b; lane[i] = r;
      });
      return Array.from({length: ends.length}, (_, r) => `<div class="ly-row"><span class="ly-lab" title="${l}">${r ? "" : ic + " " + l}</span><div class="ly-lane" data-kind="${k}">${gec}${d[k].map((it, i) => {
      if (lane[i] !== r) return "";
      const g = lyGeom(k, it, T), sel = S.lySel && S.lySel.kind === k && S.lySel.i === i;
      return `<div class="ly-it k-${k} ${sel ? "sel" : ""} ${g.open ? "open" : ""}" data-i="${i}" style="left:${pct(g.a)};width:calc(${pct(g.b - g.a)} + 0px)" title="${esc(lyName(k, it))} · ${fmtT(g.a)}${g.rs ? "–" + fmtT(g.b) : ""}\nSürükle → taşı · kenarı sürükle → uzat · tıkla → seç · Delete → sil">
        ${g.rs ? `<b class="ly-l"></b>` : ""}<span>${esc(lyName(k, it))}</span>${g.rs ? `<b class="ly-r"></b>` : ""}${sel ? `<button class="ly-x" data-lydel="1" title="Sil">✕</button>` : ""}</div>`;
    }).join("")}</div></div>`).join("");
    }).join("") + `<div class="ly-head" id="lyHead"></div>`;
  lyPlayhead();
}
const playingPrev = () => S.lastPrev && decodeURIComponent($("#player").src).endsWith("yol=" + S.lastPrev.cikti);
function lyPlayhead() {
  if (typeof ztPlayhead === "function" && !(window.LIVE && LIVE.on)) ztPlayhead();
  const h = $("#lyHead");
  if (!h || !S.edit) return;
  const live = window.LIVE && LIVE.on, on = live || playingPrev(), lane = $("#lyRuler");
  h.style.display = on && lane ? "block" : "none";
  if (on && lane) {
    const T = Math.max(0.1, S.edit.cikis_suresi), r = lane.getBoundingClientRect(), b = $("#etLayers").getBoundingClientRect();
    h.style.left = `${r.left - b.left + r.width * Math.min(1, (live ? LIVE.t : $("#player").currentTime) / T)}px`;
  }
}
function lyDelete() {
  if (!S.lySel) return false;
  const {kind, i} = S.lySel, list = ed()[kind], it = list && list[i];
  if (!it) return false;
  const nm = lyName(kind, it);
  list.splice(i, 1); S.lySel = null;
  edQueueSave(`Silindi: ${nm.slice(0, 30)}`);
  return true;
}
let lyDrag = null;
$("#etLayers").addEventListener("pointerdown", e => {
  if (e.button !== 0) return;
  if (e.target.closest("[data-lydel]")) { e.preventDefault(); return lyDelete(); }
  const el = e.target.closest(".ly-it");
  if (!el) {
    const lane = e.target.closest(".ly-lane");
    if (lane && window.LIVE && LIVE.on) { const r = lane.getBoundingClientRect(); lvSeek((e.clientX - r.left) / r.width * S.edit.cikis_suresi); }
    else if (lane && S.lastPrev) {                    // boş yere tıkla → önizlemede o ana git
      const r = lane.getBoundingClientRect(), t = (e.clientX - r.left) / r.width * S.edit.cikis_suresi;
      if (playingPrev()) $("#player").currentTime = t; else play(S.lastPrev.cikti, "Önizleme · " + S.edit.ad, `sonuç · ${fmtT(S.lastPrev.sure)}`, t);
    }
    if (S.lySel) { S.lySel = null; drawLayers(); }
    return;
  }
  const kind = el.parentElement.dataset.kind, i = +el.dataset.i, it = ed()[kind][i], T = Math.max(0.1, S.edit.cikis_suresi);
  const g = lyGeom(kind, it, T);
  lyDrag = {el, kind, i, x0: e.clientX, w: el.parentElement.getBoundingClientRect().width, T, g, a: g.a, b: g.b, moved: false,
    mode: e.target.classList.contains("ly-l") ? "l" : e.target.classList.contains("ly-r") ? "r" : "m"};
  el.setPointerCapture(e.pointerId);
  e.preventDefault();
});
$("#etLayers").addEventListener("pointermove", e => {
  const D = lyDrag;
  if (!D) return;
  const dx = e.clientX - D.x0;
  if (!D.moved && Math.abs(dx) < 3) return;
  D.moved = true;
  const dt = dx / D.w * D.T, len = D.g.b - D.g.a, snap = x => Math.round(x * 20) / 20;
  if (D.mode === "m") { D.a = snap(Math.max(0, Math.min(D.T - Math.min(len, 0.3), D.g.a + dt))); D.b = D.a + len; }
  else if (D.mode === "l") D.a = snap(Math.max(0, Math.min(D.g.b - 0.2, D.g.a + dt)));
  else D.b = snap(Math.max(D.g.a + 0.2, Math.min(D.T, D.g.b + dt)));
  D.el.style.left = `${100 * D.a / D.T}%`;
  D.el.style.width = `${100 * (Math.min(D.T, D.b) - D.a) / D.T}%`;
  D.el.classList.add("drag");
  $("#etLabel").textContent = `${lyName(D.kind, ed()[D.kind][D.i])} · ${fmtT(D.a)}${D.g.rs ? " – " + fmtT(Math.min(D.T, D.b)) : ""}`;
});
function lyEnd(e) {
  const D = lyDrag;
  if (!D) return;
  lyDrag = null;
  const it = ed()[D.kind][D.i];
  if (!D.moved) {                                     // tıklama → seç, önizlemede o ana git
    S.lySel = S.lySel && S.lySel.kind === D.kind && S.lySel.i === D.i ? null : {kind: D.kind, i: D.i};
    drawLayers();
    if (S.lySel && window.LIVE && LIVE.on) lvSeek(D.g.a);
    else if (S.lySel && playingPrev()) $("#player").currentTime = D.g.a;
    return;
  }
  const r2 = x => +x.toFixed(2);
  if (D.kind === "sesefektler" || D.kind === "ses_anahtar") it.zaman = r2(D.a);
  else {
    const keepOpen = D.g.open && D.mode !== "r";
    it.bas = r2(D.a);
    if (!keepOpen && D.g.rs) it.son = r2(Math.min(D.T, D.b));
  }
  S.lySel = null;
  edQueueSave(`Zamanı değişti: ${lyName(D.kind, it).slice(0, 30)} @ ${fmtT(D.a)}`);
}
$("#etLayers").addEventListener("pointerup", lyEnd);
$("#etLayers").addEventListener("pointercancel", () => { lyDrag = null; drawLayers(); });

const SHORTCUTS = [["Boşluk", "Oynat / durdur"], ["L", "⚡ Canlı önizleme aç / kapat"], ["← →", "1 sn geri / ileri (Shift: 5 sn)"], ["I / O", "Başlangıç / bitiş = şu an"],
  ["A", "Silme başı"], ["B", "A'dan buraya kadar sil"], ["P", "Önizle"], ["Ctrl+S", "Kaydet (dışa aktar)"],
  ["Ctrl+Z / Ctrl+Y", "Geri al / ileri al"], ["1–6", "Sağ panel sekmeleri"], ["Delete", "Şeritte seçili öğeyi sil"], ["/", "Komut kutusuna git"]];

async function loadProjects() {
  const box = $("#projList");
  if (!box) return;
  try {
    const r = await api("/api/projects");
    box.innerHTML = r.projeler.length ? r.projeler.map(p => `<div class="proj"><div class="grow"><b>${esc(p.ad)}</b><div class="hint">${p.klip} klip · ${new Date(p.zaman * 1000).toLocaleString("tr-TR", {day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit"})}</div></div>
      <button class="ghost sm" data-popen="${esc(p.dosya)}">Aç</button><button class="ghost sm danger" data-pdel="${esc(p.dosya)}">✕</button></div>`).join("")
      : `<div class="hint">Henüz kayıtlı proje yok. Düzenlemeni bir adla kaydet, sonra buradan tekrar aç.</div>`;
  } catch (e) { box.innerHTML = `<div class="hint">${esc(e.message)}</div>`; }
}

function simdiOut() {
  const p = $("#player");
  if (!S.edit || !p) return 0;
  if (window.LIVE && LIVE.on) return +LIVE.t.toFixed(2);
  const t = p.currentTime || 0;
  if (S.lastPrev && decodeURIComponent(p.src).endsWith("yol=" + S.lastPrev.cikti)) return +t.toFixed(2);
  const c = curClip(), sc = S.edit.durum.klipler[S.edClip];
  if (c && sc && playingSource()) {
    let off = 0;
    for (const [a, b] of c.parcalar) if (t > a) off += Math.min(t, b) - a;
    const L = off / (sc.hiz || 1);
    return +Math.max(0, c.bas + (sc.ters ? c.uzunluk - L : L)).toFixed(2);
  }
  return 0;
}
let sfxAudio = null;
function playMusic(ad) {
  if (sfxAudio) sfxAudio.pause();
  if (S.mzPlaying === ad) { S.mzPlaying = null; return; }
  S.mzPlaying = ad;
  sfxAudio = new Audio("/api/muzik/dinle?ad=" + encodeURIComponent(ad));
  sfxAudio.onended = () => { S.mzPlaying = null; if (S.edTab === "ses" && S.edit) renderEdInspector(); };
  sfxAudio.play().catch(() => {});
}
function showKapak(res, again) {
  if (!res) return;
  if (window.LIVE && LIVE.on) lvStop();
  const box = $("#stageImg");
  box.querySelector("img").src = "/api/resim?yol=" + encodeURIComponent(res.cikti) + "&t=" + (res.ts || Date.now());
  box.classList.remove("hidden");
  $("#player").pause();
  $("#stageEmpty").classList.add("hidden");
  $("#viewerName").textContent = "Kapak · " + res.ad;
  $("#viewerInfo").textContent = res.zaman != null ? `${fmtT(res.zaman)} anındaki kare` : "";
  if (again) return;
  res.ts = Date.now(); res.kaynak = S.edit && S.edit.kaynak;
  S.lastKapak = res;
  addMsg("bot", `🖼 Kapak hazır: ${res.ad}\nÇıktılar klasörüne kaydedildi.`);
  if (S.edit && S.edTab === "hizli") renderEdInspector();
  refresh();
}
$("#stageImg").onclick = () => $("#stageImg").classList.add("hidden");
function playSfx(ad) {
  S.mzPlaying = null;
  if (sfxAudio) sfxAudio.pause();
  sfxAudio = new Audio("/api/sfx/dinle?ad=" + encodeURIComponent(ad));
  sfxAudio.play().catch(() => {});
}

async function edOp(url, body) {
  if (!S.edit) return;
  try {
    const r = await api(url, {yol: S.edit.kaynak, ...body});
    applyEdit(r); addMsg("bot", r.mesaj); maybeAutoPrev();
  } catch (err) { addMsg("bot", "⚠️ " + err.message); }
}
function kwHtml() {
  if (!S.kw || !S.edit || S.kw.kaynak !== S.edit.kaynak) return "";
  if (!S.kw.list.length) return `<div class="hint">Konuşma bulunamadı.</div>`;
  return `<div class="sub">✏ Kelimeler <span class="hint">· değiştir ya da sil (boş bırak) · Enter → kaydet</span> <button class="ghost sm x" data-kwclose="1">✕</button></div>
    <div class="kw-list">${S.kw.list.map((w, i) => { const v = w.yeni ?? w.w; return `<input data-kwk="1" data-kwi="${i}" value="${esc(v)}" size="${Math.max(2, v.length)}" title="${fmtT(w.bas)}" class="${w.yeni != null ? (w.yeni ? "ch" : "del") : ""}">`; }).join("")}</div>`;
}
function qHtml() {
  const q = S.kuyruk || [];
  if (!q.length) return `<div class="hint">Sıra boş.</div>`;
  const ic = {bekliyor: "⏳", calisiyor: "⚙", bitti: "✅", hata: "⚠️", iptal: "⛔"};
  return q.slice().reverse().map(j => `<div class="q-it"><span>${ic[j.durum] || "•"}</span><div class="grow"><b>${esc(j.ad || "Video")}</b>
    <div class="hint">${esc(j.durum === "hata" ? (j.hata || "").slice(0, 120) : j.durum === "bitti" && j.sonuc ? j.sonuc.ad : j.mesaj || "")}</div>
    ${j.durum === "calisiyor" ? `<div class="bar"><i style="width:${j.yuzde}%"></i></div>` : ""}</div>
    ${j.durum === "bekliyor" ? `<button class="ghost sm x" data-qcancel="${j.id}" title="Sıradan çıkar">✕</button>` : ""}</div>`).join("");
}
function renderQueue() { const b = $("#qList"); if (b) b.innerHTML = qHtml(); }
let qTimer = null;
async function qPoll() {
  clearTimeout(qTimer);
  try {
    const q = (await api("/api/kuyruk")).kuyruk, prev = new Map((S.kuyruk || []).map(j => [j.id, j.durum]));
    S.kuyruk = q;
    for (const j of q) if (prev.get(j.id) && prev.get(j.id) !== j.durum) {
      if (j.durum === "bitti" && j.sonuc) { addMsg("bot", `✅ Sıradaki video kaydedildi: ${j.sonuc.ad}`); refresh(); }
      if (j.durum === "hata") addMsg("bot", `⚠️ Sıradaki video kaydedilemedi: ${(j.hata || "").slice(0, 200)}`);
    }
    renderQueue();
    if (q.some(j => j.durum === "bekliyor" || j.durum === "calisiyor")) qTimer = setTimeout(qPoll, 1500);
  } catch (e) {}
}
function edQueueSave(label, opt) {
  clearTimeout(S.edSaveT);
  S.edSaveT = setTimeout(async () => {
    try { applyEdit(await api("/api/edit/save", {yol: S.edit.kaynak, durum: ed(), etiket: label, kaydir: !(opt && opt.kaydir === false)})); maybeAutoPrev(); }
    catch (e) { addMsg("bot", "⚠️ " + e.message); }
  }, label ? 0 : 500);
}
let autoPrevT = null;
function maybeAutoPrev() {
  if (!$("#chkAutoPrev").checked || !S.edit || !S.edit.klipler.length) return;
  clearTimeout(autoPrevT);
  autoPrevT = setTimeout(() => edRender(true, true), 1200);
}
$("#edInspector").addEventListener("change", e => {
  if (e.target.id === "tHazir") {
    S.tHazir = e.target.value;
    const hz = (S.cat?.yazi_hazir || {})[e.target.value];
    if (hz) for (const [k, v] of Object.entries(hz[1])) {
      const el = {stil: "#tStil", font: "#tFont", renk: "#tRenk", kenar: "#tKenar", arka: "#tArka", golge: "#tGolge", buyuk_harf: "#tUpper"}[k];
      if (!el || !$(el)) continue;
      if ($(el).type === "checkbox") $(el).checked = !!v;
      else { if (![...$(el).options].some(o => o.value === v)) $(el).add(new Option(v, v)); $(el).value = v; }
    }
    return;
  }
  const el = e.target;
  if (el.dataset.kwk == null || !S.edit) return;
  const kw = ed().altyazi.kelimeler || (ed().altyazi.kelimeler = {}), w = S.kw.list[+el.dataset.kwi];
  const v = el.value.trim();
  if (v === w.w) delete kw[w.k]; else kw[w.k] = v;
  w.yeni = v === w.w ? null : v;
  el.classList.toggle("ch", v !== w.w && !!v); el.classList.toggle("del", !v);
  edQueueSave(v ? `Altyazı kelimesi: ${w.w} → ${v}` : `Altyazıdan silindi: ${w.w}`);
});
$("#edInspector").addEventListener("input", e => {
  const el = e.target, k = el.dataset.k;
  if (el.dataset.kwk != null) return;
  if (/^(kp|stk)[A-Z]/.test(el.id)) S[el.id] = el.value;
  if (el.type === "range" && el.nextElementSibling) el.nextElementSibling.textContent = (+el.value).toFixed(el.step < 1 ? (el.step < 0.1 ? 2 : 1) : 0);
  if (!k || !S.edit) return;
  let v = el.type === "checkbox" ? el.checked : el.value;
  if (el.type === "range") v = parseFloat(v);
  setP(ed(), k, v);
  const km = /^(yazilar|cikartmalar)\.(\d+)\.konum$/.exec(k);       // hazır konum seçilince serbest konum sıfırlanır
  if (km) { const it = ed()[km[1]][+km[2]]; if (it) { it.x = -1; it.y = -1; } }
  edQueueSave();
});
function edGecisZamanlari() { return S.edit.klipler.slice(1).map(c => +(c.bas + (c.gecis_suresi || 0) / 2).toFixed(2)); }
$("#edInspector").addEventListener("click", async e => {
  const tb = e.target.closest("[data-etab]");
  if (tb) { S.edTab = tb.dataset.etab; localStorage.setItem("edTab", S.edTab); return renderEdInspector(); }
  if (!S.edit) return;
  const chip = e.target.closest(".chip");
  if (chip && chip.dataset.k) { setP(ed(), chip.dataset.k, chip.dataset.v); return edQueueSave("Elle ayar"); }
  const zr = e.target.closest("[data-zt-run]");
  if (zr) return zr.dataset.ztRun === "sessiz" ? ztSilenceScan() : (S.edTab = S.ruzo ? "ruzo" : "hizli", renderEdInspector(), ztBeatScan());
  const cmd = e.target.closest("[data-cmd]");
  if (cmd) return edSend(cmd.dataset.cmd);
  const pos = e.target.closest("[data-pos]");
  if (pos) {
    const g = pos.closest("[data-pg]").dataset.pg;
    S.pg[g] = pos.dataset.pos;
    pos.parentElement.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === pos));
    return;
  }
  const tp = e.target.closest("[data-sablon]");
  if (tp) {
    try {
      const r = await api("/api/edit/sablon", {yol: S.edit.kaynak, sablon: tp.dataset.sablon});
      applyEdit(r); addMsg("bot", "🪄 " + r.mesaj); maybeAutoPrev();
    } catch (err) { addMsg("bot", "⚠️ " + err.message); }
    return;
  }
  if (e.target.id === "btnKapak") {
    try {
      const job = await api("/api/edit/kapak", {yol: S.edit.kaynak, baslik: $("#kpBaslik").value, renk: $("#kpRenk").value, konum: $("#kpKonum").value, cikartma: $("#kpStk").value});
      watchEdJob(job);
    } catch (err) { addMsg("bot", "⚠️ " + err.message); }
    return;
  }
  if (e.target.closest("[data-kapak-show]")) return showKapak(S.lastKapak, true);
  const mp = e.target.closest("[data-mz-play]");
  if (mp) { playMusic(mp.dataset.mzPlay); return renderEdInspector(); }
  const mu = e.target.closest("[data-mz-use]");
  if (mu) {
    const v = mu.dataset.mzUse, m = (S.cat.muzik || []).find(x => x.anahtar === v);
    ed().muzik.dosya = v;
    if (v && (!ed().muzik.seviye || ed().muzik.seviye > 0.8)) ed().muzik.seviye = 0.4;
    if (v) ed().ses.ducking = true;
    return edQueueSave(v ? `Müzik: ${m ? m.ad : v}` : "Müzik kaldırıldı");
  }
  const yd = e.target.closest("[data-ydel]");
  if (yd) { const y = ed().yazilar.splice(+yd.dataset.ydel, 1)[0]; return edQueueSave(`Yazı silindi: ${y.metin.slice(0, 20)}`); }
  const fd = e.target.closest("[data-fixdel]");
  if (fd) { ed().altyazi.duzeltmeler.splice(+fd.dataset.fixdel, 1); return edQueueSave("Altyazı düzeltmesi silindi"); }
  if (e.target.id === "btnFix") {
    const eski = $("#fxEski").value.trim(), yeni = $("#fxYeni").value.trim();
    if (!eski) return $("#fxEski").focus();
    ed().altyazi.duzeltmeler.push({eski, yeni});
    return edQueueSave(`Altyazı: "${eski}" → "${yeni}"`);
  }
  const sk = e.target.closest("[data-stk]");
  if (sk) {
    const ad = sk.dataset.stk, z = simdiOut(), info = (S.cat.cikartmalar || []).find(x => x.anahtar === ad) || {};
    const metin = info.metinli ? ($("#stkMetin").value.trim() || "Vay!") : "";
    ed().cikartmalar.push({ad, bas: z, son: +(z + 2.5).toFixed(2), konum: S.pg.stk, boyut: +$("#stkBoy").value, animasyon: $("#stkAnim").value, metin});
    return edQueueSave(`Çıkartma: ${info.ad || ad} @ ${fmtT(z)}`);
  }
  const oz = e.target.closest("[data-ozel]");
  if (oz) {
    const z = simdiOut(), ab = oz.dataset.ozel === "abone";
    ed().cikartmalar.push(ab ? {ad: "abone", bas: z, son: +(z + 3).toFixed(2), konum: "alt", animasyon: "pop"}
                             : {ad: "geri_sayim", bas: z, son: +(z + 3).toFixed(2), konum: "orta", animasyon: "pop"});
    return edQueueSave(`${ab ? "Abone ol animasyonu" : "Geri sayım"} @ ${fmtT(z)}`);
  }
  if (e.target.closest("[data-ozet]")) return edSend(`${Math.max(5, +$("#ozetSn").value || 30)} saniyelik özet çıkar`);
  if (e.target.closest("[data-hook]")) return edOp("/api/edit/hook", {});
  if (e.target.closest("[data-split]")) return edOp("/api/edit/bol", {zaman: simdiOut()});
  if (e.target.closest("[data-freeze]")) { S.frzSn = Math.max(0.3, +$("#frzSn").value || 2); return edOp("/api/edit/dondur", {zaman: simdiOut(), sure: S.frzSn}); }
  if (e.target.closest("[data-kw]")) { try { watchEdJob(await api("/api/edit/kelimeler", {yol: S.edit.kaynak})); } catch (err) { addMsg("bot", "⚠️ " + err.message); } return; }
  if (e.target.closest("[data-srt]")) { try { watchEdJob(await api("/api/edit/srt", {yol: S.edit.kaynak})); } catch (err) { addMsg("bot", "⚠️ " + err.message); } return; }
  if (e.target.closest("[data-kwclose]")) { S.kw = null; return renderEdInspector(); }
  if (e.target.id === "btnVk") {
    S.vkLv = $("#vkLv").value;
    const z = simdiOut(), list = ed().ses_anahtar;
    if (!list.length && z > 0.3) list.push({zaman: 0, seviye: 1});
    list.push({zaman: z, seviye: +S.vkLv});
    list.sort((a, b) => a.zaman - b.zaman);
    return edQueueSave(`Ses seviyesi: ${fmtT(z)} → %${Math.round(+S.vkLv * 100)}`);
  }
  const vd = e.target.closest("[data-vkdel]");
  if (vd) { ed().ses_anahtar.splice(+vd.dataset.vkdel, 1); return edQueueSave("Ses seviyesi noktası silindi"); }
  const ct = e.target.closest("[data-cstip]");
  if (ct) { S.csTip = ct.dataset.cstip; return renderEdInspector(); }
  if (e.target.closest("[data-cs-add]")) {
    const z = simdiOut(), sn = S.csSn = Math.max(0.5, +$("#csSn").value || 3), T = S.edit.cikis_suresi;
    ed().sansurler.push({bas: z, son: +Math.min(T, z + sn).toFixed(2), x: 0.35, y: 0.3, w: 0.3, h: 0.22, tip: S.csTip || "bulanik", takip: true, an: z});
    edQueueSave(`Sansür: ${fmtT(z)}`);
    if (!(window.LIVE && LIVE.on)) lvStart(z);
    addMsg("bot", "🙈 Sansür kutusu eklendi. ⚡ Canlı önizlemede kutuyu yüzün / plakanın üstüne sürükle, köşesinden boyutlandır.");
    return;
  }
  const ctk = e.target.closest("[data-cstakip]");
  if (ctk) { const x = ed().sansurler[+ctk.dataset.cstakip]; x.takip = !x.takip; return edQueueSave(x.takip ? "Sansür: nesneyi takip et" : "Sansür: sabit kutu"); }
  const cdr = e.target.closest("[data-csdraw]");
  if (cdr) { const i = +cdr.dataset.csdraw, x = ed().sansurler[i]; if (!(window.LIVE && LIVE.on)) lvStart(x ? (x.an ?? x.bas) + 0.01 : null); return lvDrawStart(i); }
  const cg = e.target.closest("[data-csgo]");
  if (cg) { const x = ed().sansurler[+cg.dataset.csgo]; return lvStart(x ? (x.an ?? x.bas) + 0.01 : null); }
  const cd = e.target.closest("[data-csdel]");
  if (cd) { ed().sansurler.splice(+cd.dataset.csdel, 1); return edQueueSave("Sansür kaldırıldı"); }
  if (e.target.id === "btnQueue") {
    const fmts = $$("#edInspector [data-fmt]").filter(x => x.checked).map(x => x.dataset.fmt);
    try {
      const r = await api("/api/edit/kuyruk", {yol: S.edit.kaynak, formatlar: fmts, kalite: ed().cikis.kalite});
      S.kuyruk = r.kuyruk; addMsg("bot", `⏳ Sıraya eklendi: ${r.is.ad}`); qPoll(); renderEdInspector();
    } catch (err) { addMsg("bot", "⚠️ " + err.message); }
    return;
  }
  const qc = e.target.closest("[data-qcancel]");
  if (qc) { try { S.kuyruk = (await api("/api/kuyruk/iptal", {id: qc.dataset.qcancel})).kuyruk; renderQueue(); } catch (err) {} return; }
  const sp = e.target.closest("[data-sfx-play]");
  if (sp) return playSfx(sp.dataset.sfxPlay);
  const sa = e.target.closest("[data-sfx-add]");
  if (sa) {
    const z = simdiOut();
    ed().sesefektler.push({ad: sa.dataset.sfxAdd, zaman: z, seviye: 1, sure: 0});
    playSfx(sa.dataset.sfxAdd);
    return edQueueSave(`Ses efekti: ${sa.dataset.sfxName} @ ${fmtT(z)}`);
  }
  const vx = e.target.closest("[data-vfx]");
  if (vx) {
    const ad = vx.dataset.vfx, guc = +$("#vfxGuc").value || 1, where = $("#vfxWhere").value, name = vx.textContent.trim();
    const mom = !!MOMENTARY[ad];
    if (where === "gecis") {
      const ts = edGecisZamanlari();
      if (!ts.length) return addMsg("bot", "Geçiş için en az 2 klip gerekiyor.");
      ts.forEach(t => ed().efektler.push({ad, bas: Math.max(0, t - (mom ? 0.15 : 0.4)), son: mom ? 0 : t + 0.4, guc}));
      return edQueueSave(`Efekt: ${name} (her geçişte)`);
    }
    const bas = where === "hepsi" ? 0 : simdiOut();
    ed().efektler.push({ad, bas, son: 0, guc});
    return edQueueSave(`Efekt: ${name} @ ${where === "hepsi" ? "tüm video" : fmtT(bas)}`);
  }
  const rot = e.target.closest("[data-rot]");
  if (rot) { ed().dondur = ((ed().dondur + +rot.dataset.rot) % 360 + 360) % 360; return edQueueSave(+rot.dataset.rot > 0 ? "Sağa döndür" : "Sola döndür"); }
  const i = S.edClip, list = ed().klipler;
  const mv = e.target.closest("[data-mv]");
  if (mv) {
    const j = i + +mv.dataset.mv;
    if (j < 0 || j >= list.length) return;
    [list[i], list[j]] = [list[j], list[i]]; S.edClip = j;
    return edQueueSave(`${i + 1}. klip ${j + 1}. sıraya taşındı`);
  }
  if (e.target.closest("[data-dup]")) { list.splice(i + 1, 0, JSON.parse(JSON.stringify(list[i]))); S.edClip = i + 1; return edQueueSave(`${i + 1}. klip kopyalandı`); }
  if (e.target.closest("[data-del-clip]")) return edRemoveClip(i);
  if (e.target.closest("[data-allgecis]")) {
    list.forEach((c, k) => { if (k) { c.gecis = list[i].gecis; c.gecis_suresi = list[i].gecis_suresi; } });
    return edQueueSave(`Tüm geçişler: ${list[i].gecis}`);
  }
  if (e.target.closest("[data-allhareket]")) {
    list.forEach(c => { c.hareket = list[i].hareket; });
    return edQueueSave(`Tüm kliplere kamera hareketi: ${list[i].hareket}`);
  }
  if (e.target.id === "btnAddText") {
    const metin = $("#tTxt").value.trim();
    if (!metin) return $("#tTxt").focus();
    const bas = simdiOut();
    const son = +(bas + Math.max(0.5, +$("#tSure").value || 3)).toFixed(2);
    const y = {metin, bas, son, konum: S.pg.yazi, boyut: +$("#tBoy").value, renk: $("#tRenk").value, animasyon: $("#tAnim").value, stil: $("#tStil").value,
      font: $("#tFont").value, kenar: $("#tKenar").value, arka: $("#tArka").value, kalinlik: +$("#tKal").value, golge: $("#tGolge").checked,
      buyuk_harf: $("#tUpper").checked, cikis: $("#tCikis").value};
    const hz = (S.cat?.yazi_hazir || {})[$("#tHazir").value];
    if (hz) Object.assign(y, hz[1]);
    ed().yazilar.push(y);
    if ($("#tSes").checked) ed().sesefektler.push({ad: "pop", zaman: bas, seviye: 1, sure: 0});
    return edQueueSave(`Yazı: ${metin.slice(0, 30)}`);
  }
  if (e.target.id === "btnAddLayer") {
    const yol = $("#lyFile").value;
    if (!yol) return;
    const bas = $("#lyNow").checked ? simdiOut() : 0, green = $("#lyGreen").checked;
    ed().katmanlar.push({yol, bas, son: 0, konum: $("#lyPos").value, boyut: +$("#lyBoy").value, yesil_ekran: green, opaklik: 1, sessiz: !green});
    return edQueueSave(`Katman: ${yol.split("/").pop()}${green ? " (yeşil ekran)" : ""}`);
  }
  if (e.target.id === "btnMulti") {
    const fmts = $$("#edInspector [data-fmt]").filter(x => x.checked).map(x => x.dataset.fmt);
    if (!fmts.length) return addMsg("bot", "En az bir format seç.");
    try { watchEdJob(await api("/api/edit/render", {yol: S.edit.kaynak, onizleme: false, formatlar: fmts, kalite: ed().cikis.kalite})); }
    catch (err) { addMsg("bot", "⚠️ " + err.message); }
    return;
  }
  if (e.target.id === "btnProjSave") {
    const ad = $("#projName").value.trim();
    if (!ad) return $("#projName").focus();
    try { const r = await api("/api/projects/save", {yol: S.edit.kaynak, ad}); addMsg("bot", "📁 " + r.mesaj); loadProjects(); }
    catch (err) { addMsg("bot", "⚠️ " + err.message); }
    return;
  }
  const po = e.target.closest("[data-popen]");
  if (po) return openProject(po.dataset.popen);
  const pd = e.target.closest("[data-pdel]");
  if (pd) {
    if (!confirm("Bu proje kaydı silinsin mi? (Videolar silinmez)")) return;
    await api("/api/projects/delete", {dosya: pd.dataset.pdel});
    return loadProjects();
  }
});
async function openProject(dosya) {
  try {
    const r = await api("/api/projects/open", {dosya});
    S.markA = null; S.lastPrev = null; S.edClip = 0;
    applyEdit(r); playClip(0);
    addMsg("bot", "📂 " + r.mesaj);
  } catch (err) { addMsg("bot", "⚠️ " + err.message); }
}
$("#edSummary").addEventListener("click", async e => {
  const b = e.target.closest("[data-rm]");
  if (!b || !S.edit) return;
  applyEdit(await api("/api/edit/remove", {yol: S.edit.kaynak, anahtar: b.dataset.rm}));
  maybeAutoPrev();
});
$("#btnEdReset").onclick = async e => {
  e.preventDefault(); e.stopPropagation();
  if (!S.edit || !confirm("Tüm düzenlemeler sıfırlansın mı? Klipler kalır, ayarları orijinal haline döner. (Geri al ile geri getirebilirsin)")) return;
  applyEdit(await api("/api/edit/save", {yol: S.edit.kaynak, durum: {klipler: ed().klipler.map(c => c.yol)}, etiket: "Hepsi sıfırlandı"}));
};
async function edUndo(ileri) {
  if (!S.edit) return;
  try {
    const r = await api("/api/edit/undo", {yol: S.edit.kaynak, ileri});
    applyEdit(r);
    addMsg("bot", r.etiket ? `${ileri ? "↷ İleri alındı" : "↶ Geri alındı"}: ${r.etiket}` : "Geri alınacak adım yok.");
    if (r.etiket) maybeAutoPrev();
  } catch (e) { addMsg("bot", e.message); }
}

// ---- seçili klibin kaynak şeridi
function drawEditTrack() {
  const c = curClip();
  if (!c || !c.sure) { $("#etBar").innerHTML = ""; return; }
  const D = c.sure;
  const pct = t => `${(100 * t / D).toFixed(3)}%`;
  let h = "", prev = 0;
  for (const [a, b] of c.parcalar) {
    if (a > prev + 0.01) h += `<div class="et-del" style="left:${pct(prev)};width:${pct(a - prev)}"></div>`;
    h += `<div class="et-seg" style="left:${pct(a)};width:${pct(b - a)}"></div>`;
    prev = b;
  }
  if (prev < D - 0.01) h += `<div class="et-del" style="left:${pct(prev)};width:${pct(D - prev)}"></div>`;
  const step = D > 300 ? 60 : D > 120 ? 30 : D > 40 ? 10 : D > 15 ? 5 : 1;
  for (let t = step; t < D; t += step) h += `<span class="et-tick" style="left:${pct(t)}">${t >= 60 ? Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0") : t + "s"}</span>`;
  if (S.markA != null) h += `<div class="et-mark" style="left:${pct(S.markA)}" title="Silme başı (A)"></div>`;
  $("#etBar").innerHTML = h;
}
const playingSource = () => { const c = curClip(); return c && decodeURIComponent($("#player").src).endsWith("yol=" + c.yol); };
$("#etTrack").addEventListener("click", e => {
  const c = curClip();
  if (!c) return;
  const r = $("#etTrack").getBoundingClientRect();
  const t = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * c.sure;
  if (!playingSource()) playClip(S.edClip, t); else { $("#player").currentTime = t; }
});
$("#player").addEventListener("timeupdate", () => {
  if (S.mode !== "duzenle" || !curClip()) return;
  lyPlayhead();
  const on = playingSource();
  $("#etHead").style.display = on ? "block" : "none";
  if (on) $("#etHead").style.left = `${100 * $("#player").currentTime / Math.max(0.01, curClip().sure)}%`;
});
const nowT = () => playingSource() ? +$("#player").currentTime.toFixed(2) : null;
const cst = () => ed().klipler[S.edClip];
function needSrc() { addMsg("bot", "Önce 🎞 Orijinal ile seçili klibin orijinalini aç ve istediğin ana getir."); }
$("#btnInHere").onclick = () => { const t = nowT(); if (t == null) return needSrc(); const k = cst().kes; k.bas = t; if (k.son && k.son <= t) k.son = 0; edQueueSave(`Başlangıç = ${fmtT(t)}`); };
$("#btnOutHere").onclick = () => { const t = nowT(); if (t == null) return needSrc(); if (t <= cst().kes.bas) return addMsg("bot", "Bitiş, başlangıçtan sonra olmalı."); cst().kes.son = t; edQueueSave(`Bitiş = ${fmtT(t)}`); };
$("#btnMarkA").onclick = () => { const t = nowT(); if (t == null) return needSrc(); S.markA = t; drawEditTrack(); addMsg("bot", `A işaretlendi: ${fmtT(t)}. Şimdi silinecek kısmın sonuna git ve "A'dan buraya kadar sil" de.`); };
$("#btnCutB").onclick = () => {
  const t = nowT(); if (t == null) return needSrc();
  if (S.markA == null) return addMsg("bot", "Önce \"Silme başı (A)\" ile başlangıcı işaretle.");
  const [a, b] = [S.markA, t].sort((x, y) => x - y);
  if (b - a < 0.05) return;
  cst().silinenler.push([a, b]); S.markA = null;
  edQueueSave(`Çıkarıldı: ${fmtT(a)}–${fmtT(b)}`);
};
$("#btnShowSrc").onclick = () => playClip(S.edClip);
$("#btnLive").onclick = () => (window.LIVE && LIVE.on) ? lvStop() : lvStart(simdiOut());
$("#btnShowPrev").onclick = () => S.lastPrev && play(S.lastPrev.cikti, "Önizleme · " + S.edit.ad, `sonuç · ${fmtT(S.lastPrev.sure)}`);

// ---- render
async function edRender(preview, quiet) {
  if (!S.edit) return addMsg("bot", "Önce soldan düzenlenecek bir videoya tıkla.");
  if (S.busy && quiet) return;
  try { watchEdJob(await api("/api/edit/render", {yol: S.edit.kaynak, onizleme: preview, kalite: preview ? null : ed().cikis.kalite})); }
  catch (e) { if (!quiet) addMsg("bot", "⚠️ " + e.message); }
}
function watchEdJob(job) {
  if (job.tur === "kapak") return watchJob(job, "Kapak", showKapak);
  if (job.tur === "sansur_iz") return lvTrackWatch(job);
  if (job.tur === "kuyruk") { S.kuyruk = [...(S.kuyruk || []).filter(j => j.id !== job.id), job]; renderQueue(); return qPoll(); }
  if (job.tur === "srt") return watchJob(job, "Altyazı dosyası", res => { addMsg("bot", `📄 SRT kaydedildi: ${res.ad} (${res.satir} satır)\nÇıktılar klasöründe. YouTube / TikTok'a altyazı olarak yükleyebilirsin.`); refresh(); });
  if (job.tur === "kelimeler") return watchJob(job, "Altyazı kelimeleri", res => {
    S.kw = {kaynak: S.edit && S.edit.kaynak, list: res.kelimeler};
    S.edTab = "yazi"; S.gClosed.delete("altyazi"); renderEdInspector();
    addMsg("bot", `✏ ${res.kelimeler.length} kelime bulundu. Sağdaki 🅣 Yazı › Altyazı bölümünde yanlış olanları düzelt ya da sil.`);
  });
  const preview = job.tur === "duzenle_onizleme";
  watchJob(job, preview ? "Önizleme" : "Kaydediliyor", async res => {
    if (res.onizleme) {
      S.lastPrev = res; $("#btnShowPrev").disabled = false;
      play(res.cikti, "Önizleme · " + (S.edit ? S.edit.ad : ""), `sonuç · ${fmtT(res.sure)}`);
    } else {
      addMsg("bot", res.ciktilar && res.ciktilar.length > 1 ? `✅ ${res.ciktilar.length} video kaydedildi (${fmtT(res.sure)}):\n${res.ad.split(", ").map(x => "• " + x).join("\n")}\nÇıktılar klasöründe.` : `✅ Kaydedildi: ${res.ad} (${fmtT(res.sure)})\nÇıktılar klasöründe.`);
      await refresh();
      play(res.cikti, res.ad, "Düzenlenmiş video");
    }
  });
}
$("#btnEdPrev").onclick = () => edRender(true);
$("#btnEdSave").onclick = () => edRender(false);

async function edSend(text) {
  addMsg("user", S.edit ? `[✂️ ${S.edit.ad}] ${text}` : text);
  if (!S.edit) return addMsg("bot", "Önce soldaki klasörlerden düzenlemek istediğin videoya tıkla, sonra komutunu yaz.");
  if (!/^\s*(son komutu tekrarla|tekrarla)\s*$/i.test(text)) { S.lastCmd = text; localStorage.setItem("sonKomut", text); }
  const low = text.toLocaleLowerCase("tr");
  // silme ve ritim kurgusu önce öneri olarak gelir; kullanıcı onaylamadan hiçbir şey kesilmez
  if (/(boşluk|bosluk|sessiz)/.test(low) && /(sil|kes|at|temizle|çıkar|cikar|bul)/.test(low) && !/(geri|ekle)/.test(low)) {
    addMsg("bot", "🔇 Sessiz yerleri arıyorum. Hiçbirini kendim silmeyeceğim: zaman çizelgesinde kırmızıyla işaretleyeceğim, sen seçip “Seçilenleri kes” deyince kesilecek.");
    return ztSilenceScan();
  }
  if (/(ritm|vuruş|vurus|beat)/.test(low) && /(kes|kurgu|eşle|esle|göre|gore|öner|oner)/.test(low)) {
    addMsg("bot", "🥁 Müzik ritmini ve sahneleri inceliyorum. Öneriler sağ panelde listelenecek; sen onaylamadan videoda hiçbir şey değişmeyecek.");
    S.edTab = S.ruzo ? "ruzo" : "hizli"; renderEdInspector();
    return ztBeatScan();
  }
  $("#btnSend").disabled = true;
  try {
    const before = S.edit.klipler.length, csBefore = ed().sansurler.length;
    const r = await api("/api/edit/command", {yol: S.edit.kaynak, metin: text, secili: S.edClip, simdi: simdiOut(), oto_onizle: $("#chkAutoPrev").checked && !S.busy});
    addMsg("bot", r.cevap, r.kaynak_ai === "claude" ? "Claude" : "Yerel asistan");
    if (r.klipler.length > before) S.edClip = r.klipler.length - 1;
    applyEdit(r);
    if (r.is) watchEdJob(r.is);
    else if (ed().sansurler.length > csBefore) { const x = ed().sansurler[ed().sansurler.length - 1]; lvStart(x.an ?? x.bas); }
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
  $("#btnSend").disabled = false;
}

// =============================================================== GÜNCELLEME
function updText(g) {
  if (!g) return "";
  if (g.kaynak_kod) return "Kaynak koddan çalışıyor: güncellemeler kurulu sürümde uygulama içinden yapılır.";
  if (!g.depo) return "Güncelleme adresi bu sürümde tanımlı değil.";
  if (g.durum === "var") return `Yeni sürüm hazır: ${g.yeni_surum}` + (g.tam_kurulum_gerekli ? " (tam kurulum gerekiyor)" : ` · ${g.boyut_mb} MB`);
  if (g.durum === "guncel") return "Uygulama güncel ✓";
  if (g.durum === "hata") return g.mesaj;
  return "Henüz denetlenmedi.";
}
function renderUpdInfo(g) {
  if (!g) return;
  $("#verText").textContent = g.surum;
  $("#updText").textContent = updText(g);
  $("#btnCheckUpd").disabled = !g.etkin;
  $("#btnUpdate").classList.toggle("hidden", g.durum !== "var");
  $("#btnUpdate").textContent = `⬆ Güncelleme var: ${g.yeni_surum || ""}`;
}
$("#btnCheckUpd").onclick = async () => {
  $("#updText").textContent = "Denetleniyor...";
  const g = await api("/api/update?zorla=1").catch(e => ({durum: "hata", mesaj: e.message}));
  S.state.guncelleme = {...S.state.guncelleme, ...g};
  renderUpdInfo(S.state.guncelleme);
  if (g.durum === "var") openUpd();
};
function openUpd() {
  const g = S.state.guncelleme;
  $("#updTitle").textContent = `Yeni sürüm: ${g.yeni_surum}  (şu an ${g.surum})`;
  $("#updNotes").textContent = g.notlar || "Yenilikler belirtilmemiş.";
  $("#updInfo").textContent = g.tam_kurulum_gerekli
    ? "Bu sürüm yeni bileşenler içeriyor, uygulama içinden kurulamıyor. İndirme sayfasından yeni kurulum dosyasını indir."
    : `İndirme boyutu ${g.boyut_mb} MB. Videoların, stillerin ve ayarların etkilenmez. Uygulama kendini yeniden başlatır.`;
  $("#btnUpdNow").classList.toggle("hidden", !!g.tam_kurulum_gerekli);
  $("#btnUpdPage").classList.toggle("hidden", !g.tam_kurulum_gerekli);
  $("#modal").classList.add("hidden");
  $("#modalUpd").classList.remove("hidden");
}
$("#btnUpdate").onclick = openUpd;
$("#btnUpdLater").onclick = () => $("#modalUpd").classList.add("hidden");
$("#btnUpdPage").onclick = () => api("/api/update/page", {}).catch(e => addMsg("bot", "⚠️ " + e.message));
$("#btnUpdNow").onclick = async () => {
  if (S.busy) return addMsg("bot", "Önce devam eden işin bitmesini bekle.");
  $("#modalUpd").classList.add("hidden");
  const old = S.state.guncelleme.surum;
  try {
    watchJob(await api("/api/update/apply", {}), "Güncelleme", async res => {
      showJob("Güncelleme", `Sürüm ${res.surum} kuruldu, uygulama yeniden başlıyor...`, 100);
      addMsg("bot", `⬆ Sürüm ${res.surum} kuruldu. Uygulama yeniden başlıyor...`);
      await new Promise(r => setTimeout(r, 2500));
      for (let i = 0; i < 60; i++) {
        try { const st = await api("/api/state"); if (st.guncelleme && st.guncelleme.surum !== old) return location.reload(); } catch {}
        await new Promise(r => setTimeout(r, 1000));
      }
      showJob("Güncelleme", "Uygulama kendiliğinden açılmadıysa kapatıp yeniden aç.", 100, true);
    });
  } catch (e) { addMsg("bot", "⚠️ " + e.message); }
};

(async () => {
  S.state = await api("/api/state");
  await refresh();
  await loadStyle(S.sid);
  setMode(S.ruzo ? "ruzo" : S.mode);
  const g0 = S.state.guncelleme || {};
  if (g0.geri_donuldu) addMsg("bot", `⚠️ ${g0.geri_donuldu} sürümü açılırken sorun çıktı, önceki sürüme dönüldü. Verilerin etkilenmedi.`);
  // açılıştaki arka plan denetiminin sonucunu birkaç saniye sonra al
  if (g0.etkin) setTimeout(async () => {
    try { S.state.guncelleme = await api("/api/update"); renderUpdInfo(S.state.guncelleme);
      if (S.state.guncelleme.durum === "var") addMsg("bot", `⬆ Yeni sürüm var: ${S.state.guncelleme.yeni_surum}. Üstteki "Güncelleme var" düğmesine basarak kurabilirsin.`); } catch {}
  }, 8000);
  addMsg("bot", "Merhaba, Gorildev Edit'e hoş geldin! 👋\nÜstten mod seç: ✨ Şablon Edit (referans tarzını ham videolara uygular) ya da ✂️ Video Düzenle (tek videoyu komutlarla düzenler).\n\nŞablon Edit için:\n1) Üstten bir stil seç ya da ＋ Yeni stil oluştur. Soldaki Referanslar sekmesine örnek editleri koyup \"Referanslardan öğren\" de.\n2) Ham videolarını ve müziğini ekle.\n3) Bana ne istediğini yaz: \"daha hızlı kes, flash geçiş, altyazı ekle, editle\".\nTimeline'da klipleri tıklayıp düzenleyebilir, sürükleyip yer değiştirebilir, beğendiklerini kilitleyebilirsin. ↶ ile her değişikliği geri alabilirsin.");
  const running = S.state.isler.find(j => j.durum === "calisiyor" || j.durum === "bekliyor");
  if (running) watchJob(running, "İş", running.tur === "render" ? onRendered : null);
})();

// ---- görünüm: kaydırıcıların dolu kısmı (--p) ----
(() => {
  const fill = r => { const a = +r.min || 0, b = +r.max || 100; r.style.setProperty("--p", ((+r.value - a) / ((b - a) || 1) * 100) + "%"); };
  const all = () => document.querySelectorAll('input[type=range]').forEach(fill);
  document.addEventListener("input", e => { if (e.target.type === "range") fill(e.target); }, true);
  let t = null;
  new MutationObserver(() => { clearTimeout(t); t = setTimeout(all, 30); }).observe(document.body, {childList: true, subtree: true});
  all();
})();

// =============================================================== KLAVYE KISAYOLLARI (Video Düzenle)
function edShortcut(e) {
  const p = $("#player"), k = e.key, ctrl = e.ctrlKey || e.metaKey;
  if (ctrl && k.toLowerCase() === "s") { e.preventDefault(); if (S.edit && !S.busy) edRender(false); return true; }
  if (ctrl || e.altKey) return false;
  const btn = s => { const b = $(s); if (b && !b.disabled) b.click(); };
  switch (k) {
    case " ": e.preventDefault(); if (window.LIVE && LIVE.on) lvToggle(); else if (p.src) p.paused ? p.play() : p.pause(); return true;
    case "l": case "L": btn("#btnLive"); return true;
    case "ArrowLeft": case "ArrowRight": {
      if (window.LIVE && LIVE.on) { e.preventDefault(); lvSeek(LIVE.t + (e.shiftKey ? 5 : 1) * (k === "ArrowLeft" ? -1 : 1)); return true; }
      if (!p.src) return false;
      e.preventDefault();
      const d = (e.shiftKey ? 5 : 1) * (k === "ArrowLeft" ? -1 : 1);
      p.currentTime = Math.max(0, Math.min(p.duration || 1e9, p.currentTime + d));
      return true;
    }
    case "i": case "I": btn("#btnInHere"); return true;
    case "o": case "O": btn("#btnOutHere"); return true;
    case "a": case "A": btn("#btnMarkA"); return true;
    case "b": case "B": btn("#btnCutB"); return true;
    case "p": case "P": btn("#btnEdPrev"); return true;
    case "1": case "2": case "3": case "4": case "5": case "6": case "7":
      if (!ED_TABS[+k - 1]) return true; S.edTab = ED_TABS[+k - 1][0]; localStorage.setItem("edTab", S.edTab); if (S.edit) renderEdInspector(); return true;
    case "Delete": case "Backspace": return lyDelete();
    case "/": e.preventDefault(); $("#chatText").focus(); return true;
    case "?": showShortcuts(); return true;
  }
  return false;
}
function showShortcuts() {
  addMsg("bot", "⌨ Kısayollar\n" + SHORTCUTS.map(([k, t]) => `${k}: ${t}`).join("\n"));
}
loadCat();

// =============================================================== KOPYALA / YAPIŞTIR
// Uygulama penceresinde sağ tık menüsü yok; kendi menümüz ve pano erişimimiz (tarayıcı izin vermezse sunucu üstünden).
async function panoYaz(t) {
  try { await navigator.clipboard.writeText(t); return true; } catch (e) {}
  try { await api("/api/pano", {metin: t}); return true; } catch (e) {}
  const ta = document.createElement("textarea");
  ta.value = t; document.body.appendChild(ta); ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) {}
  ta.remove();
  return ok;
}
async function panoOku() {
  try { const t = await navigator.clipboard.readText(); if (t != null) return t; } catch (e) {}
  try { return (await api("/api/pano")).metin; } catch (e) { return null; }
}
function ctxClose() { const m = $("#ctxMenu"); if (m) m.remove(); }
document.addEventListener("contextmenu", e => {
  ctxClose();
  const box = e.target.closest("textarea, input:not([type=checkbox]):not([type=range]):not([type=radio]):not([type=file]):not([type=color])");
  const sel = String(window.getSelection() || "");
  const inSel = box ? box.value.slice(box.selectionStart ?? 0, box.selectionEnd ?? 0) : "";
  const msg = e.target.closest(".msg");
  if (!box && !sel && !msg) return;
  e.preventDefault();
  const ro = box && (box.readOnly || box.disabled);
  const copyTxt = box ? inSel : sel || (msg ? msg.querySelector(".mt").textContent : "");
  const items = [];
  if (box) items.push(["cut", "Kes", "Ctrl+X", !inSel || ro]);
  items.push(["copy", box || sel ? "Kopyala" : "Mesajı kopyala", "Ctrl+C", !copyTxt]);
  if (box) items.push(["paste", "Yapıştır", "Ctrl+V", ro]);
  items.push(["all", "Tümünü seç", "Ctrl+A", false]);
  const m = document.createElement("div");
  m.id = "ctxMenu"; m.className = "ctxmenu";
  m.innerHTML = items.map(([k, l, kb, dis]) => `<button data-ctx="${k}" ${dis ? "disabled" : ""}><span>${l}</span><kbd>${kb}</kbd></button>`).join("");
  document.body.appendChild(m);
  const r = m.getBoundingClientRect();
  m.style.left = Math.min(e.clientX, innerWidth - r.width - 6) + "px";
  m.style.top = Math.min(e.clientY, innerHeight - r.height - 6) + "px";
  m.addEventListener("mousedown", ev => ev.preventDefault());       // odağı ve seçimi koru
  m.addEventListener("click", async ev => {
    const b = ev.target.closest("[data-ctx]");
    if (!b || b.disabled) return;
    const k = b.dataset.ctx;
    ctxClose();
    const put = txt => {
      box.focus();
      box.setRangeText(txt, box.selectionStart ?? box.value.length, box.selectionEnd ?? box.value.length, "end");
      box.dispatchEvent(new Event("input", {bubbles: true}));
    };
    if (k === "copy") await panoYaz(copyTxt);
    else if (k === "cut") { await panoYaz(inSel); put(""); }
    else if (k === "paste") {
      const t = await panoOku();
      if (t == null) addMsg("bot", "Panoya erişilemedi. Klavyeden Ctrl+V ile yapıştırmayı dene.");
      else put(t);
    } else if (k === "all") {
      if (box) { box.focus(); box.select(); }
      else { const rg = document.createRange(); rg.selectNodeContents(msg ? msg.querySelector(".mt") : $("#chatLog")); const s = getSelection(); s.removeAllRanges(); s.addRange(rg); }
    }
  });
});
["click", "resize", "blur"].forEach(ev => window.addEventListener(ev, e => { if (!e.target.closest || !e.target.closest("#ctxMenu")) ctxClose(); }, true));
document.addEventListener("keydown", e => { if (e.key === "Escape") ctxClose(); });

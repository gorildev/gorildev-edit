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
  capmod: [["kelime", "Tek kelime"], ["grup", "3 kelime + vurgu"], ["cumle", "Cümle"]],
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
  if (!(e.ctrlKey || e.metaKey) || ["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) return;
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
function folderData(k) {
  if (k === "ref") return {etiket: `Referanslar · ${st().ad}`, dosyalar: S.cur.referanslar, klasor: S.cur.ref_yol};
  return S.state.klasorler[k];
}
const folderKey = k => k === "ref" ? `ref:${S.sid}` : k;
function renderFolders() {
  const keys = ["ref", "ham", "muzik", "cikti"];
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
  const p = $("#player");
  const src = "/api/media?yol=" + encodeURIComponent(yol);
  segEnd = end ?? null;
  const go = () => { p.playbackRate = rate || 1; if (start != null) p.currentTime = start; p.play().catch(() => {}); };
  if (!p.src.endsWith(src)) { p.src = src; p.onloadedmetadata = () => { go(); p.onloadedmetadata = null; }; } else go();
  S.playingOutput = yol.includes("4_Ciktilar");
  $("#stageEmpty").classList.add("hidden");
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
    showJob(title, j.mesaj, j.yuzde, j.durum === "hata");
    if (j.durum === "bitti" || j.durum === "hata") {
      clearInterval(jobTimer);
      setBusy(false);
      if (j.durum === "hata") { addMsg("bot", "⚠️ " + j.hata); hideJob(6000); setTab("asistan"); }
      else { hideJob(2500); onDone && onDone(j.sonuc); }
    }
  }, 700);
}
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
  log.insertAdjacentHTML("beforeend", `<div class="msg ${who}">${esc(text)}${src ? `<span class="src">${src}</span>` : ""}</div>`);
  log.scrollTop = log.scrollHeight;
}
async function send() {
  const text = $("#chatText").value.trim();
  if (!text) return;
  $("#chatText").value = "";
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
$("#chatText").addEventListener("keydown", e => { if (e.key === "Enter") send(); });

// --------------------------------------------------------------- ayarlar
$("#btnSettings").onclick = () => {
  const m = S.state.klasorler.muzik.dosyalar;
  $("#musicSel").innerHTML = `<option value="">İlk müzik (otomatik)</option><option value="__yok__">Müziksiz</option>` +
    m.map(d => `<option value="${esc(d.ad)}">${esc(d.ad)}</option>`).join("");
  $("#musicSel").value = S.state.muzik_ayar || "";
  $("#whisperSel").innerHTML = Object.entries(S.state.whisper_boyutlar).map(([k, v]) => `<option value="${k}">${k} (${v})${k === "small" ? " · önerilen" : ""}</option>`).join("");
  $("#whisperSel").value = S.state.whisper_model;
  $("#dataDir").textContent = S.state.veri_klasoru;
  renderUpdInfo(S.state.guncelleme);
  $("#modal").classList.remove("hidden");
};
$("#btnCloseModal").onclick = () => $("#modal").classList.add("hidden");
$("#btnSaveSettings").onclick = async () => {
  const body = {muzik: $("#musicSel").value, whisper_model: $("#whisperSel").value};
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
S.edit = null; S.edSaveT = null; S.markA = null; S.lastPrev = null; S.edClip = 0;
const ED_OPT = {
  oran: [["orijinal", "Orijinal"], ["9:16", "9:16 Dikey"], ["16:9", "16:9 Yatay"], ["1:1", "1:1 Kare"], ["4:5", "4:5"]],
  dolgu: [["bulanik", "Bulanık arka plan"], ["siyah", "Siyah kenar"], ["kirp", "Kırp (doldur)"]],
  filtre: [["yok", "Yok"], ["siyah_beyaz", "S/B"], ["sepya", "Sepya"], ["sinematik", "Sinematik"], ["sicak", "Sıcak"], ["soguk", "Soğuk"], ["vintage", "Vintage"], ["canli", "Canlı"], ["soluk", "Soluk"], ["dram", "Dramatik"]],
  gecis: [["kesme", "Kesme"], ["fade", "Fade"], ["flash", "Flash"], ["zoom", "Zoom"], ["kaydirma", "Kaydırma"], ["karartma", "Karartma"], ["glitch", "Glitch"]],
};
const GECIS_ICON = {fade: "◐", flash: "✦", zoom: "⊕", kaydirma: "»", karartma: "●", glitch: "▦"};
const ed = () => S.edit.durum;
const curClip = () => S.edit && S.edit.klipler[S.edClip];
const fmtT = x => { x = +x; return x >= 60 ? `${Math.floor(x / 60)}:${(x % 60).toFixed(1).padStart(4, "0")}` : `${x.toFixed(1)} sn`; };

function setMode(m) {
  S.mode = m;
  localStorage.setItem("mod", m);
  document.body.classList.toggle("m-duzenle", m === "duzenle");
  $$("#appMode button").forEach(b => b.classList.toggle("on", b.dataset.mode === m));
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
  if (b.dataset.mode === S.mode) return;
  setMode(b.dataset.mode);
  addMsg("bot", b.dataset.mode === "duzenle"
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
  ["#btnEdReset", "#btnInHere", "#btnOutHere", "#btnMarkA", "#btnCutB", "#btnShowSrc"].forEach(s => $(s).disabled = !has || !curClip());
  if (!S.busy) ["#btnEdSave", "#btnEdPrev"].forEach(s => $(s).disabled = !has || !S.edit.klipler.length);
  $("#btnShowPrev").disabled = !S.lastPrev;
  if (!has) {
    $("#edSummary").innerHTML = `<div class="hint">Henüz video seçilmedi.</div>`;
    $("#edInspector").innerHTML = ""; $("#edHistory").innerHTML = ""; $("#etBar").innerHTML = "";
    $("#etClips").innerHTML = `<div class="eadd">Soldan bir videoya tıkla</div>`; $("#etLabel").textContent = "";
    $("#btnUndo").disabled = $("#btnRedo").disabled = true;
    return;
  }
  const E = S.edit, n = E.klipler.length;
  $("#edName").textContent = "✂️ " + E.ad;
  $("#edMeta").textContent = n ? `${n} klip · sonuç ${fmtT(E.cikis_suresi)}` + (n === 1 ? ` · orijinal ${E.klipler[0].boyut}, ${fmtT(E.klipler[0].sure)}` : "")
    : "Projede klip yok. Soldaki videolardan ＋ ile ekle.";
  $("#editInfo").textContent = n ? `${n} klip · sonuç ${fmtT(E.cikis_suresi)}` : "Projede klip yok";
  $("#edSummary").innerHTML = E.ozet.length ? E.ozet.map(o => `<div class="ed-item"><span>${esc(o.metin)}</span><button data-rm="${esc(o.anahtar)}" title="Bunu geri al">✕</button></div>`).join("")
    : `<div class="hint">Henüz değişiklik yok. Aşağıdan ayarla ya da asistana yaz.</div>`;
  const g = E.gecmis;
  $("#btnUndo").disabled = !g.geri; $("#btnRedo").disabled = !g.ileri;
  $("#btnUndo").title = g.son[0] ? `Geri al: ${g.son[0].etiket}` : "Geri alınacak adım yok";
  $("#edHistory").innerHTML = g.son.length ? g.son.map(h => `<div class="hitem"><span>${esc(h.etiket)}</span><span class="hint">${new Date(h.zaman * 1000).toLocaleTimeString("tr-TR", {hour: "2-digit", minute: "2-digit"})}</span></div>`).join("") : `<div class="hint">Henüz değişiklik yok.</div>`;
  renderEdInspector();
  drawClipStrip();
  drawEditTrack();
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
  $("#etLabel").textContent = c ? `${E.klipler.length > 1 ? S.edClip + 1 + ". klip · " : ""}${c.ad} · kaynak ${fmtT(c.sure)} → ${fmtT(c.uzunluk)}  (şeride tıkla → o ana git · kırmızı = çıkarılan)` : "";
}
$("#etClips").addEventListener("click", e => {
  const x = e.target.closest("[data-x]");
  if (x) { e.stopPropagation(); return edRemoveClip(+x.dataset.x); }
  const c = e.target.closest(".eclip");
  if (!c) return;
  S.edClip = +c.dataset.i; S.markA = null;
  renderEdit();
  playClip(S.edClip);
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

function renderEdInspector() {
  const d = ed(), c = curClip(), n = S.edit.klipler.length;
  const mus = [["", "Müzik yok"], ...S.edit.muzikler.map(m => [m.yol, m.ad])];
  let html = "";
  if (c) {
    const i = S.edClip, D = Math.max(1, c.sure), p = `klipler.${i}`;
    const items = [
      ["range", `${p}.kes.bas`, "Başlangıç (sn)", 0, D, 0.1],
      ["range", `${p}.kes.son`, "Bitiş (sn, 0=son)", 0, D, 0.1],
      ["range", `${p}.hiz`, "Hız", 0.25, 4, 0.05],
      ["toggle", `${p}.ters`, "Tersten oynat"],
      ["toggle", `${p}.sessiz`, "Bu klibin sesini kapat"],
    ];
    if (i > 0) items.push(["chips", `${p}.gecis`, null, ED_OPT.gecis], ["range", `${p}.gecis_suresi`, "Geçiş süresi", 0.1, 2, 0.05]);
    html += `<div class="group"><div class="gt">${n > 1 ? `🎬 ${i + 1}. klip` : "✂ Kes ve hız"}<span class="hint">${esc(c.ad)}</span></div>
      ${i > 0 ? `<div class="hint">Geçiş: ${i}. klipten bu klibe</div>` : ""}
      ${items.map(it => ctlHtml(it, getP(d, it[1]))).join("")}
      ${n > 1 ? `<div class="ed-row"><button class="ghost sm" data-mv="-1" ${i === 0 ? "disabled" : ""}>◀ Sola</button><button class="ghost sm" data-mv="1" ${i === n - 1 ? "disabled" : ""}>Sağa ▶</button>` : `<div class="ed-row">`}
      <button class="ghost sm" data-dup="1">⧉ Kopyala</button><button class="ghost sm danger" data-del-clip="1">🗑 Projeden çıkar</button></div>
      ${n > 1 ? `<div class="ed-row"><button class="ghost sm" data-allgecis="1" title="Bu klibin geçişini tüm kliplere uygula">Bu geçişi hepsine uygula</button></div>` : ""}</div>`;
  }
  const G = [
    {t: "⟳ Görüntü (tüm video)", extra: `<div class="ed-row"><button class="ghost sm" data-rot="-90">⟲ Sola döndür</button><button class="ghost sm" data-rot="90">⟳ Sağa döndür</button><span class="hint">${d.dondur}°</span></div>`, items: [
      ["toggle", "aynala", "Aynala (yatay çevir)"],
      ["toggle", "dikey_cevir", "Baş aşağı"],
      ["range", "yakinlastir", "Yakınlaştır", 1, 3, 0.05],
      ["toggle", "sabitle", "Titremeyi azalt (sabitle)"],
    ]},
    {t: "▭ Format", items: [["chips", "format.oran", null, ED_OPT.oran], ["chips", "format.dolgu", null, ED_OPT.dolgu]]},
    {t: "🎨 Renk", items: [
      ["chips", "renk.filtre", null, ED_OPT.filtre],
      ["range", "renk.parlaklik", "Parlaklık", -0.5, 0.5, 0.01],
      ["range", "renk.kontrast", "Kontrast", 0.3, 2.5, 0.01],
      ["range", "renk.doygunluk", "Doygunluk", 0, 3, 0.01],
      ["range", "renk.sicaklik", "Sıcaklık (K)", 2000, 12000, 100],
      ["range", "renk.keskinlik", "Keskinlik", 0, 2, 0.05],
      ["toggle", "renk.vinyet", "Vinyet"],
    ]},
    {t: "🔊 Ses ve müzik", items: [
      ["range", "ses.seviye", "Ses seviyesi", 0, 4, 0.05],
      ["toggle", "ses.sessiz", "Tüm orijinal sesleri kapat"],
      ["toggle", "ses.gurultu_azalt", "Gürültü azalt"],
      ["select", "muzik.dosya", "Müzik", mus],
      ["range", "muzik.seviye", "Müzik sesi", 0, 2, 0.05],
    ]},
    {t: "◐ Solma", items: [["range", "solma.giris", "Başta (sn)", 0, 5, 0.1], ["range", "solma.cikis", "Sonda (sn)", 0, 5, 0.1]]},
    {t: "💬 Altyazı", items: [
      ["toggle", "altyazi.aktif", "Konuşmadan otomatik altyazı"],
      ["select", "altyazi.mod", "Görünüm", OPT.capmod],
      ["select", "altyazi.konum", "Konum", OPT.konum],
      ["range", "altyazi.boyut", "Boyut", 30, 160, 1],
      ["text", "altyazi.renk", "Renk"],
      ["text", "altyazi.vurgu", "Vurgu rengi"],
      ["toggle", "altyazi.buyuk_harf", "BÜYÜK HARF"],
      ["select", "altyazi.dil", "Dil", OPT.dil],
    ]},
  ];
  for (const grp of G) html += `<div class="group"><div class="gt">${grp.t}</div>${grp.extra || ""}${grp.items.map(it => ctlHtml(it, getP(d, it[1]))).join("")}</div>`;
  html += `<div class="group"><div class="gt">🅣 Yazı ekle</div>
    <div class="ed-add">
      <input class="full" id="tTxt" placeholder="Yazı metni">
      <input id="tBas" type="number" step="0.1" min="0" placeholder="Başlangıç sn (0)">
      <input id="tSon" type="number" step="0.1" min="0" placeholder="Bitiş sn (boş=son)">
      <select id="tKon"><option value="ust">Üstte</option><option value="orta" selected>Ortada</option><option value="alt">Altta</option></select>
      <select id="tRenk"><option value="beyaz">Beyaz</option><option value="sari">Sarı</option><option value="kirmizi">Kırmızı</option><option value="#2E9BFF">Mavi</option><option value="yesil">Yeşil</option><option value="pembe">Pembe</option></select>
      <button class="accent full" id="btnAddText">＋ Yazıyı ekle</button>
    </div><div class="hint">Eklenen yazılar "Yapılanlar" listesinde görünür, ✕ ile silinir. Zamanlar sonuç videosuna göredir.</div></div>`;
  $("#edInspector").innerHTML = html;
}

function edQueueSave(label) {
  clearTimeout(S.edSaveT);
  S.edSaveT = setTimeout(async () => {
    try { applyEdit(await api("/api/edit/save", {yol: S.edit.kaynak, durum: ed(), etiket: label})); maybeAutoPrev(); }
    catch (e) { addMsg("bot", "⚠️ " + e.message); }
  }, label ? 0 : 500);
}
let autoPrevT = null;
function maybeAutoPrev() {
  if (!$("#chkAutoPrev").checked || !S.edit || !S.edit.klipler.length) return;
  clearTimeout(autoPrevT);
  autoPrevT = setTimeout(() => edRender(true, true), 1200);
}
$("#edInspector").addEventListener("input", e => {
  const el = e.target, k = el.dataset.k;
  if (!k || !S.edit) return;
  let v = el.type === "checkbox" ? el.checked : el.value;
  if (el.type === "range") { v = parseFloat(v); el.nextElementSibling.textContent = v.toFixed(el.step < 1 ? 2 : 0); }
  setP(ed(), k, v);
  edQueueSave();
});
$("#edInspector").addEventListener("click", e => {
  if (!S.edit) return;
  const chip = e.target.closest(".chip");
  if (chip) { setP(ed(), chip.dataset.k, chip.dataset.v); return edQueueSave("Elle ayar"); }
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
  if (e.target.id === "btnAddText") {
    const metin = $("#tTxt").value.trim();
    if (!metin) return $("#tTxt").focus();
    ed().yazilar.push({metin, bas: +$("#tBas").value || 0, son: +$("#tSon").value || 0, konum: $("#tKon").value, boyut: 80, renk: $("#tRenk").value});
    edQueueSave(`Yazı: ${metin.slice(0, 30)}`);
  }
});
$("#edSummary").addEventListener("click", async e => {
  const b = e.target.closest("[data-rm]");
  if (!b || !S.edit) return;
  applyEdit(await api("/api/edit/remove", {yol: S.edit.kaynak, anahtar: b.dataset.rm}));
  maybeAutoPrev();
});
$("#btnEdReset").onclick = async () => {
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
$("#btnShowPrev").onclick = () => S.lastPrev && play(S.lastPrev.cikti, "Önizleme · " + S.edit.ad, `sonuç · ${fmtT(S.lastPrev.sure)}`);

// ---- render
async function edRender(preview, quiet) {
  if (!S.edit) return addMsg("bot", "Önce soldan düzenlenecek bir videoya tıkla.");
  if (S.busy && quiet) return;
  try { watchEdJob(await api("/api/edit/render", {yol: S.edit.kaynak, onizleme: preview})); }
  catch (e) { if (!quiet) addMsg("bot", "⚠️ " + e.message); }
}
function watchEdJob(job) {
  const preview = job.tur === "duzenle_onizleme";
  watchJob(job, preview ? "Önizleme" : "Kaydediliyor", async res => {
    if (res.onizleme) {
      S.lastPrev = res; $("#btnShowPrev").disabled = false;
      play(res.cikti, "Önizleme · " + (S.edit ? S.edit.ad : ""), `sonuç · ${fmtT(res.sure)}`);
    } else {
      addMsg("bot", `✅ Kaydedildi: ${res.ad} (${fmtT(res.sure)})\nÇıktılar klasöründe.`);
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
  $("#btnSend").disabled = true;
  try {
    const before = S.edit.klipler.length;
    const r = await api("/api/edit/command", {yol: S.edit.kaynak, metin: text, secili: S.edClip, oto_onizle: $("#chkAutoPrev").checked && !S.busy});
    addMsg("bot", r.cevap, r.kaynak_ai === "claude" ? "Claude" : "Yerel asistan");
    if (r.klipler.length > before) S.edClip = r.klipler.length - 1;
    applyEdit(r);
    if (r.is) watchEdJob(r.is);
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
  setMode(S.mode);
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

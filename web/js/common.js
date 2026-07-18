/* RoadRisk AI — ortak çekirdek: durum, harita, segment katmanı, zaman kontrolü,
   paylaşılan segment kartı. Tüm metrikler canlı API'den (gerçek modellerden).
   Zaman modları: "replay" (geçmiş verinin simülasyonu) | "forecast"
   (şimdi..+48s, gerçek Open-Meteo tahmini) — rozet ve API `mode` alanı ile
   dürüstçe etiketlenir. */

"use strict";

const API = (window.ROADRISK_API || "http://127.0.0.1:8000");
const GUN = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
const AY = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];

const state = {
  mode: "city",                       // city | fleet
  region: null,                       // null = birincil bölge; yoksa slug
  regions: [],                        // /regions yanıtı (app.js doldurur)
  timeMode: "replay",                 // replay | forecast
  replay: { startMs: null, hours: 0, idx: 0 },
  forecast: { startMs: null, hours: 49, idx: 0 },
  playing: false, timer: null, stepHours: 6, stepMs: 800,
  model: "catboost", crime: false,
  segLayer: null, crimeLayer: null, routeLayers: [], focusMarker: null,
  origin: null, dest: null, armed: "origin", routeActive: false,
  persona: "high_value",
  selectedSid: null, fetchToken: 0,
  cityTab: "priority", fleetTab: "route",
};

/* Basit olay veriyolu: zaman/mod değişimlerine modüller abone olur. */
const bus = {
  _h: {},
  on(ev, fn) { (this._h[ev] = this._h[ev] || []).push(fn); },
  emit(ev, ...args) { (this._h[ev] || []).forEach(fn => fn(...args)); },
};

/* ---- yardımcılar ---- */
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function narrateWidget(kind, facts) {
  // Sonuç kartlarına eklenen "Doğal dilde açıkla" düğmesi + NARRATION kutusu.
  // /narrate yalnız verilen gerçek sayıları düzyazıya çevirir; LLM kapalıysa
  // deterministik özet döner. Her iki durumda da "AI/özet" etiketi görünür.
  const wrap = el("div"); wrap.style.cssText = "margin-top:10px";
  const btn = el("button", null, "🤖 Doğal dilde açıkla");
  btn.style.cssText = "background:#0369A1;color:#fff;border:none;border-radius:8px;" +
    "padding:6px 12px;font-size:12.5px;font-weight:600;cursor:pointer";
  const out = el("div"); out.hidden = true;
  out.style.cssText = "margin-top:8px;background:#F0F9FF;border:1px solid #BAE6FD;" +
    "border-radius:10px;padding:10px 12px";
  btn.onclick = async () => {
    btn.disabled = true; btn.textContent = "🤖 Yazılıyor…";
    try {
      const d = await jpost(`${API}/narrate`, { kind, facts });
      out.replaceChildren();
      const badge = el("span", null, d.fallback ? "🤖 ÖZET" : "🤖 AI İLE YAZILDI");
      badge.style.cssText = "display:inline-block;background:#0369A1;color:#fff;" +
        "font-size:10px;font-weight:700;letter-spacing:.03em;padding:2px 7px;border-radius:999px";
      const p = el("p", null, d.text);
      p.style.cssText = "margin:6px 0 0;font-size:13px;line-height:1.5;color:#0C2A3A";
      const src = el("p", null, d.fallback
        ? "LLM devrede değil — deterministik özet (gerçek sayılar; yeni sayı yok)."
        : `${d.source} · yalnız gerçek sayılardan; sayısal doğrulamadan geçti.`);
      src.style.cssText = "margin:6px 0 0;font-size:11px;color:#5B7488";
      out.append(badge, p, src); out.hidden = false; btn.hidden = true;
    } catch (e) {
      btn.disabled = false; btn.textContent = "🤖 Doğal dilde açıkla";
      toast("Doğal dil özeti alınamadı.");
    }
  };
  wrap.append(btn, out);
  return wrap;
}
function reportButton(kind, getParams, label) {
  // Sonuç kartlarına eklenen "Rapor oluştur" düğmesi. /report/render sunucuda
  // sonucu YENİDEN HESAPLAR (istemci sayısına güvenilmez), bölümlü doğal dil
  // özetiyle zengin HTML rapor döner; yeni sekmede açılır (Yazdır→PDF).
  const btn = el("button", null, label || "📄 Rapor oluştur");
  btn.style.cssText = "margin-top:10px;background:#4F46E5;color:#fff;border:none;" +
    "border-radius:8px;padding:6px 12px;font-size:12.5px;font-weight:600;cursor:pointer";
  btn.onclick = async () => {
    const params = (typeof getParams === "function") ? getParams() : getParams;
    if (params === null || params === undefined) return;  // geçersiz girdi → sessiz çık
    const old = btn.textContent;
    btn.disabled = true; btn.textContent = "📄 Rapor hazırlanıyor…";
    try {
      const r = await fetch(withRegion(`${API}/report/render`), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, params }),
      });
      if (!r.ok) throw new Error(String(r.status));
      const html = await r.text();
      const url = URL.createObjectURL(new Blob([html], { type: "text/html" }));
      window.open(url, "_blank");
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) {
      toast("Rapor oluşturulamadı.");
    } finally {
      btn.disabled = false; btn.textContent = old;
    }
  };
  return btn;
}
function riskColor(s) {
  const stops = [[0, [23, 166, 115]], [40, [230, 167, 0]], [70, [242, 102, 43]], [100, [220, 39, 67]]];
  s = Math.max(0, Math.min(100, s));
  for (let i = 1; i < stops.length; i++) {
    if (s <= stops[i][0]) {
      const [a, ca] = stops[i - 1], [b, cb] = stops[i];
      const f = (s - a) / (b - a);
      const c = ca.map((v, k) => Math.round(v + f * (cb[k] - v)));
      return `rgb(${c[0]},${c[1]},${c[2]})`;
    }
  }
  return "rgb(220,39,67)";
}
function crimeColor(s) {
  // Mor skala — kaza rampasından görsel olarak ayrık (suç = ayrı kavram).
  const stops = [[0, [237, 233, 254]], [50, [139, 92, 246]], [100, [91, 33, 182]]];
  s = Math.max(0, Math.min(100, s));
  for (let i = 1; i < stops.length; i++) {
    if (s <= stops[i][0]) {
      const [a, ca] = stops[i - 1], [b, cb] = stops[i];
      const f = (s - a) / (b - a);
      const c = ca.map((v, k) => Math.round(v + f * (cb[k] - v)));
      return `rgb(${c[0]},${c[1]},${c[2]})`;
    }
  }
  return "rgb(91,33,182)";
}
function tw() { return state.timeMode === "replay" ? state.replay : state.forecast; }
function isoAt(idx) { const t = tw(); return new Date(t.startMs + idx * 3600e3).toISOString(); }
function isoNow() { return isoAt(tw().idx); }
function dateNow() { return isoNow().slice(0, 10); }
function fmtNow() {
  const t = tw();
  const d = new Date(t.startMs + t.idx * 3600e3);
  const hh = String(d.getUTCHours()).padStart(2, "0");
  return { text: `${d.getUTCDate()} ${AY[d.getUTCMonth()]} ${d.getUTCFullYear()} · ${hh}:00 UTC`,
           wk: GUN[d.getUTCDay()] };
}
function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove("show"), 2400);
}
function withRegion(url) {
  // Tüm API çağrılarını tek noktadan bölgeler: birincil bölgede param eklenmez
  // (geri uyumlu URL'ler + tarayıcı önbelleği bölge başına ayrışır).
  if (!state.region) return url;
  return url + (url.includes("?") ? "&" : "?") + "region=" + encodeURIComponent(state.region);
}
async function jget(url) {
  const r = await fetch(withRegion(url));
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
async function jpost(url, body) {
  const r = await fetch(withRegion(url), { method: "POST",
    headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
function wxIcon(code) {
  if (code == null) return "🌡️";
  if (code === 0) return "☀️";
  if (code <= 3) return "⛅";
  if (code === 45 || code === 48) return "🌫️";
  if (code >= 51 && code <= 67) return "🌧️";
  if (code >= 71 && code <= 77) return "🌨️";
  if (code >= 80 && code <= 82) return "🌦️";
  if (code >= 95) return "⛈️";
  return "🌤️";
}

/* ---- harita (aydınlık, ücretsiz sağlayıcılar + otomatik yedek) ----
   CartoCDN bazı ağlardan erişilemiyor; varsayılan standart OSM, hata hâlinde
   sıradaki ücretsiz sağlayıcıya geçilir. */
const TILE_PROVIDERS = [
  { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    opts: { attribution: '© <a href="https://openstreetmap.org">OpenStreetMap</a> katkıcıları', maxZoom: 19 } },
  { url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    opts: { attribution: "© Esri — World Street Map", maxZoom: 19 } },
  { url: "https://{s}.basemap.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png",
    opts: { attribution: '© OpenStreetMap © <a href="https://carto.com/">CARTO</a>',
            subdomains: "abcd", maxZoom: 20 } },
];
const map = L.map("map", { zoomControl: true }).setView([37.773, -122.431], 13);
let baseLayer = null;
function mountBasemap(i) {
  if (i >= TILE_PROVIDERS.length) return;
  const p = TILE_PROVIDERS[i];
  if (baseLayer) map.removeLayer(baseLayer);
  baseLayer = L.tileLayer(p.url, p.opts).addTo(map);
  let errors = 0, loaded = false;
  baseLayer.on("tileload", () => { loaded = true; errors = 0; });
  baseLayer.on("tileerror", () => {
    errors += 1;
    if (!loaded && errors >= 4) mountBasemap(i + 1);
  });
}
mountBasemap(0);

/* Yerel PMTiles basemap: API'nin /tiles/<slug>.pmtiles arşivi varsa dış tile
   sağlayıcılarına HİÇ çıkılmaz (tam çevrimdışı harita). Yoksa/başarısızsa
   mevcut raster zinciri (OSM→Esri→Carto) devrede kalır. */
async function tryLocalBasemap(slug) {
  if (typeof protomapsL === "undefined") return false;
  const url = `${API}/tiles/${slug}.pmtiles`;
  try {
    const h = await fetch(url, { method: "HEAD" });
    if (!h.ok) return false;
  } catch (e) { return false; }
  try {
    const layer = protomapsL.leafletLayer({
      url, flavor: "light",
      attribution: '© <a href="https://openstreetmap.org">OpenStreetMap</a> · <a href="https://protomaps.com">Protomaps</a> (yerel)',
    });
    if (baseLayer) map.removeLayer(baseLayer);
    baseLayer = layer.addTo(map);
    return true;
  } catch (e) { return false; }
}

map.createPane("crimePane"); map.getPane("crimePane").style.zIndex = 640;
map.createPane("routes"); map.getPane("routes").style.zIndex = 650;

/* Canvas renderer: 27k+ polyline SVG DOM yerine tek canvas'a çizilir —
   pan/zoom/zaman değişimlerindeki "kasma"nın ana çözümü. */
const segRenderer = L.canvas({ padding: 0.4 });
const crimeRenderer = L.canvas({ pane: "crimePane", padding: 0.4 });

/* ---- segment katmanları (kaza riski + opsiyonel suç) ---- */
let _lastFetch = { bbox: null, key: null };  // tamponlu bbox önbelleği

function _viewportInLast() {
  if (!_lastFetch.bbox) return false;
  const b = map.getBounds();
  const [w, s, e, n] = _lastFetch.bbox;
  return b.getWest() >= w && b.getEast() <= e && b.getSouth() >= s && b.getNorth() <= n;
}

async function refreshSegments(force = false) {
  const key = `${isoNow()}|${state.model}|${state.crime}|${state.routeActive}`;
  // Görünüm son tamponlu bbox içindeyse ve veri anahtarı değişmediyse atla.
  if (!force && key === _lastFetch.key && _viewportInLast()) return;

  const b = map.getBounds().pad(0.3);  // %30 tampon: küçük pan'lar isteğe dönüşmez
  const bboxArr = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
  const bbox = bboxArr.map(v => v.toFixed(5)).join(",");
  const token = ++state.fetchToken;
  const inc = "interval" + (state.crime ? ",crime" : "");
  let data;
  try {
    data = await jget(`${API}/segments?t=${encodeURIComponent(isoNow())}&bbox=${bbox}` +
                      `&model=${state.model}&include=${inc}`);
  } catch (e) { toast("Segmentler alınamadı — API çalışıyor mu?"); return; }
  if (token !== state.fetchToken) return;
  _lastFetch = { bbox: bboxArr, key };
  paintModeBadge(data.mode);

  if (state.segLayer) map.removeLayer(state.segLayer);
  if (state.crimeLayer) { map.removeLayer(state.crimeLayer); state.crimeLayer = null; }

  // Suç alt-katmanı: mor geniş zemin çizgisi (kaza rampasının ALTINDA).
  if (state.crime) {
    state.crimeLayer = L.geoJSON(data.geojson, {
      renderer: crimeRenderer,
      style: f => {
        const c = f.properties.crime_risk || 0;
        // Yüzdelik skor şehrin yarısını >50 yapar; haritayı boğmamak için
        // yalnız gerçekten yoğun koridorlar (üst dilim) belirginleşir.
        const t = Math.max(0, (c - 55) / 45);          // 0..1, 55 altı görünmez
        return { color: crimeColor(c), weight: 2 + t * 9,
                 opacity: t > 0 ? 0.08 + t * t * 0.55 : 0 };
      },
      interactive: false,
    }).addTo(map);
  }

  const segIdx = {};      // sid → layer (focusSegment vurgusu için)
  const segCenters = {};  // sid → [lat,lng] (en-yakın-segment tıklama toleransı için)
  state.segLayer = L.geoJSON(data.geojson, {
    renderer: segRenderer,
    style: f => {
      const p = f.properties;
      const s = p.risk_score;
      let base = 0.5 + (s / 100) * 0.45;
      // Belirsizlik görselleştirme: geniş bantlı segmentler soluklaşır.
      const width = (p.risk_hi != null && p.risk_lo != null) ? p.risk_hi - p.risk_lo : 0;
      if (width > 25) base *= 0.45;
      return { color: riskColor(s), weight: 1.5 + (s / 100) * 4.5,
               opacity: state.routeActive ? base * 0.25 : base };
    },
    onEachFeature: (f, layer) => {
      const sid = f.properties.segment_id;
      segIdx[sid] = layer;
      const co = f.geometry && f.geometry.coordinates;  // [[lng,lat],...]
      if (co && co.length) {
        const m = co[Math.floor(co.length / 2)];
        segCenters[sid] = [m[1], m[0]];
      }
      layer.on("click", e => onSegmentClick(sid, e.latlng));
      layer.on("mouseover", () => layer.setStyle({ weight: 7, opacity: 1 }));
      layer.on("mouseout", () => state.segLayer.resetStyle(layer));
    },
  }).addTo(map);
  state._segIdx = segIdx;
  state._segCenters = segCenters;
  bus.emit("refreshed");
}

/* Segment tıklaması: Filo/Rota sekmesinde boş konum varsa tıklanan yer
   origin/dest olur (yol üstünden nokta seçimi); aksi halde segment kartı. */
let _segClickTs = 0;  // en son doğrudan segment tıklaması (harita-tıklama tekilleştirme)
function onSegmentClick(sid, latlng) {
  _segClickTs = performance.now();
  if (state.mode === "fleet" && state.fleetTab === "route"
      && (!state.origin || !state.dest) && latlng) {
    const p = [latlng.lat, latlng.lng];
    if (state.armed === "origin") { state.origin = p; state.armed = "dest"; }
    else { state.dest = p; state.armed = "origin"; }
    if (window.RR.fleet) window.RR.fleet.renderPoints();
    return;
  }
  // Toplu plan sekmesinde yol üstüne tıklama = depo/durak noktası.
  if (state.mode === "fleet" && state.fleetTab === "batch" && latlng
      && window.RR.fleet) {
    window.RR.fleet.addBatchPoint([latlng.lat, latlng.lng]);
    return;
  }
  // Sigorta modunda yol üstüne tıklama = adres/rota/hasar noktası.
  if (state.mode === "insurance" && latlng && window.RR.insurance) {
    window.RR.insurance.addPoint(latlng);
    return;
  }
  selectSegment(sid);
}

/* ---- segment odak + kalıcı vurgu ----
   Öncelik/hotspot/rota-dökümü satırları buradan geçer: haritayı segmentin
   GEOMETRİSİNE oturtur ve segmenti kalın vurgu çizgisiyle işaretler. */
function focusSegment(sid, latlng) {
  const apply = () => {
    const layer = state._segIdx && state._segIdx[sid];
    if (!layer) return false;
    clearFocus();
    map.fitBounds(layer.getBounds().pad(0.6), { maxZoom: 17 });
    state.focusMarker = L.polyline(layer.getLatLngs(), {
      pane: "routes", color: "#4F46E5", weight: 10, opacity: 0.45,
    }).addTo(map);
    return true;
  };
  if (apply()) return;
  // Segment mevcut tamponun dışında: önce konuma uç, veri gelince vurgula.
  if (latlng) map.setView(latlng, 16);
  const once = () => { apply(); offRefreshed(once); };
  const offRefreshed = (fn) => {
    bus._h.refreshed = (bus._h.refreshed || []).filter(h => h !== fn);
  };
  bus.on("refreshed", once);
}
function clearFocus() {
  if (state.focusMarker) { map.removeLayer(state.focusMarker); state.focusMarker = null; }
}

/* İnce risk çizgilerini tam isabet ettirmek zor; şehir modunda yola YAKIN
   (boş zemine) tıklama en yakın segmenti seçer (~300 m tolerans). Doğrudan
   segmente tıklanmışsa (layer click) burası atlanır (tekilleştirme). */
function selectNearestSegment(latlng) {
  const c = state._segCenters;
  if (!c) return;
  let best = null, bestD = Infinity;
  for (const sid in c) {
    const dlat = c[sid][0] - latlng.lat, dlng = c[sid][1] - latlng.lng;
    const d = dlat * dlat + dlng * dlng;
    if (d < bestD) { bestD = d; best = sid; }
  }
  if (best && bestD < 9e-6) selectSegment(best);  // ~0,003° ≈ 300 m eşiği
}
map.on("click", e => {
  if (state.mode !== "city") return;
  if (performance.now() - _segClickTs < 120) return;  // doğrudan segment tıklaması oldu
  selectNearestSegment(e.latlng);
});

function paintModeBadge(mode) {
  const badge = document.getElementById("modeBadge");
  if (mode === "forecast") {
    badge.textContent = "Tahmin (48 saat) · gerçek hava tahmini";
    badge.classList.add("forecast");
  } else {
    badge.textContent = "Simüle gerçek zamanlı · replay";
    badge.classList.remove("forecast");
  }
}

/* ---- paylaşılan segment kartı ---- */
async function selectSegment(sid) {
  state.selectedSid = sid;
  bus.emit("segment-tab");           // aktif modda Segment sekmesine geç
  // ANINDA geri bildirim: kartı aç + "yükleniyor" göster. Soğuk /risk (SHAP
  // açıklamasıyla) ~0,6 sn sürebiliyor; beklerken kullanıcı tıklamanın kaydını görsün.
  document.getElementById("segHint").hidden = true;
  const card = document.getElementById("segCard");
  card.hidden = false;
  document.getElementById("segId").textContent = sid;
  const loadingScore = document.getElementById("segScore");
  loadingScore.textContent = "…";
  loadingScore.style.color = "var(--muted, #647089)";
  let exp;
  try {
    exp = await jget(`${API}/risk/${encodeURIComponent(sid)}` +
                     `?t=${encodeURIComponent(isoNow())}&detail=true`);
  } catch (e) { toast("Açıklama alınamadı."); return; }
  if (state.selectedSid !== sid) return;  // bu sırada başka segment seçildiyse iptal
  const score = document.getElementById("segScore");
  score.textContent = exp.risk_score; score.style.color = riskColor(exp.risk_score);
  const band = document.getElementById("segBand");
  band.textContent = exp.interval ? `[${exp.interval[0]}–${exp.interval[1]}]` : "";
  band.title = "Belirsizlik bandı: bu skor bandındaki gerçek olay oranı aralığı (~%90 kapsam)";
  document.getElementById("segProb").textContent = exp.prob.toFixed(4);
  document.getElementById("segId").textContent = sid;
  document.getElementById("segSummary").textContent = exp.summary;

  const crimeRow = document.getElementById("segCrime");
  if (exp.crime_risk != null) {
    crimeRow.hidden = false;
    document.getElementById("segCrimeVal").textContent = exp.crime_risk;
  } else crimeRow.hidden = true;

  const box = document.getElementById("segFactors");
  box.replaceChildren();
  exp.factors.forEach(fac => {
    const up = fac.direction === "artırıcı";
    const wrap = el("div", "factor " + (up ? "up" : "down"));
    const row = el("div", "row");
    row.append(el("span", "fname", fac.label),
               el("span", "fpct", (up ? "+" : "−") + fac.contribution_pct.toFixed(0) + "%"));
    const track = el("div", "track"); const fill = el("div", "fill"); track.append(fill);
    wrap.append(row, track, el("div", "ftext", fac.text));
    box.appendChild(wrap);
    requestAnimationFrame(() => { fill.style.width = fac.contribution_pct + "%"; });
  });

  bus.emit("segment-selected", sid, exp);
  renderDetail(exp.detail);
  loadSparkline(sid);
  loadMonthly(sid);

  // Rapor + karşılaştırma aksiyonları (segCard içinde idempotent tek satır).
  const segCardEl = document.getElementById("segCard");
  if (segCardEl) {
    let rrow = document.getElementById("segReportRow");
    if (!rrow) {
      rrow = el("div"); rrow.id = "segReportRow";
      rrow.style.cssText = "margin-top:10px;display:flex;gap:8px;flex-wrap:wrap";
      segCardEl.appendChild(rrow);
    }
    rrow.replaceChildren();
    rrow.append(reportButton("segment", () => ({ segment_id: sid, t: isoNow(), hour: 18 })));
    const cmp = el("button", null, "⊕ Karşılaştırmaya ekle");
    cmp.style.cssText = "background:#0F766E;color:#fff;border:none;border-radius:8px;" +
      "padding:6px 12px;font-size:12.5px;font-weight:600;cursor:pointer";
    cmp.onclick = () => compareTray.add(sid);
    rrow.append(cmp);
  }
}

function renderDetail(d) {
  const box = document.getElementById("segDetail");
  box.replaceChildren();
  if (!d) return;
  const groups = [
    ["Yol", [["Tip", d.road.highway], ["Uzunluk (m)", d.road.length_m],
      ["Şerit", d.road.lanes], ["Hız (km/s)", d.road.maxspeed_kph],
      ["Kavşak der.", d.road.junction_degree], ["Virajlılık", d.road.sinuosity]]],
    ["Hava", [["Yağış", d.weather.precipitation], ["Sıcaklık °C", d.weather.temperature_2m],
      ["Rüzgâr", d.weather.wind_speed_10m]]],
    ["Geçmiş", [["Toplam kaza", d.history.hist_crash_count], ["Son 30g", d.history.hist_crash_30d],
      ["Komşu 30g", d.history.neigh_crash_30d]]],
  ];
  groups.forEach(([title, items]) => {
    box.appendChild(el("h4", null, title));
    const grid = el("div", "kv");
    items.forEach(([k, v]) => {
      const it = el("div", "item");
      it.append(el("span", null, k), el("span", "v", v == null ? "—" : String(v)));
      grid.appendChild(it);
    });
    box.appendChild(grid);
  });
}

async function loadSparkline(sid) {
  const wrap = document.getElementById("segSpark");
  let tl;
  try { tl = await jget(`${API}/risk/${encodeURIComponent(sid)}/timeline?date=${dateNow()}`); }
  catch (e) { wrap.hidden = true; return; }
  const pts = tl.points.map(p => p.risk_score);
  const svg = document.getElementById("sparkSvg");
  while (svg.firstChild) svg.removeChild(svg.firstChild);
  const W = 240, H = 54, max = Math.max(100, ...pts);
  const x = i => (i / 23) * W;
  const y = v => H - 4 - (v / max) * (H - 8);
  const NS = "http://www.w3.org/2000/svg";
  const poly = document.createElementNS(NS, "polyline");
  poly.setAttribute("fill", "none");
  poly.setAttribute("stroke", "var(--accent)");
  poly.setAttribute("stroke-width", "2");
  poly.setAttribute("points", pts.map((v, i) => `${x(i)},${y(v)}`).join(" "));
  svg.appendChild(poly);
  const cur = document.createElementNS(NS, "circle");
  const t = tw();
  const h = new Date(t.startMs + t.idx * 3600e3).getUTCHours();
  cur.setAttribute("cx", x(h)); cur.setAttribute("cy", y(pts[h] || 0));
  cur.setAttribute("r", "3.5"); cur.setAttribute("fill", riskColor(pts[h] || 0));
  svg.appendChild(cur);
  wrap.hidden = false;
}

/* ---- hava rozeti ---- */
async function refreshWeather() {
  let w;
  try { w = await jget(`${API}/weather?t=${encodeURIComponent(isoNow())}`); }
  catch (e) { return; }
  const badge = document.getElementById("wxBadge");
  badge.replaceChildren();
  badge.append(el("span", "ico", wxIcon(w.weather_code)));
  const parts = [];
  if (w.temperature_2m != null) parts.push(`${w.temperature_2m.toFixed(0)}°C`);
  if (w.precipitation != null) parts.push(`${w.precipitation.toFixed(1)} mm`);
  if (w.wind_speed_10m != null) parts.push(`${w.wind_speed_10m.toFixed(0)} km/s`);
  if (w.mode === "forecast") parts.push("tahmin");
  parts.forEach(v => badge.append(el("span", null, v)));
  // Kural tabanlı hava uyarısı (eşik) — banner. Tahmin modeli DEĞİLDİR.
  try {
    const a = await jget(`${API}/weather/alerts?t=${encodeURIComponent(isoNow())}`);
    const al = document.getElementById("wxAlert");
    if (a.alerts && a.alerts.length) {
      al.textContent = "⚠ " + a.alerts.map(x => x.text).join(" · ");
      al.hidden = false;
    } else { al.hidden = true; }
  } catch (e) { /* uyarı alınamazsa gizli kalır (uydurma yok) */ }
}

/* ---- aylık risk trendi (segment kartı) ---- */
async function loadMonthly(sid) {
  const wrap = document.getElementById("segMonthly");
  let d;
  try { d = await jget(`${API}/risk/${encodeURIComponent(sid)}/monthly`); }
  catch (e) { wrap.hidden = true; return; }
  const pts = d.points || [];
  const svg = document.getElementById("monthlySvg");
  while (svg.firstChild) svg.removeChild(svg.firstChild);
  if (!pts.length) { wrap.hidden = true; return; }
  const W = 240, H = 54, n = pts.length;
  const max = Math.max(100, ...pts.map(p => p.risk_score));
  const bw = (W / n) * 0.7;
  const NS = "http://www.w3.org/2000/svg";
  pts.forEach((p, i) => {
    const h = (p.risk_score / max) * (H - 8);
    const rct = document.createElementNS(NS, "rect");
    rct.setAttribute("x", i * (W / n) + (W / n - bw) / 2);
    rct.setAttribute("y", H - 4 - h);
    rct.setAttribute("width", bw);
    rct.setAttribute("height", h);
    rct.setAttribute("fill", riskColor(p.risk_score));
    const title = document.createElementNS(NS, "title");
    title.textContent = `${p.month}: ${p.risk_score}`;
    rct.appendChild(title);
    svg.appendChild(rct);
  });
  wrap.hidden = false;
}

/* ---- zaman kontrolü (replay penceresi + 48s tahmin penceresi) ---- */
const slider = document.getElementById("timeSlider");
function paintTime() {
  const f = fmtNow();
  document.getElementById("nowText").textContent = f.text;
  document.getElementById("nowWk").textContent = f.wk;
}
async function onTimeChanged() {
  paintTime();
  await refreshSegments();
  refreshWeather();
  bus.emit("time", isoNow());
  if (state.selectedSid && !document.getElementById("segCard").hidden) {
    const activeTab = state.mode === "city" ? state.cityTab : state.fleetTab;
    if (activeTab === "segment" || activeTab === "fsegment") selectSegment(state.selectedSid);
  }
}
slider.addEventListener("input", () => { tw().idx = +slider.value; paintTime(); });
slider.addEventListener("change", () => { tw().idx = +slider.value; onTimeChanged(); });

const playBtn = document.getElementById("playBtn");
function prefetchNext() {
  // Oynatmada bir SONRAKİ adımı arka planda ısıt: yanıt tarayıcı önbelleğine
  // (Cache-Control) girer ve sunucu saat-önbelleği dolar → oynatma takılmaz.
  const t = tw();
  const nextIdx = (t.idx + state.stepHours) % t.hours;
  const b = map.getBounds().pad(0.3);
  const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]
    .map(v => v.toFixed(5)).join(",");
  const inc = "interval" + (state.crime ? ",crime" : "");
  fetch(withRegion(`${API}/segments?t=${encodeURIComponent(isoAt(nextIdx))}&bbox=${bbox}` +
        `&model=${state.model}&include=${inc}`)).catch(() => {});
}
function tick() {
  const t = tw();
  t.idx = (t.idx + state.stepHours) % t.hours;
  slider.value = t.idx; onTimeChanged();
  prefetchNext();
}
playBtn.addEventListener("click", () => {
  state.playing = !state.playing;
  playBtn.textContent = state.playing ? "⏸" : "▶";
  if (state.playing) state.timer = setInterval(tick, state.stepMs); else clearInterval(state.timer);
});
const speeds = [[6, 800, "6s / adım"], [24, 700, "1g / adım"], [1, 600, "1s / adım"]];
let speedI = 0;
document.getElementById("speedBtn").addEventListener("click", () => {
  speedI = (speedI + 1) % speeds.length;
  const [h, ms, lbl] = speeds[speedI];
  state.stepHours = h; state.stepMs = ms;
  document.getElementById("speedBtn").textContent = lbl;
  if (state.playing) { clearInterval(state.timer); state.timer = setInterval(tick, ms); }
});

/* 48s tahmin anahtarı: kaydırıcı şimdi..+48s penceresine geçer. */
document.getElementById("fcToggle").addEventListener("click", () => {
  const btn = document.getElementById("fcToggle");
  state.timeMode = state.timeMode === "replay" ? "forecast" : "replay";
  const fc = state.timeMode === "forecast";
  btn.setAttribute("aria-pressed", String(fc));
  if (fc) {
    const now = new Date(); now.setUTCMinutes(0, 0, 0);
    state.forecast.startMs = now.getTime();
    state.forecast.idx = Math.min(state.forecast.idx, 48);
    document.getElementById("timeCap").textContent =
      "Tahmin penceresi — önümüzdeki 48 saat, gerçek Open-Meteo hava tahminiyle skorlanır";
    toast("Tahmin modu: şimdi → +48 saat");
  } else {
    document.getElementById("timeCap").textContent =
      "Zaman kaydırıcısı — geçmiş veriyi aynı pipeline'dan yeniden oynatır";
    toast("Replay modu: geçmiş veri penceresi");
  }
  const t = tw();
  slider.min = 0; slider.max = t.hours - 1; slider.value = t.idx;
  onTimeChanged();
});

/* ---- üst şerit kontrolleri ---- */
document.querySelectorAll("#modelSeg button").forEach(btn => {
  btn.addEventListener("click", () => {
    state.model = btn.dataset.model;
    document.querySelectorAll("#modelSeg button").forEach(b =>
      b.setAttribute("aria-pressed", String(b === btn)));
    // DÜRÜSTLÜK: STGNN checkpoint'i eğitim anındaki şehir-içi ağı kapsar;
    // v3.1'de genişletilen banliyö segmentlerinde STGNN skoru yoktur.
    toast(state.model === "stgnn"
      ? "STGNN — günlük; kapsam: eğitim anındaki şehir içi ağ"
      : "CatBoost — saatlik, tüm ağ");
    refreshSegments();
  });
});
document.getElementById("crimeToggle").addEventListener("click", async () => {
  state.crime = !state.crime;
  const btn = document.getElementById("crimeToggle");
  btn.setAttribute("aria-pressed", String(state.crime));
  document.getElementById("legendCrime").hidden = !state.crime;
  if (state.crime) {
    // Etiket, aktif yönteme göre API'den gelir (indeks ↔ model servis modu).
    try {
      const m = await jget(`${API}/crime/meta`);
      toast(`Suç katmanı: ${m.label_tr}`);
      const label = document.querySelector("#legendCrime .label");
      if (label) label.textContent = m.method === "catboost_model" ? "Suç (model)" : "Suç (indeks)";
      // DÜRÜSTLÜK: sağlayıcı yetki alanı bölgeden darsa (ör. şehir dışı
      // banliyöler) kapsam notu kullanıcıya bir kez gösterilir.
      if (m.coverage_note && label) {
        label.title = m.coverage_note;
        if (!state._coverageToasted) { toast(m.coverage_note); state._coverageToasted = true; }
      }
    } catch (e) { toast("Suç katmanı açık"); }
  }
  refreshSegments();
});

/* moveend debounce: hızlı pan/zoom zincirinde tek istek. */
let _moveT = null;
map.on("moveend", () => {
  clearTimeout(_moveT);
  _moveT = setTimeout(() => { refreshSegments(); bus.emit("moveend"); }, 250);
});

/* Dışa açılan çekirdek (city/fleet/app modülleri kullanır). */
/* Bölge değişiminde durum temizliği (app.js setRegion çağırır). */
function resetForRegion() {
  state.selectedSid = null;
  clearFocus();
  _lastFetch = { bbox: null, key: null };
  state.fetchToken++;
  const card = document.getElementById("segCard");
  const hint = document.getElementById("segHint");
  if (card) card.hidden = true;
  if (hint) hint.hidden = false;
}

async function openReportArchive() {
  // Üretilmiş raporların arşivini gösteren basit overlay; tıklama yeni sekmede açar.
  const back = el("div");
  back.style.cssText = "position:fixed;inset:0;background:rgba(15,23,42,.45);z-index:2000;" +
    "display:flex;align-items:flex-start;justify-content:center;padding:6vh 16px";
  const box = el("div");
  box.style.cssText = "background:#fff;border-radius:14px;max-width:560px;width:100%;" +
    "max-height:82vh;overflow:auto;padding:18px 20px;box-shadow:0 12px 40px rgba(0,0,0,.3)";
  const head = el("div"); head.style.cssText = "display:flex;justify-content:space-between;align-items:center";
  const h = el("h3", null, "🗂 Rapor arşivi"); h.style.cssText = "margin:0;font-size:16px;color:#312E81";
  const x = el("button", null, "✕"); x.style.cssText = "border:none;background:none;font-size:18px;cursor:pointer;color:#6B7280";
  x.onclick = () => back.remove();
  head.append(h, x);
  const list = el("div"); list.style.cssText = "margin-top:12px";
  list.append(el("p", null, "Yükleniyor…"));
  box.append(head, list); back.append(box);
  back.onclick = (e) => { if (e.target === back) back.remove(); };
  document.body.append(back);
  try {
    const items = await jget(`${API}/report/list`);
    list.replaceChildren();
    if (!items.length) { list.append(el("p", null, "Henüz üretilmiş rapor yok.")); return; }
    items.forEach(it => {
      const row = el("a", null);
      row.href = withRegion(`${API}/report/open/${encodeURIComponent(it.name)}`);
      row.target = "_blank";
      row.style.cssText = "display:flex;justify-content:space-between;gap:10px;padding:9px 11px;" +
        "border:1px solid #E5E7EB;border-radius:9px;margin-bottom:7px;text-decoration:none;color:#1F2430";
      const left = el("div");
      left.append(el("div", null, it.title));
      const meta = el("div", null, it.created); meta.style.cssText = "font-size:11.5px;color:#6B7280;margin-top:2px";
      left.append(meta);
      const open = el("span", null, "Aç ↗"); open.style.cssText = "color:#4F46E5;font-weight:600;font-size:12.5px;white-space:nowrap";
      row.append(left, open);
      list.append(row);
    });
  } catch (e) {
    list.replaceChildren(el("p", null, "Arşiv yüklenemedi."));
  }
}

/* Segment karşılaştırma tepsisi: seçili segment ID'lerini toplar, ≥2 olunca
   "Karşılaştırma raporu" düğmesi gösterir (kind=compare). */
const compareTray = {
  ids: [],
  _tray: null,
  add(sid) {
    if (!sid || this.ids.includes(sid)) { toast("Segment zaten listede."); return; }
    this.ids.push(sid); this._render(); toast(`Karşılaştırmaya eklendi (${this.ids.length}).`);
  },
  clear() { this.ids = []; this._render(); },
  _render() {
    if (!this._tray) {
      this._tray = el("div");
      this._tray.style.cssText = "position:fixed;left:14px;bottom:84px;z-index:1500;background:#fff;" +
        "border:1px solid #D8DCE6;border-radius:12px;padding:10px 12px;box-shadow:0 6px 20px rgba(0,0,0,.18);" +
        "max-width:280px;font-size:12.5px";
      document.body.append(this._tray);
    }
    this._tray.replaceChildren();
    if (!this.ids.length) { this._tray.style.display = "none"; return; }
    this._tray.style.display = "block";
    const title = el("div", null, `⊕ Karşılaştırma (${this.ids.length} segment)`);
    title.style.cssText = "font-weight:700;color:#312E81;margin-bottom:6px";
    this._tray.append(title);
    this.ids.forEach(sid => {
      const chip = el("span", null, sid);
      chip.style.cssText = "display:inline-block;background:#EEF1F9;border-radius:6px;padding:2px 6px;" +
        "margin:0 5px 5px 0;font-size:11px;color:#3730A3";
      this._tray.append(chip);
    });
    const row = el("div"); row.style.cssText = "margin-top:4px;display:flex;gap:8px;align-items:center";
    if (this.ids.length >= 2) {
      row.append(reportButton("compare",
        () => ({ segment_ids: this.ids.slice(), t: isoNow() }),
        "📄 Karşılaştırma raporu"));
    } else {
      const hint = el("span", null, "En az 2 segment ekleyin"); hint.style.cssText = "color:#6B7280;font-size:11.5px";
      row.append(hint);
    }
    const clr = el("button", null, "Temizle");
    clr.style.cssText = "margin-top:10px;background:none;border:none;color:#B91C1C;cursor:pointer;font-size:11.5px";
    clr.onclick = () => this.clear();
    row.append(clr);
    this._tray.append(row);
  },
};

window.RR = {
  API, state, bus, map, el, riskColor, crimeColor, narrateWidget, reportButton,
  openReportArchive, compareTray,
  isoNow, dateNow, isoAt, tw, toast, jget, jpost, withRegion,
  refreshSegments, refreshWeather, selectSegment, focusSegment, clearFocus,
  resetForRegion, paintTime, onTimeChanged, slider, tryLocalBasemap, mountBasemap,
};

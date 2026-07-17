/* RoadRisk AI — arayüz mantığı (Leaflet + FastAPI).
   Tüm metrikler canlı API'den (gerçek modellerden) gelir. "Gerçek zamanlı",
   geçmiş veriyi zaman kaydırıcısıyla yeniden oynatan bir simülasyondur. */

"use strict";

const API = (window.ROADRISK_API || "http://127.0.0.1:8000");
const GUN = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
const AY = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];

const state = {
  startMs: null, hours: 0, idx: 0,
  playing: false, timer: null, stepHours: 6, stepMs: 800,
  tab: "segment", model: "catboost",
  segLayer: null, routeLayers: [], focusMarker: null,
  origin: null, dest: null, armed: "origin", routeActive: false,
  selectedSid: null, fetchToken: 0,
};

/* ---- yardımcılar ---- */
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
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
function isoAt(idx) { return new Date(state.startMs + idx * 3600e3).toISOString(); }
function dateAt(idx) { return isoAt(idx).slice(0, 10); }
function fmt(idx) {
  const d = new Date(state.startMs + idx * 3600e3);
  const hh = String(d.getUTCHours()).padStart(2, "0");
  return { text: `${d.getUTCDate()} ${AY[d.getUTCMonth()]} ${d.getUTCFullYear()} · ${hh}:00`,
           wk: GUN[d.getUTCDay()] };
}
function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove("show"), 2200);
}
async function jget(url) {
  const r = await fetch(url);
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

/* ---- harita (AYDINLIK basemap, ücretsiz sağlayıcılar + otomatik yedek) ----
   CartoCDN bazı ağlardan erişilemiyor (harita boş kalıyordu); varsayılan artık
   standart OSM. Art arda tile hatasında sıradaki ücretsiz sağlayıcıya geçilir. */
const TILE_PROVIDERS = [
  {
    url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    opts: { attribution: '© <a href="https://openstreetmap.org">OpenStreetMap</a> katkıcıları', maxZoom: 19 },
  },
  {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    opts: { attribution: "© Esri — World Street Map", maxZoom: 19 },
  },
  {
    url: "https://{s}.basemap.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png",
    opts: {
      attribution: '© <a href="https://openstreetmap.org">OpenStreetMap</a> © <a href="https://carto.com/">CARTO</a>',
      subdomains: "abcd", maxZoom: 20,
    },
  },
];
const map = L.map("map", { zoomControl: true }).setView([37.773, -122.431], 13);
let baseLayer = null;
function mountBasemap(i) {
  if (i >= TILE_PROVIDERS.length) return; // tüm sağlayıcılar düştü — risk ağı yine görünür
  const p = TILE_PROVIDERS[i];
  if (baseLayer) map.removeLayer(baseLayer);
  baseLayer = L.tileLayer(p.url, p.opts).addTo(map);
  let errors = 0, loaded = false;
  baseLayer.on("tileload", () => { loaded = true; errors = 0; });
  baseLayer.on("tileerror", () => {
    errors += 1;
    if (!loaded && errors >= 4) mountBasemap(i + 1); // hiç yüklenemedi → sıradakine geç
  });
}
mountBasemap(0);
map.createPane("routes"); map.getPane("routes").style.zIndex = 650;

/* ---- segment risk katmanı ---- */
async function refreshSegments() {
  const b = map.getBounds();
  const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(v => v.toFixed(5)).join(",");
  const token = ++state.fetchToken;
  let data;
  try { data = await jget(`${API}/segments?t=${encodeURIComponent(isoAt(state.idx))}&bbox=${bbox}&model=${state.model}`); }
  catch (e) { toast("Segmentler alınamadı — API çalışıyor mu?"); return; }
  if (token !== state.fetchToken) return;
  if (state.segLayer) map.removeLayer(state.segLayer);
  state.segLayer = L.geoJSON(data.geojson, {
    style: f => {
      const s = f.properties.risk_score;
      const base = 0.5 + (s / 100) * 0.45;
      return { color: riskColor(s), weight: 1.5 + (s / 100) * 4.5,
               opacity: state.routeActive ? base * 0.25 : base };
    },
    onEachFeature: (f, layer) => {
      layer.on("click", () => selectSegment(f.properties.segment_id));
      layer.on("mouseover", () => layer.setStyle({ weight: 7, opacity: 1 }));
      layer.on("mouseout", () => state.segLayer.resetStyle(layer));
    },
  }).addTo(map);
}

/* ---- segment açıklama (detaylı) ---- */
async function selectSegment(sid) {
  setTab("segment");
  state.selectedSid = sid;
  let exp;
  try { exp = await jget(`${API}/risk/${encodeURIComponent(sid)}?t=${encodeURIComponent(isoAt(state.idx))}&detail=true`); }
  catch (e) { toast("Açıklama alınamadı."); return; }
  document.getElementById("segHint").hidden = true;
  document.getElementById("segCard").hidden = false;
  const score = document.getElementById("segScore");
  score.textContent = exp.risk_score; score.style.color = riskColor(exp.risk_score);
  document.getElementById("segProb").textContent = exp.prob.toFixed(4);
  document.getElementById("segId").textContent = sid;
  document.getElementById("segSummary").textContent = exp.summary;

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

  renderDetail(exp.detail);
  loadSparkline(sid);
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
  try { tl = await jget(`${API}/risk/${encodeURIComponent(sid)}/timeline?date=${dateAt(state.idx)}`); }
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
  // şu anki saat imleci
  const cur = document.createElementNS(NS, "circle");
  const h = new Date(state.startMs + state.idx * 3600e3).getUTCHours();
  cur.setAttribute("cx", x(h)); cur.setAttribute("cy", y(pts[h] || 0));
  cur.setAttribute("r", "3.5"); cur.setAttribute("fill", riskColor(pts[h] || 0));
  svg.appendChild(cur);
  wrap.hidden = false;
}

/* ---- rota ---- */
function clearRoutes(restore = true) {
  state.routeLayers.forEach(l => map.removeLayer(l));
  state.routeLayers = [];
  if (restore) { state.routeActive = false; if (state.segLayer) refreshSegments(); }
}
function ptLabel(p) { return p ? `${p[0].toFixed(4)}, ${p[1].toFixed(4)}` : "—"; }
function renderPoints() {
  document.getElementById("origVal").textContent = state.origin ? ptLabel(state.origin) : "— (haritaya tıklayın)";
  document.getElementById("destVal").textContent = ptLabel(state.dest);
  document.getElementById("origVal").classList.toggle("armed", state.armed === "origin" && state.tab === "route");
  document.getElementById("destVal").classList.toggle("armed", state.armed === "dest" && state.tab === "route");
  document.getElementById("routeGo").disabled = !(state.origin && state.dest);
}
async function computeRoute() {
  if (!(state.origin && state.dest)) return;
  const body = { origin: { lat: state.origin[0], lng: state.origin[1] },
                 dest: { lat: state.dest[0], lng: state.dest[1] }, t: isoAt(state.idx) };
  let res;
  try {
    const r = await fetch(`${API}/route`, { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(); res = await r.json();
  } catch (e) { toast("Rota bulunamadı."); return; }
  clearRoutes(false);
  state.routeActive = true;
  if (state.segLayer) state.segLayer.setStyle({ opacity: 0.1 });
  const P = { pane: "routes" };
  const safeCase = L.polyline(res.safest.coordinates, { ...P, color: "#05070C", weight: 11, opacity: .9 }).addTo(map);
  const fastCase = L.polyline(res.fastest.coordinates, { ...P, color: "#05070C", weight: 8, opacity: .9 }).addTo(map);
  const safe = L.polyline(res.safest.coordinates, { ...P, color: "#17A673", weight: 6, opacity: 1 }).addTo(map);
  const fast = L.polyline(res.fastest.coordinates, { ...P, color: "#4F46E5", weight: 4, opacity: 1, dashArray: "1,7" }).addTo(map);
  state.routeLayers = [safeCase, fastCase, safe, fast];
  map.fitBounds(safe.getBounds().extend(fast.getBounds()), { padding: [60, 60] });
  const s = res.summary;
  document.getElementById("fastMin").textContent = s.fastest_min.toFixed(1) + " dk";
  document.getElementById("safeMin").textContent = s.safest_min.toFixed(1) + " dk";
  document.getElementById("riskCut").textContent = "−" + s.risk_reduction_pct.toFixed(1) + "%";
  document.getElementById("extraMin").textContent = "+" + s.extra_min.toFixed(1) + " dk";
  document.getElementById("tradeoff").classList.add("show");
  renderRouteSegs(res.top_risky || []);
}
function renderRouteSegs(segs) {
  const box = document.getElementById("routeSegs");
  box.replaceChildren();
  segs.forEach(sg => {
    const row = el("div", "lrow");
    const chip = el("div", "chip", String(sg.risk_score));
    chip.style.background = riskColor(sg.risk_score);
    const meta = el("div", "meta");
    meta.append(el("div", "id", sg.segment_id), el("div", "sub", `${sg.length_m} m`));
    row.append(chip, meta);
    row.addEventListener("click", () => selectSegment(sg.segment_id));
    box.appendChild(row);
  });
}

map.on("click", e => {
  if (state.tab !== "route") return;
  const p = [e.latlng.lat, e.latlng.lng];
  if (state.armed === "origin") { state.origin = p; state.armed = "dest"; }
  else { state.dest = p; state.armed = "origin"; }
  renderPoints();
});

/* ---- hotspots ---- */
async function loadHotspots() {
  const b = map.getBounds();
  const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(v => v.toFixed(5)).join(",");
  let data;
  try { data = await jget(`${API}/hotspots?t=${encodeURIComponent(isoAt(state.idx))}&n=20&bbox=${bbox}`); }
  catch (e) { return; }
  const box = document.getElementById("hotRows");
  box.replaceChildren();
  data.hotspots.forEach((h, i) => {
    const row = el("div", "lrow");
    const chip = el("div", "chip", String(h.risk_score));
    chip.style.background = riskColor(h.risk_score);
    const meta = el("div", "meta");
    meta.append(el("div", "id", `#${i + 1} · ${h.segment_id}`), el("div", "sub", `${h.lat.toFixed(4)}, ${h.lng.toFixed(4)}`));
    row.append(chip, meta);
    row.addEventListener("click", () => {
      map.setView([h.lat, h.lng], 16);
      if (state.focusMarker) map.removeLayer(state.focusMarker);
      state.focusMarker = L.circleMarker([h.lat, h.lng], { pane: "routes", radius: 10,
        color: "#4F46E5", weight: 3, fill: false }).addTo(map);
      selectSegment(h.segment_id);
    });
    box.appendChild(row);
  });
}

/* ---- hava rozeti ---- */
async function refreshWeather() {
  let w;
  try { w = await jget(`${API}/weather?t=${encodeURIComponent(isoAt(state.idx))}`); }
  catch (e) { return; }
  const badge = document.getElementById("wxBadge");
  badge.replaceChildren();
  badge.append(el("span", "ico", wxIcon(w.weather_code)));
  const parts = [];
  if (w.temperature_2m != null) parts.push([`${w.temperature_2m.toFixed(0)}°C`]);
  if (w.precipitation != null) parts.push([`${w.precipitation.toFixed(1)} mm`]);
  if (w.wind_speed_10m != null) parts.push([`${w.wind_speed_10m.toFixed(0)} km/s`]);
  parts.forEach(([v]) => badge.append(el("span", null, v)));
}

/* ---- sekmeler ---- */
function setTab(name) {
  state.tab = name;
  document.querySelectorAll(".tab").forEach(t => t.setAttribute("aria-selected", String(t.dataset.tab === name)));
  document.querySelectorAll(".tabpane").forEach(p => { p.dataset.active = String(p.dataset.tab === name); });
  renderPoints();
  if (name === "hotspots") loadHotspots();
}
document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => setTab(t.dataset.tab)));
document.getElementById("routeReset").addEventListener("click", () => {
  state.origin = state.dest = null; state.armed = "origin"; clearRoutes();
  document.getElementById("tradeoff").classList.remove("show"); renderPoints();
});
document.getElementById("routeGo").addEventListener("click", computeRoute);

/* ---- model seçici ---- */
document.querySelectorAll("#modelSeg button").forEach(btn => {
  btn.addEventListener("click", () => {
    state.model = btn.dataset.model;
    document.querySelectorAll("#modelSeg button").forEach(b =>
      b.setAttribute("aria-pressed", String(b === btn)));
    toast(state.model === "stgnn" ? "STGNN — günlük, merkez koridor" : "CatBoost — saatlik, tüm ağ");
    refreshSegments();
  });
});

/* ---- zaman kaydırıcısı / replay ---- */
const slider = document.getElementById("timeSlider");
function paintTime() {
  const f = fmt(state.idx);
  document.getElementById("nowText").textContent = f.text;
  document.getElementById("nowWk").textContent = f.wk;
}
async function onTimeChanged() {
  paintTime();
  await refreshSegments();
  refreshWeather();
  if (state.routeActive) computeRoute();         // zaman değişince rota yeniden hesaplanır
  if (state.tab === "hotspots") loadHotspots();
  if (state.selectedSid && !document.getElementById("segCard").hidden && state.tab === "segment")
    selectSegment(state.selectedSid);            // segment kartını yeni ana göre tazele
}
slider.addEventListener("input", () => { state.idx = +slider.value; paintTime(); });
slider.addEventListener("change", () => { state.idx = +slider.value; onTimeChanged(); });

const playBtn = document.getElementById("playBtn");
function tick() { state.idx = (state.idx + state.stepHours) % state.hours; slider.value = state.idx; onTimeChanged(); }
function togglePlay() {
  state.playing = !state.playing;
  playBtn.textContent = state.playing ? "⏸" : "▶";
  if (state.playing) state.timer = setInterval(tick, state.stepMs); else clearInterval(state.timer);
}
playBtn.addEventListener("click", togglePlay);
const speeds = [[6, 800, "6s / adım"], [24, 700, "1g / adım"], [1, 600, "1s / adım"]];
let speedI = 0;
document.getElementById("speedBtn").addEventListener("click", () => {
  speedI = (speedI + 1) % speeds.length;
  const [h, ms, lbl] = speeds[speedI];
  state.stepHours = h; state.stepMs = ms;
  document.getElementById("speedBtn").textContent = lbl;
  if (state.playing) { clearInterval(state.timer); state.timer = setInterval(tick, ms); }
});

map.on("moveend", () => { refreshSegments(); if (state.tab === "hotspots") loadHotspots(); });

/* ---- başlangıç ---- */
(async function init() {
  let h;
  try { h = await jget(`${API}/health`); }
  catch (e) { toast("API'ye bağlanılamadı (make serve?)"); return; }
  const start = new Date(h.date_start + "T00:00:00Z");
  const end = new Date(h.date_end + "T23:00:00Z");
  state.startMs = start.getTime();
  state.hours = Math.round((end.getTime() - state.startMs) / 3600e3) + 1;
  const def = new Date("2023-02-15T18:00:00Z").getTime();
  state.idx = Math.min(state.hours - 1, Math.max(0, Math.round((def - state.startMs) / 3600e3)));
  slider.min = 0; slider.max = state.hours - 1; slider.value = state.idx;
  paintTime();
  try {
    const m = await jget(`${API}/models`);
    if (!m.models.some(x => x.key === "stgnn"))
      document.querySelector('#modelSeg button[data-model="stgnn"]').style.display = "none";
  } catch (e) { /* models yoksa yalnız catboost */ }
  setTab("segment");
  await refreshSegments();
  refreshWeather();
  toast(`${h.region} · ${h.n_segments.toLocaleString("tr")} segment yüklendi`);
})();

/* Hata ayıklama / test erişimi. */
window.ROADRISK = { map, state, selectSegment, computeRoute, setTab, loadHotspots, refreshWeather };

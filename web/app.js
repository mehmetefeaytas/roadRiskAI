/* RoadRisk AI — arayüz mantığı (Leaflet + FastAPI).
   Tüm metrikler canlı API'den (gerçek modelden) gelir. "Gerçek zamanlı",
   geçmiş veriyi zaman kaydırıcısıyla yeniden oynatan bir simülasyondur. */

"use strict";

const API = (window.ROADRISK_API || "http://127.0.0.1:8000");
const GUN = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
const AY = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];

const state = {
  startMs: null, hours: 0, idx: 0,
  playing: false, timer: null, stepHours: 6, stepMs: 800,
  mode: "segment",
  segLayer: null, routeLayers: [],
  origin: null, dest: null, armed: "origin",
  fetchToken: 0,
};

/* ---- yardımcılar ---- */
function riskColor(s) {
  const stops = [[0, [47, 191, 113]], [40, [245, 197, 24]], [70, [255, 122, 69]], [100, [229, 72, 77]]];
  s = Math.max(0, Math.min(100, s));
  for (let i = 1; i < stops.length; i++) {
    if (s <= stops[i][0]) {
      const [a, ca] = stops[i - 1];
      const [b, cb] = stops[i];
      const f = (s - a) / (b - a);
      const c = ca.map((v, k) => Math.round(v + f * (cb[k] - v)));
      return `rgb(${c[0]},${c[1]},${c[2]})`;
    }
  }
  return "rgb(229,72,77)";
}
function isoAt(idx) { return new Date(state.startMs + idx * 3600e3).toISOString(); }
function fmt(idx) {
  const d = new Date(state.startMs + idx * 3600e3);
  const hh = String(d.getUTCHours()).padStart(2, "0");
  return {
    text: `${d.getUTCDate()} ${AY[d.getUTCMonth()]} ${d.getUTCFullYear()} · ${hh}:00`,
    wk: GUN[d.getUTCDay()],
  };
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
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

/* ---- harita ---- */
const map = L.map("map", { zoomControl: true, attributionControl: true })
  .setView([37.773, -122.431], 13);
L.tileLayer("https://{s}.basemap.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
  attribution: '© <a href="https://openstreetmap.org">OpenStreetMap</a> © <a href="https://carto.com/">CARTO</a>',
  subdomains: "abcd", maxZoom: 20,
}).addTo(map);

// Rotalar her zaman risk katmanının üstünde kalsın diye ayrı pane (yüksek z-index).
map.createPane("routes");
map.getPane("routes").style.zIndex = 650;

/* ---- segment risk katmanı ---- */
async function refreshSegments() {
  const b = map.getBounds();
  const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(v => v.toFixed(5)).join(",");
  const token = ++state.fetchToken;
  let data;
  try {
    data = await jget(`${API}/segments?t=${encodeURIComponent(isoAt(state.idx))}&bbox=${bbox}`);
  } catch (e) { toast("Segmentler alınamadı — API çalışıyor mu?"); return; }
  if (token !== state.fetchToken) return; // eskimiş yanıtı yok say
  if (state.segLayer) map.removeLayer(state.segLayer);
  state.segLayer = L.geoJSON(data.geojson, {
    style: f => {
      const s = f.properties.risk_score;
      const base = 0.45 + (s / 100) * 0.5;
      return { color: riskColor(s), weight: 1.5 + (s / 100) * 4.5,
               opacity: state.routeActive ? base * 0.22 : base };
    },
    onEachFeature: (f, layer) => {
      layer.on("click", () => selectSegment(f.properties.segment_id));
      layer.on("mouseover", () => layer.setStyle({ weight: 7, opacity: 1 }));
      layer.on("mouseout", () => state.segLayer.resetStyle(layer));
    },
  }).addTo(map);
}

/* ---- segment açıklama (SHAP) ---- */
async function selectSegment(sid) {
  setTab("segment");
  let exp;
  try { exp = await jget(`${API}/risk/${encodeURIComponent(sid)}?t=${encodeURIComponent(isoAt(state.idx))}`); }
  catch (e) { toast("Açıklama alınamadı."); return; }
  document.getElementById("segHint").hidden = true;
  document.getElementById("segCard").hidden = false;
  const score = document.getElementById("segScore");
  score.textContent = exp.risk_score;
  score.style.color = riskColor(exp.risk_score);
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
    const track = el("div", "track");
    const fill = el("div", "fill");
    track.append(fill);
    wrap.append(row, track, el("div", "ftext", fac.text));
    box.appendChild(wrap);
    requestAnimationFrame(() => { fill.style.width = fac.contribution_pct + "%"; });
  });
}

/* ---- rota ---- */
function clearRoutes(restore = true) {
  state.routeLayers.forEach(l => map.removeLayer(l));
  state.routeLayers = [];
  if (restore) {
    state.routeActive = false;
    if (state.segLayer) refreshSegments();  // heatmap'i tam opaklığa döndür
  }
}
function ptLabel(p) { return p ? `${p[0].toFixed(4)}, ${p[1].toFixed(4)}` : "—"; }
function renderPoints() {
  document.getElementById("origVal").textContent = state.origin ? ptLabel(state.origin) : "— (haritaya tıklayın)";
  document.getElementById("destVal").textContent = ptLabel(state.dest);
  document.getElementById("origVal").classList.toggle("armed", state.armed === "origin" && state.mode === "route");
  document.getElementById("destVal").classList.toggle("armed", state.armed === "dest" && state.mode === "route");
  document.getElementById("routeGo").disabled = !(state.origin && state.dest);
}
async function computeRoute() {
  const body = { origin: { lat: state.origin[0], lng: state.origin[1] },
                 dest: { lat: state.dest[0], lng: state.dest[1] }, t: isoAt(state.idx) };
  let res;
  try {
    const r = await fetch(`${API}/route`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!r.ok) throw new Error();
    res = await r.json();
  } catch (e) { toast("Rota bulunamadı."); return; }
  clearRoutes(false);
  state.routeActive = true;
  if (state.segLayer) state.segLayer.setStyle({ opacity: 0.1 });  // heatmap'i geri plana al
  const P = { pane: "routes" };
  // Koyu "casing" (hale) → rota çizgileri heatmap üstünde net görünür.
  const safeCase = L.polyline(res.safest.coordinates, { ...P, color: "#05070C", weight: 11, opacity: 0.95 }).addTo(map);
  const fastCase = L.polyline(res.fastest.coordinates, { ...P, color: "#05070C", weight: 8, opacity: 0.95 }).addTo(map);
  const safe = L.polyline(res.safest.coordinates, { ...P, color: "#2FBF71", weight: 6, opacity: 1 }).addTo(map);
  const fast = L.polyline(res.fastest.coordinates, { ...P, color: "#7C8CF8", weight: 4, opacity: 1, dashArray: "1,7" }).addTo(map);
  state.routeLayers = [safeCase, fastCase, safe, fast];
  map.fitBounds(safe.getBounds().extend(fast.getBounds()), { padding: [60, 60] });
  const s = res.summary;
  document.getElementById("fastMin").textContent = s.fastest_min.toFixed(1) + " dk";
  document.getElementById("safeMin").textContent = s.safest_min.toFixed(1) + " dk";
  document.getElementById("riskCut").textContent = "−" + s.risk_reduction_pct.toFixed(1) + "%";
  document.getElementById("extraMin").textContent = "+" + s.extra_min.toFixed(1) + " dk";
  document.getElementById("tradeoff").classList.add("show");
}

map.on("click", e => {
  if (state.mode !== "route") return;
  const p = [e.latlng.lat, e.latlng.lng];
  if (state.armed === "origin") { state.origin = p; state.armed = "dest"; }
  else { state.dest = p; state.armed = "origin"; }
  renderPoints();
});

/* ---- sekmeler ---- */
function setTab(name) {
  state.mode = name;
  document.querySelectorAll(".tab").forEach(t => t.setAttribute("aria-selected", String(t.dataset.tab === name)));
  document.querySelectorAll(".tabpane").forEach(p => { p.dataset.active = String(p.dataset.tab === name); });
  renderPoints();
}
document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => setTab(t.dataset.tab)));
document.getElementById("routeReset").addEventListener("click", () => {
  state.origin = state.dest = null; state.armed = "origin"; clearRoutes();
  document.getElementById("tradeoff").classList.remove("show"); renderPoints();
});
document.getElementById("routeGo").addEventListener("click", computeRoute);

/* ---- zaman kaydırıcısı / replay ---- */
const slider = document.getElementById("timeSlider");
function paintTime() {
  const f = fmt(state.idx);
  document.getElementById("nowText").textContent = f.text;
  document.getElementById("nowWk").textContent = f.wk;
}
slider.addEventListener("input", () => { state.idx = +slider.value; paintTime(); });
slider.addEventListener("change", () => { state.idx = +slider.value; paintTime(); refreshSegments(); });

const playBtn = document.getElementById("playBtn");
function tick() {
  state.idx = (state.idx + state.stepHours) % state.hours;
  slider.value = state.idx; paintTime(); refreshSegments();
}
function togglePlay() {
  state.playing = !state.playing;
  playBtn.textContent = state.playing ? "⏸" : "▶";
  if (state.playing) state.timer = setInterval(tick, state.stepMs);
  else clearInterval(state.timer);
}
playBtn.addEventListener("click", togglePlay);
const speeds = [[6, 800, "6s / adım"], [24, 600, "1g / adım"], [1, 500, "1s / adım"]];
let speedI = 0;
document.getElementById("speedBtn").addEventListener("click", () => {
  speedI = (speedI + 1) % speeds.length;
  const [h, ms, lbl] = speeds[speedI];
  state.stepHours = h; state.stepMs = ms;
  document.getElementById("speedBtn").textContent = lbl;
  if (state.playing) { clearInterval(state.timer); state.timer = setInterval(tick, ms); }
});

map.on("moveend", () => refreshSegments());

/* Hata ayıklama / test erişimi. */
window.ROADRISK = { map, state, selectSegment, computeRoute, setTab };

/* ---- başlangıç ---- */
(async function init() {
  let h;
  try { h = await jget(`${API}/health`); }
  catch (e) { toast("API'ye bağlanılamadı (make serve?)"); return; }
  const start = new Date(h.date_start + "T00:00:00Z");
  const end = new Date(h.date_end + "T23:00:00Z");
  state.startMs = start.getTime();
  state.hours = Math.round((end.getTime() - state.startMs) / 3600e3) + 1;
  // varsayılan: kış akşamı (2023 Şubat ~18:00) — anlamlı bir replay anı.
  const def = new Date("2023-02-15T18:00:00Z").getTime();
  state.idx = Math.min(state.hours - 1, Math.max(0, Math.round((def - state.startMs) / 3600e3)));
  slider.min = 0; slider.max = state.hours - 1; slider.value = state.idx;
  paintTime();
  setTab("segment");
  await refreshSegments();
  toast(`${h.region} · ${h.n_segments.toLocaleString("tr")} segment yüklendi`);
})();

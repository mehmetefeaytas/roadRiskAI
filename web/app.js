/* RoadRisk AI — önyükleme + mod yönlendirici (#city | #fleet | #insurance).
   Tek motor, üç lens: Şehir Güvenliği (belediye) | Filo Operasyonları (kargo) |
   Sigorta (poliçe fiyatlama + hasar bağlamı). */

"use strict";

(function boot() {
  const { API, state, bus, el, toast, jget, slider, paintTime } = window.RR;

  /* --- mod anahtarı --- */
  function setMode(name) {
    state.mode = name;
    document.querySelectorAll("#modeSwitch button").forEach(b =>
      b.setAttribute("aria-pressed", String(b.dataset.mode === name)));
    document.getElementById("cityPanel").dataset.active = String(name === "city");
    document.getElementById("fleetPanel").dataset.active = String(name === "fleet");
    document.getElementById("insurancePanel").dataset.active = String(name === "insurance");
    if (window.location.hash !== "#" + name) window.location.hash = name;

    // Paylaşılan segment kartı tek DOM'dur; city/fleet modunda aktif panele
    // taşınır. Sigorta modunun kendi arayüzü var — kartı taşımaz.
    const card = document.getElementById("segCard");
    const hint = document.getElementById("segHint");
    if (name === "city") {
      const pane = document.querySelector('#cityPanel .tabpane[data-tab="segment"]');
      pane.append(hint, card);
    } else if (name === "fleet") {
      document.getElementById("fsegMount").append(hint, card);
      window.RR.fleet.renderPoints();
    }
    // Suç katmanı filo modunda kendiliğinden açılır (ana kullanım senaryosu);
    // kullanıcı üstten kapatabilir.
    if (name === "fleet" && !state.crime) document.getElementById("crimeToggle").click();
  }
  document.querySelectorAll("#modeSwitch button").forEach(btn =>
    btn.addEventListener("click", () => setMode(btn.dataset.mode)));

  /* --- bölge geçişi --- */
  async function setRegion(key, primary) {
    const reg = state.regions.find(r => r.key === key);
    if (!reg) return;
    state.region = key === primary ? null : key;

    // Durum temizliği: seçili segment, rota noktaları, alternatifler.
    window.RR.resetForRegion();
    state.origin = state.dest = null; state.armed = "origin";
    state.routeActive = false;
    window.RR.fleet.clearRoutes(false);
    window.RR.fleet.renderPoints();

    // Bölge yetenekleri: STGNN düğmesi + suç katmanı görünürlüğü.
    const stgnnBtn = document.querySelector('#modelSeg button[data-model="stgnn"]');
    stgnnBtn.style.display = reg.models.includes("stgnn") ? "" : "none";
    if (!reg.models.includes("stgnn") && state.model === "stgnn") {
      document.querySelector('#modelSeg button[data-model="catboost"]').click();
    }
    const crimeBtn = document.getElementById("crimeToggle");
    crimeBtn.style.display = reg.crime_layer ? "" : "none";
    if (!reg.crime_layer && state.crime) crimeBtn.click();

    // Replay penceresi bölgeden okunur (pencereler aynı olsa da).
    const start = new Date(reg.date_start + "T00:00:00Z");
    const end = new Date(reg.date_end + "T23:00:00Z");
    state.replay.startMs = start.getTime();
    state.replay.hours = Math.round((end.getTime() - state.replay.startMs) / 3600e3) + 1;
    state.replay.idx = Math.min(state.replay.idx, state.replay.hours - 1);
    slider.max = state.replay.hours - 1;
    paintTime();

    document.querySelector(".brand .sub").textContent =
      reg.name.split(",")[0].toUpperCase();
    // Bölgeye özgü yerel pmtiles varsa geç; yoksa raster zincirine dön.
    if (!(await window.RR.tryLocalBasemap(key))) window.RR.mountBasemap(0);
    window.RR.map.flyToBounds(
      [[reg.bbox.south, reg.bbox.west], [reg.bbox.north, reg.bbox.east]]
    );
    await window.RR.refreshSegments(true);
    window.RR.refreshWeather();
    if (state.mode === "city") window.RR.city.loadPriority();
    toast(`${reg.name} · ${reg.n_segments.toLocaleString("tr")} segment`);
  }
  window.addEventListener("hashchange", () => {
    const h = window.location.hash.replace("#", "");
    if (["city", "fleet", "insurance"].includes(h) && h !== state.mode) setMode(h);
  });

  /* --- başlangıç --- */
  (async function init() {
    let h;
    try { h = await jget(`${API}/health`); }
    catch (e) { toast("API'ye bağlanılamadı (make serve?)"); return; }

    const start = new Date(h.date_start + "T00:00:00Z");
    const end = new Date(h.date_end + "T23:00:00Z");
    state.replay.startMs = start.getTime();
    state.replay.hours = Math.round((end.getTime() - state.replay.startMs) / 3600e3) + 1;
    const def = new Date("2023-02-15T18:00:00Z").getTime();
    state.replay.idx = Math.min(state.replay.hours - 1,
      Math.max(0, Math.round((def - state.replay.startMs) / 3600e3)));
    slider.min = 0; slider.max = state.replay.hours - 1; slider.value = state.replay.idx;
    paintTime();

    try {
      const m = await jget(`${API}/models`);
      if (!m.models.some(x => x.key === "stgnn"))
        document.querySelector('#modelSeg button[data-model="stgnn"]').style.display = "none";
    } catch (e) { /* models yoksa yalnız catboost */ }
    if (!h.crime_layer) {
      document.getElementById("crimeToggle").style.display = "none";
    }

    // Bölge seçici: birden çok bölge yüklüyse görünür.
    try {
      const regs = await jget(`${API}/regions`);
      state.regions = regs.regions;
      const sel = document.getElementById("regionSel");
      if (regs.regions.length > 1) {
        sel.hidden = false;
        regs.regions.forEach(rg => {
          const opt = document.createElement("option");
          opt.value = rg.key;
          opt.textContent = rg.name;
          if (rg.primary) opt.selected = true;
          sel.appendChild(opt);
        });
        sel.addEventListener("change", () => setRegion(sel.value, regs.primary));
      }
    } catch (e) { /* /regions yoksa tek bölge */ }

    // Yerel PMTiles basemap dene (varsa dış tile bağımlılığı biter).
    const primarySlug = (state.regions.find(rg => rg.primary) || {}).key || "san_francisco";
    window.RR.tryLocalBasemap(primarySlug);

    const hInit = window.location.hash.replace("#", "");
    const initial = ["fleet", "insurance"].includes(hInit) ? hInit : "city";
    setMode(initial);
    await window.RR.refreshSegments();
    window.RR.refreshWeather();
    if (initial === "city") window.RR.city.loadPriority();
    toast(`${h.region} · ${h.n_segments.toLocaleString("tr")} segment yüklendi`);
  })();

  /* Hata ayıklama / test erişimi. */
  window.ROADRISK = Object.assign(window.RR, { setMode, setRegion });
})();

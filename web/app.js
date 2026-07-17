/* RoadRisk AI — önyükleme + mod yönlendirici (#city | #fleet).
   Tek motor, iki lens: Şehir Güvenliği (belediye) | Filo Operasyonları (kargo).
   Sigorta üçüncü müşteridir ve yalnız API kullanır (arayüzü yoktur). */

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
    if (window.location.hash !== "#" + name) window.location.hash = name;

    // Paylaşılan segment kartı tek DOM'dur; aktif modun paneline taşınır.
    const card = document.getElementById("segCard");
    const hint = document.getElementById("segHint");
    if (name === "city") {
      const pane = document.querySelector('#cityPanel .tabpane[data-tab="segment"]');
      pane.append(hint, card);
    } else {
      document.getElementById("fsegMount").append(hint, card);
      window.RR.fleet.renderPoints();
    }
    // Suç katmanı filo modunda kendiliğinden açılır (ana kullanım senaryosu);
    // kullanıcı üstten kapatabilir.
    if (name === "fleet" && !state.crime) document.getElementById("crimeToggle").click();
  }
  document.querySelectorAll("#modeSwitch button").forEach(btn =>
    btn.addEventListener("click", () => setMode(btn.dataset.mode)));
  window.addEventListener("hashchange", () => {
    const h = window.location.hash.replace("#", "");
    if ((h === "city" || h === "fleet") && h !== state.mode) setMode(h);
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

    const initial = window.location.hash === "#fleet" ? "fleet" : "city";
    setMode(initial);
    await window.RR.refreshSegments();
    window.RR.refreshWeather();
    if (initial === "city") window.RR.city.loadPriority();
    toast(`${h.region} · ${h.n_segments.toLocaleString("tr")} segment yüklendi`);
  })();

  /* Hata ayıklama / test erişimi. */
  window.ROADRISK = Object.assign(window.RR, { setMode });
})();

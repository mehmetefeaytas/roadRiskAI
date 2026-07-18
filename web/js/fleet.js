/* Filo Operasyonları modu: kargo profilli çok-amaçlı rota (zaman+yakıt+kaza+suç, $),
   maliyet dökümü, kalkış saati taraması. Zaman/yakıt birim fiyatları config'teki
   açık varsayımlardır; risk terimleri gerçek model/indeks skorlarından gelir. */

"use strict";

(function fleet() {
  const { API, state, bus, map, el, riskColor, isoNow, toast, jpost, reportButton } = window.RR;

  const panel = document.getElementById("fleetPanel");

  /* --- sekmeler --- */
  function setTab(name) {
    state.fleetTab = name;
    panel.querySelectorAll(".tab").forEach(t =>
      t.setAttribute("aria-selected", String(t.dataset.tab === name)));
    panel.querySelectorAll(".tabpane").forEach(p =>
      { p.dataset.active = String(p.dataset.tab === name); });
    if (name === "fsegment") mountSegmentCard();
    if (name === "batch") renderBatch();
    renderPoints();
  }
  panel.querySelectorAll(".tab").forEach(t =>
    t.addEventListener("click", () => setTab(t.dataset.tab)));

  bus.on("segment-tab", () => { if (state.mode === "fleet") setTab("fsegment"); });
  bus.on("time", () => {
    if (state.mode === "fleet" && state.routeActive) computeRoute();
  });

  /* Segment kartı tek DOM'dur (city panelinde yaşar); fleet'te buraya taşınır. */
  function mountSegmentCard() {
    const mount = document.getElementById("fsegMount");
    const card = document.getElementById("segCard");
    const hint = document.getElementById("segHint");
    mount.append(hint, card);
    document.getElementById("fsegHint").hidden = true;
  }

  /* --- kargo profili --- */
  document.querySelectorAll("#cargoSel button").forEach(btn => {
    btn.addEventListener("click", () => {
      state.persona = btn.dataset.persona;
      document.querySelectorAll("#cargoSel button").forEach(b =>
        b.setAttribute("aria-pressed", String(b === btn)));
      if (state.routeActive) computeRoute();
    });
  });

  /* --- rota noktaları --- */
  function ptLabel(p) { return p ? `${p[0].toFixed(4)}, ${p[1].toFixed(4)}` : "—"; }
  function renderPoints() {
    document.getElementById("origVal").textContent =
      state.origin ? ptLabel(state.origin) : "— (haritaya tıklayın)";
    document.getElementById("destVal").textContent = ptLabel(state.dest);
    const routeTab = state.mode === "fleet" && state.fleetTab === "route";
    document.getElementById("origVal").classList.toggle("armed", state.armed === "origin" && routeTab);
    document.getElementById("destVal").classList.toggle("armed", state.armed === "dest" && routeTab);
    const ready = !!(state.origin && state.dest);
    document.getElementById("routeGo").disabled = !ready;
    document.getElementById("departGo").disabled = !ready;
  }
  map.on("click", e => {
    const p = [e.latlng.lat, e.latlng.lng];
    if (state.mode === "fleet" && state.fleetTab === "route") {
      if (state.armed === "origin") { state.origin = p; state.armed = "dest"; }
      else { state.dest = p; state.armed = "origin"; }
      renderPoints();
    } else if (state.mode === "fleet" && state.fleetTab === "batch") {
      addBatchPoint(p);
    }
  });

  function clearRoutes(restore = true) {
    state.routeLayers.forEach(l => map.removeLayer(l));
    state.routeLayers = [];
    if (restore) { state.routeActive = false; if (state.segLayer) window.RR.refreshSegments(); }
  }
  document.getElementById("routeReset").addEventListener("click", () => {
    state.origin = state.dest = null; state.armed = "origin"; clearRoutes();
    window.RR.clearFocus();
    if (typeof clearAlts === "function") clearAlts();
    document.getElementById("tradeoff").classList.remove("show");
    document.getElementById("departChart").hidden = true;
    renderPoints();
  });
  document.getElementById("routeGo").addEventListener("click", computeRoute);

  /* --- rota hesabı (persona ile: en hızlı vs önerilen) --- */
  let lastRouteReq = null;  // son rota isteği (rapor butonu için)
  async function computeRoute() {
    if (!(state.origin && state.dest)) return;
    const routeReq = {
      origin: { lat: state.origin[0], lng: state.origin[1] },
      dest: { lat: state.dest[0], lng: state.dest[1] },
      t: isoNow(), persona: state.persona,
    };
    let res;
    try {
      res = await jpost(`${API}/route`, routeReq);
    } catch (e) { toast("Rota bulunamadı."); return; }
    lastRouteReq = routeReq;
    clearRoutes(false);
    state.routeActive = true;
    if (state.segLayer) state.segLayer.setStyle({ opacity: 0.1 });
    const rec = res.recommended || res.safest;
    const P = { pane: "routes" };
    const recCase = L.polyline(rec.coordinates, { ...P, color: "#05070C", weight: 11, opacity: .9 }).addTo(map);
    const fastCase = L.polyline(res.fastest.coordinates, { ...P, color: "#05070C", weight: 8, opacity: .9 }).addTo(map);
    const recL = L.polyline(rec.coordinates, { ...P, color: "#17A673", weight: 6, opacity: 1 }).addTo(map);
    const fastL = L.polyline(res.fastest.coordinates, { ...P, color: "#4F46E5", weight: 4, opacity: 1, dashArray: "1,7" }).addTo(map);
    state.routeLayers = [recCase, fastCase, recL, fastL];
    map.fitBounds(recL.getBounds().extend(fastL.getBounds()), { padding: [60, 60] });

    document.getElementById("fastMin").textContent = res.fastest.time_min.toFixed(1) + " dk";
    document.getElementById("recMin").textContent = rec.time_min.toFixed(1) + " dk";

    const cc = res.summary.cost_comparison;
    if (cc) {
      document.getElementById("crimeCut").textContent =
        "−" + cc.crime_reduction_pct.toFixed(1) + "% suç maruziyeti";
      const extra = cc.extra_cost_usd;
      const crashTxt = cc.crash_reduction_pct >= 0
        ? `kaza −%${cc.crash_reduction_pct.toFixed(1)}`
        : `kaza +%${Math.abs(cc.crash_reduction_pct).toFixed(1)}`;
      document.getElementById("verdictCap").textContent =
        `${crashTxt} · ek süre ${cc.extra_min.toFixed(1)} dk · ` +
        `ek maliyet ${extra >= 0 ? "+" : "−"}$${Math.abs(extra).toFixed(2)}`;
      renderCosts(res.fastest.costs, rec.costs);
    }
    document.getElementById("tradeoff").classList.add("show");
    renderRouteSegs(res.top_risky || []);

    // Rota güvenlik-maliyet raporu (idempotent — tradeoff içine tek buton).
    const tr = document.getElementById("tradeoff");
    if (!document.getElementById("routeReportBtn")) {
      const b = reportButton("route", () => lastRouteReq);
      b.id = "routeReportBtn";
      tr.appendChild(b);
    }
  }

  function renderCosts(fast, rec) {
    const tbody = document.querySelector("#costTable tbody");
    tbody.replaceChildren();
    if (!fast || !rec) return;
    const rows = [
      ["Zaman", "time_usd"], ["Yakıt", "fuel_usd"],
      ["Kaza riski", "crash_usd"], ["Suç riski", "crime_usd"],
    ];
    rows.forEach(([label, key]) => {
      const tr = el("tr");
      tr.append(el("td", null, label));
      const tdF = el("td", key === "crime_usd" ? "crime" : null, "$" + fast[key].toFixed(2));
      const tdR = el("td", key === "crime_usd" ? "crime" : null, "$" + rec[key].toFixed(2));
      tr.append(tdF, tdR);
      tbody.appendChild(tr);
    });
    const tr = el("tr", "total");
    tr.append(el("td", null, "Toplam"),
              el("td", null, "$" + fast.total_usd.toFixed(2)),
              el("td", null, "$" + rec.total_usd.toFixed(2)));
    tbody.appendChild(tr);
  }

  function renderRouteSegs(segs) {
    const box = document.getElementById("routeSegs");
    box.replaceChildren();
    segs.forEach(sg => {
      const row = el("div", "lrow");
      const chip = el("div", "chip", String(sg.risk_score));
      chip.style.background = riskColor(sg.risk_score);
      const meta = el("div", "meta");
      meta.append(el("div", "id", sg.segment_id),
                  el("div", "sub", `${sg.length_m} m · suç ${sg.crime_risk ?? 0}`));
      row.append(chip, meta);
      row.addEventListener("click", () => {
        window.RR.focusSegment(sg.segment_id, null);
        window.RR.selectSegment(sg.segment_id);
      });
      box.appendChild(row);
    });
  }

  /* --- Pareto alternatifleri --- */
  let altLayers = [];
  function clearAlts() {
    altLayers.forEach(l => map.removeLayer(l));
    altLayers = [];
    document.getElementById("altBox").hidden = true;
    document.querySelector("#altRows").replaceChildren();
  }
  document.getElementById("altGo").addEventListener("click", async () => {
    if (!(state.origin && state.dest)) return;
    const btn = document.getElementById("altGo");
    btn.disabled = true; btn.textContent = "Hesaplanıyor…";
    let res;
    try {
      res = await jpost(`${API}/route/alternatives`, {
        origin: { lat: state.origin[0], lng: state.origin[1] },
        dest: { lat: state.dest[0], lng: state.dest[1] },
        t: isoNow(), persona: state.persona,
      });
    } catch (e) { toast("Alternatifler alınamadı."); btn.disabled = false; btn.textContent = "Alternatifleri getir"; return; }
    btn.disabled = false; btn.textContent = "Alternatifleri getir";
    renderAlternatives(res);
  });

  const ALT_COLORS = ["#0E7A54", "#4F46E5", "#B45309", "#BE185D"];
  function renderAlternatives(res) {
    clearAlts();
    const box = document.getElementById("altRows");
    const letters = "ABCD";
    res.alternatives.forEach((alt, i) => {
      const color = ALT_COLORS[i % ALT_COLORS.length];
      const line = L.polyline(alt.coordinates, {
        pane: "routes", color, weight: i === res.recommended_index ? 6 : 3,
        opacity: i === res.recommended_index ? 0.95 : 0.45,
      }).addTo(map);
      altLayers.push(line);

      const row = el("div", "lrow");
      const chip = el("div", "chip", letters[i] || String(i));
      chip.style.background = color;
      const meta = el("div", "meta");
      const rec = i === res.recommended_index ? " · önerilen" : "";
      meta.append(
        el("div", "id", `${alt.time_min.toFixed(1)} dk · ops $${alt.ops_usd.toFixed(2)} · güvenlik $${alt.safety_usd.toFixed(2)}${rec}`),
        el("div", "sub", `α=${alt.alpha} · kaza ort ${alt.mean_risk.toFixed(0)} · suç ort ${alt.mean_crime_risk.toFixed(0)}`),
      );
      row.append(chip, meta);
      row.addEventListener("click", () => {
        altLayers.forEach((l, k) => l.setStyle({
          weight: k === i ? 6 : 3, opacity: k === i ? 0.95 : 0.45,
        }));
        map.fitBounds(line.getBounds(), { padding: [60, 60] });
        renderCosts(null, null);            // tabloyu bu alternatife çevir
        renderCostsSingle(alt);
      });
      box.appendChild(row);
    });
    document.getElementById("altBox").hidden = false;
    if (res.alternatives.length && altLayers.length) {
      map.fitBounds(altLayers[res.recommended_index].getBounds(), { padding: [60, 60] });
    }
  }
  function renderCostsSingle(alt) {
    // Maliyet dökümü tablosunu seçilen alternatifin kalemleriyle doldur.
    const tbody = document.querySelector("#costTable tbody");
    tbody.replaceChildren();
    if (!alt.costs) return;
    const rows = [["Zaman", "time_usd"], ["Yakıt", "fuel_usd"],
                  ["Kaza riski", "crash_usd"], ["Suç riski", "crime_usd"]];
    rows.forEach(([label, key]) => {
      const tr = el("tr");
      tr.append(el("td", null, label),
                el("td", null, "—"),
                el("td", key === "crime_usd" ? "crime" : null, "$" + alt.costs[key].toFixed(2)));
      tbody.appendChild(tr);
    });
    const tr = el("tr", "total");
    tr.append(el("td", null, "Toplam"), el("td", null, "—"),
              el("td", null, "$" + alt.costs.total_usd.toFixed(2)));
    tbody.appendChild(tr);
  }

  /* --- kalkış saati taraması --- */
  document.getElementById("departGo").addEventListener("click", async () => {
    if (!(state.origin && state.dest)) return;
    const btn = document.getElementById("departGo");
    btn.disabled = true; btn.textContent = "Taranıyor…";
    let res;
    try {
      res = await jpost(`${API}/route/departure_scan`, {
        origin: { lat: state.origin[0], lng: state.origin[1] },
        dest: { lat: state.dest[0], lng: state.dest[1] },
        start_t: isoNow(), window_h: 12, step_h: 1, persona: state.persona,
      });
    } catch (e) { toast("Tarama başarısız."); btn.disabled = false; btn.textContent = "12 saati tara"; return; }
    btn.disabled = false; btn.textContent = "12 saati tara";
    renderDepart(res);
  });

  function renderDepart(res) {
    const wrap = document.getElementById("departChart");
    const svg = document.getElementById("departSvg");
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    const pts = res.points;
    const vals = pts.map(p => p.total_cost_usd ?? p.risk_exposure);
    const W = 260, H = 120, pad = 10;
    const vmin = Math.min(...vals), vmax = Math.max(...vals);
    const x = i => pad + (i / (pts.length - 1)) * (W - 2 * pad);
    const y = v => H - 14 - ((v - vmin) / Math.max(vmax - vmin, 1e-9)) * (H - 34);
    const NS = "http://www.w3.org/2000/svg";
    const poly = document.createElementNS(NS, "polyline");
    poly.setAttribute("fill", "none");
    poly.setAttribute("stroke", "var(--accent)");
    poly.setAttribute("stroke-width", "2");
    poly.setAttribute("points", vals.map((v, i) => `${x(i)},${y(v)}`).join(" "));
    svg.appendChild(poly);
    const bestI = vals.indexOf(Math.min(...vals));
    pts.forEach((p, i) => {
      const c = document.createElementNS(NS, "circle");
      c.setAttribute("cx", x(i)); c.setAttribute("cy", y(vals[i]));
      c.setAttribute("r", i === bestI ? "5" : "2.6");
      c.setAttribute("fill", i === bestI ? "#17A673" : "var(--accent)");
      svg.appendChild(c);
      const t = document.createElementNS(NS, "text");
      t.setAttribute("x", x(i)); t.setAttribute("y", H - 2);
      t.setAttribute("text-anchor", "middle");
      t.setAttribute("font-size", "7"); t.setAttribute("fill", "#647089");
      t.setAttribute("font-family", "IBM Plex Mono, monospace");
      t.textContent = String(new Date(p.t).getUTCHours()).padStart(2, "0");
      svg.appendChild(t);
    });
    const best = res.best_departure;
    const hh = t => String(new Date(t).getUTCHours()).padStart(2, "0") + ":00";
    const slot = document.getElementById("bestSlot");
    slot.replaceChildren();
    slot.append(el("span", null, "En iyi kalkış: "));
    slot.append(el("b", null, hh(best.t) + " UTC"));
    // Sunucudan gelen insan-okunur öneri (gerçek skorlardan türetilir).
    if (res.recommendation) {
      slot.append(el("div", "note", res.recommendation));
    }

    // Doğal dil özeti — yalnız taranan gerçek değerlerden.
    const objName = res.objective === "total_cost_usd" ? "maliyet (USD)" : "risk maruziyeti";
    const val = p => p.total_cost_usd ?? p.risk_exposure;
    const worst = pts.reduce((a, b) => (val(a) >= val(b) ? a : b));
    slot.append(window.RR.narrateWidget("departure", {
      "En iyi kalkış saati (UTC saat)": new Date(best.t).getUTCHours(),
      "Taranan saat sayısı": pts.length,
      [`En düşük ${objName}`]: +val(best).toFixed(0),
      [`En yüksek ${objName}`]: +val(worst).toFixed(0),
    }));
    wrap.hidden = false;
  }

  /* --- Toplu teslimat planı (NN + 2-opt sezgiseli) --- */
  let batchDepot = null, batchStops = [], batchLayers = [];

  function pt2latlng(p) { return `${p[0].toFixed(4)}, ${p[1].toFixed(4)}`; }

  function addBatchPoint(p) {
    if (!batchDepot) batchDepot = p;
    else batchStops.push(p);
    renderBatch();
  }

  function clearBatchLayers() {
    batchLayers.forEach(l => map.removeLayer(l));
    batchLayers = [];
  }

  function renderBatch() {
    document.getElementById("batchDepotVal").textContent =
      batchDepot ? pt2latlng(batchDepot) : "— (haritaya tıklayın)";
    document.getElementById("batchCount").textContent = String(batchStops.length);
    const box = document.getElementById("batchStopRows");
    box.replaceChildren();
    batchStops.forEach((s, i) => {
      const row = el("div", "lrow");
      const chip = el("div", "chip", String(i + 1));
      chip.style.background = "#4F46E5";
      const meta = el("div", "meta");
      meta.append(el("div", "id", pt2latlng(s)));
      const rm = el("button", "action", "Sil");
      rm.style.cssText = "padding:2px 8px;font-size:11px";
      rm.addEventListener("click", () => { batchStops.splice(i, 1); renderBatch(); });
      row.append(chip, meta, rm);
      box.appendChild(row);
    });
    document.getElementById("batchGo").disabled = !(batchDepot && batchStops.length);
  }

  document.getElementById("batchReset").addEventListener("click", () => {
    batchDepot = null; batchStops = []; clearBatchLayers();
    document.getElementById("batchResult").hidden = true;
    renderBatch();
  });

  let lastBatchReq = null;  // son toplu plan isteği (rapor butonu için)
  document.getElementById("batchGo").addEventListener("click", async () => {
    if (!(batchDepot && batchStops.length)) return;
    const btn = document.getElementById("batchGo");
    btn.disabled = true; btn.textContent = "Planlanıyor…";
    const batchReq = {
      depot: { lat: batchDepot[0], lng: batchDepot[1] },
      stops: batchStops.map(s => ({ lat: s[0], lng: s[1] })),
      t: isoNow(), persona: state.persona,
    };
    let res;
    try {
      res = await jpost(`${API}/route/batch`, batchReq);
    } catch (e) {
      toast("Toplu plan başarısız — ulaşılamaz durak olabilir.");
      btn.disabled = false; btn.textContent = "Planla"; return;
    }
    btn.disabled = false; btn.textContent = "Planla";
    lastBatchReq = batchReq;
    renderBatchResult(res);
  });

  function renderBatchResult(res) {
    clearBatchLayers();
    // Bacakları çiz.
    res.legs.forEach(leg => {
      const line = L.polyline(leg.coordinates,
        { pane: "routes", color: "#17A673", weight: 5, opacity: 0.9 }).addTo(map);
      batchLayers.push(line);
    });
    // Sıralı noktalara numaralı işaret (depo = D).
    res.ordered_stops.forEach(o => {
      const label = o.stop_index < 0 ? "D" : String(o.order);
      const icon = L.divIcon({
        className: "", iconSize: [22, 22],
        html: `<div style="width:22px;height:22px;border-radius:50%;background:${o.stop_index < 0 ? "#05070C" : "#4F46E5"};color:#fff;font:700 12px/22px var(--mono,monospace);text-align:center;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.4)">${label}</div>`,
      });
      const m = L.marker([o.lat, o.lng], { icon, pane: "routes" }).addTo(map);
      batchLayers.push(m);
    });
    if (batchLayers.length) {
      const grp = L.featureGroup(batchLayers);
      map.fitBounds(grp.getBounds(), { padding: [50, 50] });
    }
    // Toplamlar.
    const t = res.total;
    const totals = document.getElementById("batchTotals");
    totals.replaceChildren();
    const line = (k, v) => {
      const r = el("div", "legrow");
      r.append(el("span", "lead", k), el("span", "t", v));
      return r;
    };
    totals.append(
      line("Durak sayısı", String(res.ordered_stops.length - 1)),
      line("Toplam mesafe", (t.distance_m / 1000).toFixed(2) + " km"),
      line("Toplam süre", t.time_min.toFixed(1) + " dk"),
      line("Operasyon $", "$" + t.ops_usd.toFixed(2)),
      line("Güvenlik $", "$" + t.safety_usd.toFixed(2)),
      line("Toplam $", "$" + t.total_usd.toFixed(2)),
    );
    // Ziyaret sırası listesi.
    const rows = document.getElementById("batchOrderRows");
    rows.replaceChildren();
    res.ordered_stops.forEach(o => {
      const row = el("div", "lrow");
      const chip = el("div", "chip", o.stop_index < 0 ? "D" : String(o.order));
      chip.style.background = o.stop_index < 0 ? "#05070C" : "#4F46E5";
      const meta = el("div", "meta");
      meta.append(el("div", "id",
        o.stop_index < 0 ? "Depo" : `Teslimat #${o.stop_index + 1}`),
        el("div", "sub", pt2latlng([o.lat, o.lng])));
      row.append(chip, meta);
      rows.appendChild(row);
    });
    // Toplu teslimat plan raporu (idempotent — batchResult içine tek buton).
    if (!document.getElementById("batchReportBtn") && lastBatchReq) {
      const b = reportButton("batch", () => lastBatchReq);
      b.id = "batchReportBtn";
      document.getElementById("batchResult").appendChild(b);
    }
    document.getElementById("batchResult").hidden = false;
  }

  window.RR.fleet = {
    setTab, computeRoute, renderPoints, clearRoutes, addBatchPoint,
  };
})();

/* Sigorta modu: adres/rota yıllık risk maruziyeti → USD prim tahmini +
   hasar doğrulama bağlamı (yer-zaman risk persentili). Maruziyet gerçek
   modelden gelir; prim katsayıları config'teki açık aktüeryal varsayımlardır
   ve UI'da öyle etiketlenir. */

"use strict";

(function insurance() {
  const { API, state, map, el, riskColor, isoNow, toast, jpost, reportButton } = window.RR;
  let lastPricingReq = null, lastClaimReq = null;  // rapor butonları için son istekler
  const panel = document.getElementById("insurancePanel");
  const TEAL = "#0D9488";  // sigorta aksanı — kaza/suç rampalarından ayrık

  let insTab = "pricing";
  let inputMode = "address";   // address | route
  let profile = "personal";
  let p1 = null, p2 = null;    // fiyatlama noktaları (adres / başlangıç+varış)
  let claimP = null;
  let insLayers = [];

  /* --- sekmeler --- */
  function setTab(name) {
    insTab = name;
    panel.querySelectorAll(".tab").forEach(t =>
      t.setAttribute("aria-selected", String(t.dataset.tab === name)));
    panel.querySelectorAll(".tabpane").forEach(p =>
      { p.dataset.active = String(p.dataset.tab === name); });
  }
  panel.querySelectorAll(".tab").forEach(t =>
    t.addEventListener("click", () => setTab(t.dataset.tab)));

  /* --- harita katmanları --- */
  function clearLayers() { insLayers.forEach(l => map.removeLayer(l)); insLayers = []; }
  function marker(p, label, color) {
    const icon = L.divIcon({
      className: "", iconSize: [22, 22],
      html: `<div style="width:22px;height:22px;border-radius:50%;background:${color};color:#fff;font:700 12px/22px var(--mono,monospace);text-align:center;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.4)">${label}</div>`,
    });
    const m = L.marker(p, { icon, pane: "routes" }).addTo(map);
    insLayers.push(m);
    return m;
  }
  function pt(p) { return `${p[0].toFixed(4)}, ${p[1].toFixed(4)}`; }

  /* --- nokta ekleme (harita/segment tıklaması buraya gelir) --- */
  function addPoint(latlng) {
    const p = [latlng.lat, latlng.lng];
    if (insTab === "claim") { claimP = p; renderClaim(); return; }
    if (inputMode === "address") { p1 = p; p2 = null; }
    else { if (!p1 || p2) { p1 = p; p2 = null; } else { p2 = p; } }
    renderPricing();
  }
  map.on("click", e => {
    if (state.mode !== "insurance") return;
    addPoint(e.latlng);
  });

  /* --- girdi türü + profil --- */
  document.querySelectorAll("#insInputMode button").forEach(b =>
    b.addEventListener("click", () => {
      inputMode = b.dataset.imode;
      document.querySelectorAll("#insInputMode button").forEach(x =>
        x.setAttribute("aria-pressed", String(x === b)));
      document.getElementById("insP2Field").hidden = inputMode !== "route";
      document.getElementById("insP1Label").textContent =
        inputMode === "route" ? "Başlangıç" : "Adres";
      p1 = p2 = null; renderPricing();
    }));
  document.querySelectorAll("#insProfile button").forEach(b =>
    b.addEventListener("click", () => {
      profile = b.dataset.profile;
      document.querySelectorAll("#insProfile button").forEach(x =>
        x.setAttribute("aria-pressed", String(x === b)));
    }));

  /* --- fiyatlama --- */
  function renderPricing() {
    document.getElementById("insP1").textContent = p1 ? pt(p1) : "— (haritaya tıklayın)";
    document.getElementById("insP2").textContent = p2 ? pt(p2) : "—";
    const ready = inputMode === "address" ? !!p1 : !!(p1 && p2);
    document.getElementById("insGo").disabled = !ready;
    clearLayers();
    if (p1) marker(p1, inputMode === "route" ? "A" : "◉", TEAL);
    if (p2) marker(p2, "B", "#0F766E");
  }
  document.getElementById("insReset").addEventListener("click", () => {
    p1 = p2 = null; clearLayers();
    document.getElementById("insResult").hidden = true;
    renderPricing();
  });
  document.getElementById("insGo").addEventListener("click", async () => {
    const body = { t: isoNow(), profile };
    if (inputMode === "address") body.address = { lat: p1[0], lng: p1[1] };
    else { body.origin = { lat: p1[0], lng: p1[1] }; body.dest = { lat: p2[0], lng: p2[1] }; }
    const btn = document.getElementById("insGo");
    btn.disabled = true; btn.textContent = "Hesaplanıyor…";
    let data;
    try { data = await jpost(`${API}/pricing/exposure`, body); }
    catch (e) { toast("Prim hesaplanamadı."); btn.disabled = false; btn.textContent = "Prim hesapla"; return; }
    btn.disabled = false; btn.textContent = "Prim hesapla";
    lastPricingReq = body;
    renderPricingResult(data);
  });

  function renderPricingResult(data) {
    const box = document.getElementById("insResult");
    box.hidden = false;
    box.replaceChildren();
    const pr = data.pricing;
    // Prim büyük gösterim (sigorta aksanı).
    const big = el("div"); big.style.cssText = "text-align:center;margin:6px 0";
    const num = el("div", null, "$" + pr.premium_usd.toLocaleString("tr", { maximumFractionDigits: 0 }));
    num.style.cssText = `font-family:var(--mono);font-size:34px;font-weight:800;color:${TEAL}`;
    big.append(num, el("div", "cap", `yıllık prim tahmini · ${pr.profile}`));
    box.append(big);
    // Döküm.
    const kv = el("div", "kv");
    const row = (k, v) => {
      const it = el("div", "item");
      it.append(el("span", null, k), el("span", "v", v));
      return it;
    };
    kv.append(
      row("Kapsam", data.resolved_from === "route" ? "rota" : data.resolved_from === "address" ? "adres" : "segmentler"),
      row("Segment sayısı", String(data.segments.length)),
      row("Ort. risk (zaman-ağ.)", data.mean_risk.toFixed(1)),
      row("Maruziyet (km)", data.total_exposure_km.toFixed(3)),
      row("Taban prim", "$" + pr.base_rate_usd.toFixed(0)),
      row("Risk yükü", "$" + pr.risk_load_usd.toFixed(2)),
      row("Profil çarpanı", "×" + pr.load_multiplier),
    );
    box.append(kv);
    box.append(el("p", "note", pr.note));
    box.append(el("p", "note",
      `Maruziyet, ${data.n_timestamps} temsili zaman (mevsim×gün×saat) üzerinde gerçek modelle skorlandı.`));

    // Doğal dil özeti — yalnız bu karttaki gerçek sayılardan.
    const prow = el("div"); prow.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center";
    prow.append(window.RR.narrateWidget("pricing", {
      "Yıllık prim tahmini (USD)": pr.premium_usd,
      "Poliçe profili": pr.profile,
      "Segment sayısı": data.segments.length,
      "Ortalama risk (zaman-ağırlıklı, 0-100)": +data.mean_risk.toFixed(1),
      "Maruziyet (km)": +data.total_exposure_km.toFixed(3),
      "Taban prim (USD)": pr.base_rate_usd,
    }));
    if (lastPricingReq) prow.append(reportButton("pricing", () => lastPricingReq));
    box.append(prow);
  }

  /* --- hasar bağlamı --- */
  function renderClaim() {
    document.getElementById("insClaimP").textContent = claimP ? pt(claimP) : "— (haritaya tıklayın)";
    document.getElementById("insClaimGo").disabled = !claimP;
    clearLayers();
    if (claimP) marker(claimP, "!", "#B45309");
  }
  document.getElementById("insClaimReset").addEventListener("click", () => {
    claimP = null; clearLayers();
    document.getElementById("insClaimResult").hidden = true;
    renderClaim();
  });
  document.getElementById("insClaimGo").addEventListener("click", async () => {
    if (!claimP) return;
    const btn = document.getElementById("insClaimGo");
    btn.disabled = true; btn.textContent = "Getiriliyor…";
    let data;
    const claimReq = { t: isoNow(), address: { lat: claimP[0], lng: claimP[1] } };
    try {
      data = await jpost(`${API}/pricing/claim`, claimReq);
    } catch (e) { toast("Bağlam alınamadı."); btn.disabled = false; btn.textContent = "Bağlamı getir"; return; }
    btn.disabled = false; btn.textContent = "Bağlamı getir";
    lastClaimReq = claimReq;
    renderClaimResult(data);
  });

  function renderClaimResult(data) {
    const box = document.getElementById("insClaimResult");
    box.hidden = false;
    box.replaceChildren();
    const big = el("div"); big.style.cssText = "text-align:center;margin:6px 0";
    const num = el("div", null, String(data.network_percentile.toFixed(0)) + ".");
    num.style.cssText = `font-family:var(--mono);font-size:34px;font-weight:800;color:${riskColor(data.risk_score)}`;
    big.append(num, el("div", "cap", "ağ persentili — bu nokta o saatte bu sırada"));
    box.append(big);
    const kv = el("div", "kv");
    const row = (k, v) => {
      const it = el("div", "item");
      it.append(el("span", null, k), el("span", "v", v));
      return it;
    };
    kv.append(
      row("Segment", data.segment_id),
      row("Risk skoru", String(data.risk_score)),
      row("Belirsizlik bandı", data.interval ? `[${data.interval[0]}–${data.interval[1]}]` : "—"),
      row("Zaman modu", data.mode === "forecast" ? "tahmin" : "replay"),
    );
    box.append(kv);
    box.append(el("p", "note", data.note));

    // Doğal dil özeti + hasar bağlamı raporu (yalnız bu karttaki gerçek sayılardan).
    const crow = el("div"); crow.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center";
    const cfacts = {
      "Risk skoru (0-100)": data.risk_score,
      "Ağ persentili": +data.network_percentile.toFixed(0),
    };
    if (data.interval) {
      cfacts["Belirsizlik bandı alt"] = data.interval[0];
      cfacts["Belirsizlik bandı üst"] = data.interval[1];
    }
    crow.append(window.RR.narrateWidget("claim", cfacts));
    if (lastClaimReq) crow.append(reportButton("claim", () => lastClaimReq));
    box.append(crow);
  }

  window.RR.insurance = { setTab, addPoint };
})();

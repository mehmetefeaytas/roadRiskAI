/* Şehir Güvenliği modu: KSI Top-20 öncelik listesi + müdahale kartları +
   backtest kanıt sekmesi. Öneriler kural tabanlıdır ve öyle etiketlenir. */

"use strict";

(function city() {
  const { API, state, bus, map, el, riskColor, isoNow, toast, jget } = window.RR;

  const panel = document.getElementById("cityPanel");

  /* --- sekmeler --- */
  function setTab(name) {
    state.cityTab = name;
    panel.querySelectorAll(".tab").forEach(t =>
      t.setAttribute("aria-selected", String(t.dataset.tab === name)));
    panel.querySelectorAll(".tabpane").forEach(p =>
      { p.dataset.active = String(p.dataset.tab === name); });
    if (name === "priority") loadPriority();
    if (name === "backtest") loadBacktest();
  }
  panel.querySelectorAll(".tab").forEach(t =>
    t.addEventListener("click", () => setTab(t.dataset.tab)));

  bus.on("segment-tab", () => { if (state.mode === "city") setTab("segment"); });
  bus.on("time", () => {
    if (state.mode === "city" && state.cityTab === "priority") loadPriority();
  });

  /* --- Öncelik listesi (KSI) --- */
  let prioBusy = false;
  async function loadPriority() {
    if (prioBusy) return;
    prioBusy = true;
    const box = document.getElementById("prioRows");
    try {
      const data = await jget(`${API}/priority?t=${encodeURIComponent(isoNow())}&n=20`);
      box.replaceChildren();
      data.items.forEach((it, i) => {
        const row = el("div", "lrow");
        row.tabIndex = 0;
        const chip = el("div", "chip", String(it.ksi_score ?? it.risk_score));
        chip.style.background = riskColor(it.ksi_score ?? it.risk_score);
        chip.title = it.ksi_score != null
          ? "KSI öncelik skoru (göreli yüzdelik)" : "Risk skoru";
        const meta = el("div", "meta");
        const idLine = el("div", "id", `#${i + 1} · ${it.segment_id}`);
        const factor = it.factors && it.factors.length ? it.factors[0].label : "—";
        const iv = it.interventions && it.interventions.length
          ? it.interventions[0].title : null;
        const band = it.interval ? ` · risk ${it.risk_score} [${it.interval[0]}–${it.interval[1]}]` : "";
        meta.append(idLine, el("div", "sub", factor + (iv ? ` → ${iv}` : "") + band));
        row.append(chip, meta);
        if (it.emerging) row.append(el("span", "pill emerging", "yeni risk"));
        row.addEventListener("click", () => {
          if (it.lat != null) {
            map.setView([it.lat, it.lng], 16);
            if (state.focusMarker) map.removeLayer(state.focusMarker);
            state.focusMarker = L.circleMarker([it.lat, it.lng], { pane: "routes",
              radius: 10, color: "#4F46E5", weight: 3, fill: false }).addTo(map);
          }
          window.RR.selectSegment(it.segment_id);
        });
        box.appendChild(row);
      });
      if (!data.items.length) box.append(el("p", "hint", "Liste boş."));
    } catch (e) {
      box.replaceChildren(el("p", "hint", "Öncelik listesi alınamadı — API çalışıyor mu?"));
    } finally { prioBusy = false; }
  }

  document.getElementById("briefBtn").addEventListener("click", () => {
    window.open(`${API}/report/weekly`, "_blank");
  });

  /* --- Müdahale kartları (segment kartının altına) --- */
  bus.on("segment-selected", (sid, exp) => {
    const mount = document.getElementById("segInterventions");
    mount.replaceChildren();
    const ivs = exp.interventions || [];  // /risk yanıtındaki kural-tabanlı öneriler
    if (!ivs.length) return;
    mount.append(el("div", "cap", "Önerilen önlemler"));
    ivs.forEach(iv => {
      const rowEl = el("div", "ivrow");
      const t = el("div", "t");
      t.append(el("span", "pill rule", "kural"), document.createTextNode(iv.title));
      rowEl.append(t, el("div", "a", iv.action));
      mount.appendChild(rowEl);
    });
    mount.append(el("p", "note",
      "Önlemler kural tabanlıdır (model çıktısı değildir); mühendislik etüdünün yerine geçmez."));
  });

  /* --- Backtest sekmesi --- */
  async function loadBacktest() {
    const box = document.getElementById("btBody");
    let data;
    try { data = await jget(`${API}/backtest/summary`); }
    catch (e) {
      box.replaceChildren(el("p", "hint",
        "Backtest raporu henüz üretilmedi. Terminalde `make backtest` çalıştırın."));
      return;
    }
    box.replaceChildren();
    const agg = data.aggregate || {};
    const m = agg.model || {}, h = agg.hotspot || {};

    const table = el("table", "btable");
    const thead = el("thead"); const trh = el("tr");
    ["Metrik", "Model", "Klasik hotspot"].forEach(x => trh.append(el("th", null, x)));
    thead.append(trh); table.append(thead);
    const tbody = el("tbody");
    const rows = [
      ["İsabet oranı", m.hit_rate_mean, h.hit_rate_mean, 2],
      ["Kaza yakalama %", m.crash_capture_pct_pooled, h.crash_capture_pct_pooled, 1],
      ["KSI yakalama %", m.ksi_capture_pct_pooled, h.ksi_capture_pct_pooled, 1],
      ["Kaldıraç (× rastgele)", m.lift_vs_random_pooled, h.lift_vs_random_pooled, 0],
    ];
    rows.forEach(([label, mv, hv, d]) => {
      const tr = el("tr");
      tr.append(el("td", null, label));
      const tdm = el("td", "model", mv != null ? Number(mv).toFixed(d) : "—");
      const tdh = el("td", "hot", hv != null ? Number(hv).toFixed(d) : "—");
      tr.append(tdm, tdh);
      tbody.appendChild(tr);
    });
    table.append(tbody);
    box.append(table);

    if (agg.model_emerging_hits_total != null) {
      const stat = el("div", "bigstat");
      stat.append(el("div", "n",
        `${agg.model_emerging_hits_total} / ${agg.model_emerging_segments_total ?? "—"}`));
      stat.append(el("div", "c",
        "kaza geçmişi OLMAYAN ama modelin Top-N'e aldığı segmentlerden ay içinde " +
        "kaza yaşayanlar (emerging). Rastgele beklenti: " +
        `${(agg.model_emerging_expected_hits_random ?? 0).toFixed(1)} — ` +
        "sayı buna yakınsa proaktiflik iddiası desteklenmez (dürüst gösterge)."));
      box.append(stat);
    }

    // Aylık kaza-yakalama çubukları (model vs hotspot).
    const months = data.months || [];
    if (months.length) {
      const wrap = el("div", "chart");
      wrap.append(el("div", "cap", "Ay ay kaza yakalama % (mor=model, gri=hotspot)"));
      const NS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(NS, "svg");
      svg.setAttribute("viewBox", "0 0 260 110");
      svg.setAttribute("preserveAspectRatio", "none");
      const W = 260, H = 100, n = months.length;
      const bw = W / n / 2.6;
      const maxV = Math.max(1, ...months.flatMap(x =>
        [x.model?.crash_capture_pct || 0, x.hotspot?.crash_capture_pct || 0]));
      months.forEach((mo, i) => {
        const x0 = (i + 0.15) * (W / n);
        const mv = (mo.model?.crash_capture_pct || 0) / maxV * H;
        const hv = (mo.hotspot?.crash_capture_pct || 0) / maxV * H;
        const r1 = document.createElementNS(NS, "rect");
        r1.setAttribute("x", x0); r1.setAttribute("y", H - mv);
        r1.setAttribute("width", bw); r1.setAttribute("height", mv);
        r1.setAttribute("fill", "#4F46E5");
        const r2 = document.createElementNS(NS, "rect");
        r2.setAttribute("x", x0 + bw + 1); r2.setAttribute("y", H - hv);
        r2.setAttribute("width", bw); r2.setAttribute("height", hv);
        r2.setAttribute("fill", "#B9C0CF");
        svg.append(r1, r2);
      });
      wrap.append(svg);
      box.append(wrap);
    }
    box.append(el("p", "note",
      "Tüm sayılar gerçek gerçekleşmelere karşı rolling-origin değerlendirmeden gelir " +
      "(reports/backtest.json). Model kaybettiği ayda kaybettiği görünür — sayılar masajlanmaz."));
  }

  window.RR.city = { setTab, loadPriority, loadBacktest };
})();

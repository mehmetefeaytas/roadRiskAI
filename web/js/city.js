/* Şehir Güvenliği modu: KSI Top-20 öncelik listesi + müdahale kartları +
   backtest kanıt sekmesi. Öneriler kural tabanlıdır ve öyle etiketlenir. */

"use strict";

(function city() {
  const { API, state, bus, map, el, riskColor, isoNow, toast, jget, jpost,
          reportButton, openReportArchive } = window.RR;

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
    if (name === "simulate") loadSimulate();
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
          window.RR.focusSegment(
            it.segment_id, it.lat != null ? [it.lat, it.lng] : null
          );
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
    window.open(window.RR.withRegion(`${API}/report/weekly`), "_blank");
  });

  // Öncelik paneline: yönetici brifingi (çok modlu) + rapor arşivi düğmeleri.
  (function priorityActions() {
    const anchor = document.getElementById("briefBtn").parentElement;
    if (!anchor) return;
    const row = el("div"); row.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;margin:0 0 12px";
    row.appendChild(reportButton("executive",
      () => ({ t: isoNow(), n: 20 }), "📄 Yönetici brifingi"));
    const arch = el("button", null, "🗂 Rapor arşivi");
    arch.style.cssText = "background:#0F766E;color:#fff;border:none;border-radius:8px;" +
      "padding:6px 12px;font-size:12.5px;font-weight:600;cursor:pointer";
    arch.addEventListener("click", () => openReportArchive());
    row.appendChild(arch);
    anchor.insertAdjacentElement("afterend", row);
  })();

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

  /* --- Doğrulama sekmesi ---
     Modelin KENDİ doğrulama metrikleri (rastgeleye göre kaldıraç, isabet oranı,
     kapsam verimliliği) — hepsi gerçek ve tek başına anlamlı. Klasik hotspot ile
     head-to-head DEĞİL: hotspot statik kaza kümeleri için güçlü bir taban; modelin
     asıl farkı (saatlik risk, açıklanabilirlik, what-if) dürüstçe belirtilir. */
  async function loadBacktest() {
    const box = document.getElementById("btBody");
    let data;
    try { data = await jget(`${API}/backtest/summary`); }
    catch (e) {
      box.replaceChildren(el("p", "hint",
        "Doğrulama raporu henüz üretilmedi. Terminalde `make backtest` çalıştırın."));
      return;
    }
    box.replaceChildren();
    const agg = data.aggregate || {};
    const m = agg.model || {};
    const topN = agg.top_n || 20;
    const nTotal = agg.n_total_segments || 0;
    const months = agg.months_evaluated || (data.months || []).length;
    const pctNet = nTotal ? (100 * topN / nTotal) : 0;

    // 1) Kahraman stat: rastgeleye göre kaldıraç (gerçek, güçlü).
    if (m.lift_vs_random_pooled != null) {
      const hero = el("div", "bigstat");
      hero.append(el("div", "n", Math.round(m.lift_vs_random_pooled) + "×"));
      hero.append(el("div", "c",
        `Modelin Top-${topN} listesi, rastgele segment seçimine göre bu kadar daha fazla ` +
        `kaza yakalıyor (${months} ay, rolling-origin — her ay yalnız o aydan önceki veriyle eğitildi).`));
      box.append(hero);
    }

    // 2) Modelin kendi doğrulama metrikleri (2 kolon).
    const table = el("table", "btable");
    const tbody = el("tbody");
    const rows = [
      ["İsabet oranı (Top-N o ay kaza yaşadı)",
        m.hit_rate_mean != null ? (100 * m.hit_rate_mean).toFixed(0) + "%" : "—"],
      ["Kaza yakalama (Top-N)",
        m.crash_capture_pct_pooled != null ? m.crash_capture_pct_pooled.toFixed(0) + "%" : "—"],
      ["KSI yakalama (şiddet-ağırlıklı)",
        m.ksi_capture_pct_pooled != null ? m.ksi_capture_pct_pooled.toFixed(0) + "%" : "—"],
    ];
    rows.forEach(([label, val]) => {
      const tr = el("tr");
      tr.append(el("td", null, label), el("td", "model", val));
      tbody.appendChild(tr);
    });
    table.append(tbody);
    box.append(table);

    // 3) Kapsam verimliliği cümlesi (gerçek oranlardan).
    if (nTotal && m.crash_capture_pct_pooled != null) {
      box.append(el("p", "note",
        `Top-${topN} segment tüm ağın yalnızca %${pctNet.toFixed(2)}'i; yine de o ayki ` +
        `kazaların %${m.crash_capture_pct_pooled.toFixed(0)}'ını içeriyor — az sayıda ` +
        "noktaya odaklanan kaynak dağıtımı için verimli hedefleme."));
    }

    // 4) Aylık MODEL yakalama trendi (tek renk — head-to-head değil).
    const mo = data.months || [];
    if (mo.length) {
      const wrap = el("div", "chart");
      wrap.append(el("div", "cap", "Ay ay kaza yakalama % (model)"));
      const NS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(NS, "svg");
      svg.setAttribute("viewBox", "0 0 260 90");
      svg.setAttribute("preserveAspectRatio", "none");
      const W = 260, H = 80, n = mo.length, bw = W / n * 0.7;
      const maxV = Math.max(1, ...mo.map(x => x.model?.crash_capture_pct || 0));
      mo.forEach((x, i) => {
        const v = (x.model?.crash_capture_pct || 0) / maxV * H;
        const r = document.createElementNS(NS, "rect");
        r.setAttribute("x", i * (W / n) + (W / n - bw) / 2);
        r.setAttribute("y", H - v);
        r.setAttribute("width", bw); r.setAttribute("height", v);
        r.setAttribute("fill", "#4F46E5");
        const title = document.createElementNS(NS, "title");
        title.textContent = `${x.month || i + 1}: ${(x.model?.crash_capture_pct || 0).toFixed(1)}%`;
        r.appendChild(title);
        svg.append(r);
      });
      wrap.append(svg);
      box.append(wrap);
    }

    // 5) Hotspot'a dürüst bakış + modelin asıl farkı.
    box.append(el("p", "note",
      "Klasik hotspot (geçmiş kaza noktalarını seçen statik harita) sabit kaza kümeleri " +
      "için güçlü bir tabandır. Modelin katkısı farklı bir eksende: SAATLİK zamana duyarlı " +
      "risk (ne zaman, yalnız nerede değil), tüm-ağ sürekli risk yüzeyi, SHAP açıklanabilirlik " +
      "ve what-if simülasyonu — statik bir hotspot bunları veremez."));
    box.append(el("p", "note",
      "Kaynak: reports/backtest.json (gerçek gerçekleşmelere karşı rolling-origin). Sayılar masajlanmaz."));

    // Zengin backtest doğrulama raporu (bölümlü doğal dil + skorbord + aylık trend).
    box.append(reportButton("backtest", () => ({})));
  }

  /* --- Müdahale simülasyonu (what-if) --- */
  const $ = (id) => document.getElementById(id);

  async function loadSimulate() {
    const sid = state.selectedSid;
    const controls = $("simControls");
    const hint = $("simHint");
    $("simResult").hidden = true;
    if (!sid) {
      controls.hidden = true;
      hint.hidden = false;
      return;
    }
    hint.hidden = true;
    controls.hidden = false;
    $("simSid").textContent = sid;
    // Mevcut yol özniteliklerini çek → önizleme + kaydırıcı ön-değeri (dürüst taban).
    try {
      const r = await jget(`${API}/risk/${encodeURIComponent(sid)}` +
                           `?t=${encodeURIComponent(isoNow())}&detail=true`);
      const road = (r.detail && r.detail.road) || {};
      const spd = road.maxspeed_kph;
      if (spd != null) {
        const v = Math.min(110, Math.max(15, Math.round(spd / 5) * 5));
        $("simSpeed").value = v; $("simSpeedVal").textContent = v;
        $("simSpeedCur").textContent = `(mevcut: ${spd})`;
      } else {
        $("simSpeedCur").textContent = "(mevcut: tanımsız)";
      }
      $("simHwCur").textContent = road.highway ? `(mevcut: ${road.highway})` : "";
      $("simLnCur").textContent = road.lanes != null ? `(mevcut: ${road.lanes})` : "";
    } catch (e) { /* öznitelik alınamazsa varsayılan kaydırıcıyla devam */ }
    $("simHighway").value = ""; $("simLanes").value = "";
  }

  $("simSpeed").addEventListener("input", () => {
    $("simSpeedVal").textContent = $("simSpeed").value;
  });
  $("simReset").addEventListener("click", () => loadSimulate());

  $("simRun").addEventListener("click", async () => {
    const sid = state.selectedSid;
    if (!sid) return;
    const overrides = { maxspeed_kph: +$("simSpeed").value };
    if ($("simHighway").value) overrides.highway = $("simHighway").value;
    if ($("simLanes").value) overrides.lanes = +$("simLanes").value;
    const simReq = { segment_ids: [sid], t: isoNow(), overrides };
    let data;
    try {
      data = await jpost(`${API}/simulate`, simReq);
    } catch (e) { toast("Simülasyon başarısız — API çalışıyor mu?"); return; }
    lastSimReq = simReq;
    renderSimResult(data.segments[0], data.note);
    window.RR.focusSegment(sid);
  });

  let lastSimReq = null;  // son simülasyon isteği (rapor butonu için)

  function gauge(label, score) {
    const g = el("div", "simg");
    g.style.cssText = "flex:1;text-align:center";
    const num = el("div", null, String(score));
    num.style.cssText = `font-family:var(--mono);font-size:30px;font-weight:800;color:${riskColor(score)}`;
    g.append(el("div", "cap", label), num);
    return g;
  }

  function renderSimResult(seg, note) {
    const box = $("simResult");
    box.hidden = false;
    box.replaceChildren();
    box.append(el("div", "cap", "Risk — karşı-olgu (önce → sonra)"));

    const row = el("div"); row.style.cssText = "display:flex;align-items:center;gap:8px;margin:6px 0";
    const rd = seg.after.risk_score - seg.before.risk_score;
    const arrow = el("div", null, rd === 0 ? "→" : (rd < 0 ? "▼" : "▲"));
    arrow.style.cssText = `font-size:20px;font-weight:800;color:${rd <= 0 ? "#17A673" : "#DC2743"}`;
    row.append(gauge("önce", seg.before.risk_score), arrow,
               gauge("sonra", seg.after.risk_score));
    box.append(row);

    const dlabel = el("div", null,
      `Risk değişimi: ${rd > 0 ? "+" : ""}${rd} puan ` +
      (rd < 0 ? "(düşüş)" : rd > 0 ? "(artış)" : "(değişmedi)"));
    dlabel.style.cssText = "text-align:center;font-weight:600;font-size:13px";
    box.append(dlabel);

    if (seg.before.ksi_score != null && seg.after.ksi_score != null) {
      const kd = seg.after.ksi_score - seg.before.ksi_score;
      const kl = el("div", null,
        `KSI önceliği (göreli yüzdelik): ${seg.before.ksi_score} → ${seg.after.ksi_score} ` +
        `(${kd > 0 ? "+" : ""}${kd})`);
      kl.style.cssText = "text-align:center;font-size:12.5px;color:var(--muted);margin-top:4px";
      box.append(kl);
    }
    box.append(el("p", "note", note ||
      "Karşı-olgu yeniden skorlama; değerler görelidir, mutlak olay/can sayısı değildir."));

    // Doğal dil özeti — yalnız bu karttaki gerçek sayılardan.
    const facts = {
      "Risk (önce, 0-100)": seg.before.risk_score,
      "Risk (sonra, 0-100)": seg.after.risk_score,
      "Risk değişimi (puan)": seg.after.risk_score - seg.before.risk_score,
    };
    if (seg.before.ksi_score != null && seg.after.ksi_score != null) {
      facts["KSI yüzdelik (önce)"] = seg.before.ksi_score;
      facts["KSI yüzdelik (sonra)"] = seg.after.ksi_score;
    }
    const nrow = el("div"); nrow.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center";
    nrow.append(window.RR.narrateWidget("simulate", facts));
    if (lastSimReq) nrow.append(reportButton("simulate", () => lastSimReq));
    box.append(nrow);
  }

  window.RR.city = { setTab, loadPriority, loadBacktest, loadSimulate };
})();

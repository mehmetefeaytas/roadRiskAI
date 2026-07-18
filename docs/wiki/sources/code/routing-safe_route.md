---
title: routing/safe_route.py — Faz 7 risk-ağırlıklı güvenli rota
category: source
tags: [routing, faz7, dijkstra, pareto, usd-maliyet, leaflet, networkx]
source: raw/code/routing-safe_route.py
date: 2026-07-18
status: active
---

# routing/safe_route.py — Faz 7 risk-ağırlıklı güvenli rota

## TL;DR

Faz 7'nin rota motoru: bir `networkx.MultiDiGraph`'in her kenarına `t` anındaki risk
skoru işlenir ve farklı ağırlıklarla Dijkstra (`nx.shortest_path`) koşulur. Üç profil:
**en hızlı** (`w_fast = travel_time`), **en güvenli**
(`w_safe = travel_time * (1 + lam * risk/100)`) ve persona verilirse **önerilen**
(genelleştirilmiş USD maliyeti `w_cost`). Ayrıca iki-amaçlı **Pareto** cephesi
(operasyon$ vs güvenlik$) ağırlıklı-toplam taramasıyla üretilir. Tüm koordinat çıktıları
Leaflet için `[lat, lng]` sırasındadır (GeoJSON değil).

## Ana sorumluluklar

- **Risk anotasyonu:** `annotate_risk` grafın her kenarına `risk_score`, `crime_risk`,
  `w_fast`, `w_safe` (persona varsa `w_cost`) alanlarını **yerinde** işler.
- **Rota hesaplama:** `compute_routes` en hızlı + en güvenli (+ persona varsa önerilen)
  rotayı bulur ve karşılaştırmalı `summary` (fastest_min, safest_min, extra_min,
  risk_reduction_pct; persona varsa `cost_comparison`) döner.
- **Pareto taraması:** `pareto_routes` `PARETO_ALPHAS = (0.25, 0.5, 1.0, 2.0, 4.0)` için
  `w = ops + α·safety` ağırlıklı Dijkstra koşar, tekil yolları toplar, domine edilenleri
  eler; `recommended_index` α=1'e en yakın yoldur.
- **Yol özeti:** `_summarize_path` düğüm yolundan koordinat listesi + mesafe/süre/risk
  metrikleri toplar (`risk_exposure = Σ risk*length`, uzunlukla ağırlıklı `mean_risk`;
  persona varsa USD döküm + `fuel_l`).

## Tasarım ve kararlar

- **Grafı kopyalamayıp yerinde değiştir:** `annotate_risk` performans için grafı
  KOPYALAMAZ; kalıcı olarak değiştirir. Bkz. [[sorunlar/annotate-risk-yerinde-degistirme]].
- **Ağırlık formülü:** `w_safe` `lambda` (varsayılan `svc.cfg.lambda_risk`) ile
  harmanlanır; `lam=0` iken en güvenli = en hızlı. `compute_routes`'a farklı `lam`
  verilirse `_set_safe_weight` tüm kenarları yeniden hesaplar.
- **Segment kimliği Faz 2 ile aynı:** kenar `segment_id(u, v, key)` doğrudan
  `RiskService.risk_by_segment(t)` sözlüğüne bağlanır; ek eşleme gerekmez.
- **Koordinat sırası `[lat, lng]`:** Leaflet `L.polyline` için hazır; GeoJSON'ın
  `[lng, lat]` konvansiyonunun TERSİ. Bkz. [[sorunlar/koordinat-lat-lng-tuzagi]].
- **Pareto ağırlıklı-toplam taraması:** cephenin yalnız DIŞBÜKEY kısmını bulur; tam
  cephe hesabı demo bütçesi dışıdır ve API yanıtında `method: "weighted_sum_scan"`
  ile açıkça beyan edilir. Bkz. [[concepts/pareto-cephesi]].
- **Eksik segment risk=0 + uyarı:** risk sözlüğünde bulunmayan kenara risk=0 atanır ve
  kaç kenarın eşleşmediği loglanır.

## Öne çıkan entity'ler

- `annotate_risk(graph, svc, t, crime, persona, risk_map)` — grafı yerinde anote eder;
  `risk_map` (API saat önbelleği) verilmezse `svc.risk_by_segment(t)` çağırır.
- `compute_routes(...)` — fastest/safest/(recommended) + summary sözlüğü ya da `None`.
- `pareto_routes(..., alphas=PARETO_ALPHAS)` — `alternatives` + `recommended_index` +
  `method` + `alphas`.
- `_blend_weight(travel_time, risk_score, lam)` — `travel_time*(1+lam*risk/100)`.
- `_summarize_path(graph, path, weight, persona)` — koordinatlar + metrikler + USD döküm.
- `_edge_coords(graph, u, v, data)` — kenar geometrisini `u→v` yönünde `[lat, lng]`
  listesine çevirir (geometri ters saklanmışsa hizalar).
- `_min_edge`, `_set_safe_weight`, `PARETO_ALPHAS`.

## Gotcha / dikkat

- **`[lat, lng]` vs GeoJSON `[lng, lat]`:** çıktı Leaflet sırasında; GeoJSON'a
  çevirirken her çifti ters çevir. `_edge_coords` içinde geometri `(lng, lat)` gelir,
  dönüşte `[[lat, lng] for lng, lat in pts]` ile terslenir.
- **osmnx `nearest_nodes` X=lng, Y=lat:** `origin/dest` `(lat, lng)` olduğundan
  `X=origin[1], Y=origin[0]` verilir; karıştırmak yanlış düğüm seçtirir.
- **`annotate_risk` kalıcı değiştirir:** aynı grafı tekrar kullanacaksan önce kopyala.
- **Yol yoksa `None`:** `nx.NetworkXNoPath` yakalanır, `compute_routes`/`pareto_routes`
  `None` döner.

## Kaynaklar

- [[sources/code/routing-safe_route]] — bu sayfanın kaynağı (`raw/code/routing-safe_route.py`).

## İlgili

- [[entities/risk-service]] · [[entities/cost-model]] · [[entities/crime-index]] · [[entities/map-match]]
- [[concepts/risk-agirlikli-kenar-maliyeti]] · [[concepts/pareto-cephesi]] · [[concepts/usd-rota-maliyeti]]
- [[sorunlar/koordinat-lat-lng-tuzagi]] · [[sorunlar/annotate-risk-yerinde-degistirme]]
- [[sources/code/models-predict]] · [[sources/code/api-main]]

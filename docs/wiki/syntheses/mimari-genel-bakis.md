---
title: Mimari Genel Bakış
category: synthesis
tags: [mimari, genel-bakis, katmanlar]
date: 2026-07-18
status: active
---

# RoadRisk AI — Mimari Genel Bakış

## Tez

RoadRisk AI, ham şehir verisini (kaza, yol, hava, suç, POI, trafik hacmi)
**segment-saat** çözünürlüğünde bir risk skoruna dönüştüren ve bu skorun üzerine
rota, sigorta ve şehir güvenliği ürünleri kuran katmanlı bir sistemdir. Tasarımın
iki taşıyıcı ilkesi vardır: **[[concepts/serving-egitim-paritesi|serving–eğitim paritesi]]**
(aynı özellik kodu her iki yolda) ve **dürüstlük** (her sayı gerçek model çıktısı,
bkz. [[syntheses/durustluk-sozlesmesi]]).

## Katmanlar (uçtan uca)

1. **Yapılandırma** — [[sources/code/config]]: tipli, çok-bölgeli config; sabitler
   koda gömülmez. Bkz. [[concepts/coklu-bolge-mimari]].
2. **Veri → Özellik** — [[sources/code/features-build_table]]: `(segment, saat)`
   panelini ve tüm öznitelikleri üretir. Bkz. [[concepts/ozellik-muhendisligi-boru-hatti]],
   [[entities/map-match]], [[entities/adjacency]].
3. **Model (eğitim)** — [[sources/code/models-baseline]]: CatBoost + izotonik
   kalibrasyon; [[sources/code/models-crime_model]]: suç katmanı.
4. **Model (serving)** — [[sources/code/models-predict]]: [[entities/risk-service|RiskService]]
   `(segment, zaman)` → 0-100 risk skoru.
5. **Değerlendirme** — [[sources/code/models-backtest]]: [[concepts/rolling-origin-backtest|walk-forward]]
   backtest, proaktif model vs reaktif hotspot.
6. **Yönlendirme** — [[sources/code/routing-safe_route]]: risk-ağırlıklı güvenli rota +
   [[concepts/pareto-cephesi|Pareto]] + [[concepts/usd-rota-maliyeti|USD maliyet]].
7. **Ürün / sunum** — [[sources/code/api-main]] (API), [[sources/code/product-narrate]]
   (anlatı), [[sources/code/product-reports]] (rapor). Bkz. [[syntheses/urun-katmani]].

## Bağlayıcı desenler

- **[[concepts/coklu-bolge-mimari]]** — 5 Kaliforniya şehri tek süreçte
  ([[decisions/coklu-bolge-tek-surec]], [[entities/region-state]]).
- **[[concepts/replay-vs-forecast]]** — geçmiş replay vs gerçek tahmin havası.
- **[[concepts/graceful-degradation]]** — opsiyonel bileşenler (STGNN, suç modeli,
  forecast) yüklenemezse çökme yok, güvenli alt seçeneğe düşülür.
- **[[concepts/serving-egitim-paritesi]]** — drift'i yapısal olarak imkânsız kılar.

## Kaynaklar
- Tüm [[index|kaynak sayfaları]] (sources/code/).

## İlgili
- [[syntheses/veri-ozellik-model-boru-hatti]] · [[syntheses/durustluk-sozlesmesi]] · [[syntheses/urun-katmani]]

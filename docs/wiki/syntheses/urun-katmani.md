---
title: Ürün Katmanı
category: synthesis
tags: [urun, rota, sigorta, sehir-guvenligi, rapor]
date: 2026-07-18
status: active
---

# Ürün Katmanı

## Tez

Segment risk skoru ([[entities/risk-service]]) tek başına bir sayıdır; onu değere
çeviren ürün katmanıdır. RoadRisk AI aynı skorun üzerine dört ürün kurar: **filo
rotalama**, **sigorta fiyatlama**, **şehir güvenliği** ve bunları anlatan **rapor +
doğal dil** katmanı. Hepsi [[sources/code/api-main|API]] üzerinden sunulur.

## Ürünler

### Filo — güvenli rota
[[sources/code/routing-safe_route]]: en hızlı vs en güvenli vs önerilen rota;
[[concepts/risk-agirlikli-kenar-maliyeti]], [[concepts/pareto-cephesi]],
[[concepts/usd-rota-maliyeti]] ([[entities/cost-model]]). Çok-duraklı:
[[entities/batch-plan]]. Endpoint'ler: `/route`, `/route/alternatives`,
`/route/departure_scan`, `/route/batch`.

### Sigorta — fiyatlama ve hasar bağlamı
Yıllık risk maruziyeti → USD prim (`/pricing/exposure`) ve hasar dosyası için
yer-zaman risk persentili (`/pricing/claim`). Prim katsayıları **VARSAYIM** olarak
config'te ([[sources/code/config]]); maruziyet **GERÇEK** modelden.

### Şehir güvenliği — öncelik ve simülasyon
`/priority` ([[entities/ksi-service|KSI]] ağırlıklı öncelik), `/hotspots`,
`/simulate` ([[concepts/karsi-olgu-simulasyon]], [[decisions/override-yalniz-yol-etkiler]]),
`/weather/alerts` (KURAL). Kanıt: [[entities/backtest-json]] /
[[concepts/proaktif-vs-reaktif]].

### Anlatı + rapor
[[sources/code/product-narrate]]: yerel LLM ([[entities/ollama-qwen]]) gerçek sayıları
Türkçe düzyazıya çevirir ([[concepts/bolumlu-anlati]]), her sayı doğrulanır
([[concepts/sayi-dogrulama-filtresi]]). [[sources/code/product-reports]]: istek-üzerine
9 tür standalone HTML rapor; sayılar [[concepts/sunucu-tarafi-yeniden-hesaplama|sunucuda yeniden hesaplanır]],
narration None ise [[concepts/deterministik-fallback|deterministik metne]] düşülür.

## Bağlayıcı ilkeler

- Tüm ürünler [[concepts/coklu-bolge-mimari|çok-bölgeli]] ve
  [[concepts/replay-vs-forecast|replay/forecast]] bilinçlidir.
- Hiçbir ürün yeni sayı üretmez — bkz. [[syntheses/durustluk-sozlesmesi]].

## Kaynaklar
- [[sources/code/api-main]] · [[sources/code/routing-safe_route]] ·
  [[sources/code/product-narrate]] · [[sources/code/product-reports]]

## İlgili
- [[syntheses/mimari-genel-bakis]] · [[syntheses/durustluk-sozlesmesi]]

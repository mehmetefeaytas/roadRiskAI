---
title: api/schemas.py — Faz 6 Pydantic v2 istek/yanıt şemaları
category: source
tags: [api, faz6, pydantic, schema, durustluk, replay-forecast, karsi-olgu]
source: raw/code/api-schemas.py
date: 2026-07-18
status: active
---

# api/schemas.py — Faz 6 Pydantic v2 istek/yanıt şemaları

## TL;DR

Faz 6'nın tüm API istek/yanıt sözleşmeleri: **Pydantic v2** `BaseModel` şemaları
(risk, rota, Pareto alternatifleri, kalkış taraması, toplu plan, fiyatlama, what-if
simülasyon, narration, rapor). Dürüstlük beyanları **docstring ve `note` alanlarına
gömülüdür**: mutlak olay/can sayısı üretilmez; birim fiyatlar **VARSAYIM**, simülasyon
skorları **GÖRELİ**, narration yalnız gerçek sayıları yeniden ifade eder. `mode` alanı
(`replay` | `forecast`) her yanıtta hangi rejimde çalışıldığını beyan eder.

## Ana sorumluluklar

- **Risk şemaları:** `RiskFactor`, `RiskResponse` (`risk_score` `Field(ge=0, le=100)`).
- **Rota şemaları:** `RouteRequest` (`lam`, `persona`), `RouteSegment`, `RouteCosts`,
  `RouteLeg`, `CostComparison`, `RouteSummary`, `RouteResponse` (fastest/safest/recommended
  + `mode`).
- **Pareto & kalkış:** `AlternativeLeg` (RouteLeg + `alpha`/`ops_usd`/`safety_usd`),
  `AlternativesResponse` (`method: weighted_sum_scan`), `DepartureScanRequest/Response`.
- **Toplu plan:** `BatchStop`, `BatchPlanRequest` (`stops` min 1 / max 500, `persona`
  zorunlu), `OrderedStop`, `BatchLeg`, `BatchTotal`, `BatchPlanResponse`
  (`method: nn_2opt`).
- **Fiyatlama:** `PricingExposureRequest/Response`, `ExposureSegment`, `PricingResult`,
  `PricingClaimRequest/Response`.
- **What-if simülasyon:** `SegmentOverride`, `SimulateRequest`, `SimScore`, `SimSegment`,
  `SimSummary`, `SimulateResponse` (`method: counterfactual_rescoring`).
- **Narration & rapor:** `NarrateRequest/Response`, `ReportRenderRequest`, `ReportListItem`,
  `HealthResponse`, `RegionInfo`/`RegionsResponse`.

## Tasarım ve kararlar

- **Dürüstlük docstring/note'a gömülü:** Mutlak sayı yok; şemalar VARSAYIM/GÖRELİ/NARRATION
  etiketlerini alan açıklamalarında taşır (aşağıya bkz.). Bu, proje dürüstlük sözleşmesinin
  API yüzeyindeki uygulamasıdır.
- **`mode: replay | forecast` her yerde:** `RouteResponse`, `WeatherResponse`,
  `DeparturePoint`, `BatchPlanResponse` vb. hangi rejimde döndüğünü beyan eder;
  varsayılan `"replay"` (geçmiş veri). Bkz. [[concepts/replay-vs-forecast]].
- **Sunucu yeniden hesaplar (istemci sayısına güvenmez):** `ReportRenderRequest.params`
  ilgili compute endpoint'inin gövdesidir; sunucu SONUCU bu girdilerle YENİDEN HESAPLAR.
  Bkz. [[sources/code/product-reports]].
- **Karşı-olgu = GÖRELİ:** `SimulateResponse.note` — risk = kalibre P(kaza) 0-100, KSI =
  göreli yüzdelik; "önlenen kaza/can sayısı" DEĞİLDİR, mutlak birime çevrilmez. Değişmeyen:
  kaza geçmişi, komşu propagasyonu. `SimScore.ksi_score` yorumu "göreli yüzdelik, mutlak
  değil". Bkz. [[concepts/karsi-olgu-simulasyon]].
- **Fiyatlama varsayımı model değil:** `PricingResult` docstring — `base_rate`/`load`
  config aktüeryal **VARSAYIM**'ıdır (model değil). Bkz. [[sources/code/models-pricing]].
- **Narration sözleşmesi:** `NarrateResponse.note` — narration yalnız gerçek model
  çıktılarını yeniden ifade eder, yeni sayı üretmez, sayısal doğrulama filtresinden geçer;
  `source` `qwen2.5:7b-instruct` (LLM) veya `deterministic` + `fallback=true` (LLM
  kapalı/erişilemez/doğrulama başarısız). Bkz. [[concepts/karsi-olgu-simulasyon]].
- **Alan doğrulama:** Skorlar `Field(ge=0, le=100)`, `LatLng` `lat∈[-90,90]`/`lng∈[-180,180]`,
  `stops`/`segment_ids` `max_length=500`, `SegmentOverride` `maxspeed_kph∈[5,130]` vb.

## Öne çıkan entity'ler

- `RouteRequest` / `RouteResponse` · `AlternativesResponse` · `DepartureScanResponse`
- `BatchPlanRequest` / `BatchPlanResponse` · `SimulateRequest` / `SimulateResponse`
- `PricingExposureResponse` / `PricingResult` / `PricingClaimResponse`
- `NarrateRequest` / `NarrateResponse` · `ReportRenderRequest` / `ReportListItem`
- `RouteCosts` (USD döküm) · `CostComparison` (en hızlı vs önerilen $) · `SegmentOverride`
  (what-if yol tasarımı değişkenleri).

## Gotcha / dikkat

- **Dürüstlük etiketleri `note`/docstring'te, koddaki değer değil:** Bu şemalar sözleşme
  taşır; gerçek hesap ilgili servis modüllerinde yapılır — `note` metnini UI'da göstermeyi
  atlamak dürüstlük beyanını düşürür.
- **`recommended`/`cost_comparison`/`total_cost_usd` yalnız persona ile:** `RouteResponse.
  recommended`, `RouteSummary.cost_comparison`, `DeparturePoint.total_cost_usd` persona
  verilmezse `None` — varlıklarını kontrol et.
- **`ksi_score` mutlak değil:** `SimScore.ksi_score` göreli yüzdelik; mutlak KSI adedi
  sanılmamalı.
- **Koordinat sırası `[lat, lng]`:** `RouteLeg.coordinates` Leaflet sırası (GeoJSON
  `[lng, lat]` değil). Bkz. [[sorunlar/koordinat-lat-lng-tuzagi]].
- **`method` alanları beyan amaçlı:** `weighted_sum_scan` (dışbükey cephe), `nn_2opt`
  (sezgisel, optimal garanti değil), `counterfactual_rescoring`, `time_weighted_grid` —
  yaklaşımın sınırını dürüstçe bildirir.

## Kaynaklar

- [[sources/code/api-schemas]] — bu sayfanın kaynağı (`raw/code/api-schemas.py`).

## İlgili

- [[sources/code/api-main]] · [[sources/code/product-reports]] · [[sources/code/models-pricing]]
- [[concepts/karsi-olgu-simulasyon]] · [[concepts/replay-vs-forecast]]

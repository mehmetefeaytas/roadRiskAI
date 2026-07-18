---
title: RoadRisk AI Vault — İçerik Kataloğu
category: synthesis
tags: [index, katalog]
date: 2026-07-18
status: active
---

# RoadRisk AI — Bilgi Vault'u İçindekiler

105 içerik sayfası · 33 kaynak modül. Her ingest sonrası güncellenir.
Sağlık durumu: [[lint-report]].

## Sentezler (syntheses/)

- [[syntheses/mimari-genel-bakis]] — sistemin uçtan uca katman haritası
- [[syntheses/veri-ozellik-model-boru-hatti]] — ham veriden risk skoruna pipeline
- [[syntheses/durustluk-sozlesmesi]] — metrik etiketleme ve uydurma-yasağı sözleşmesi
- [[syntheses/urun-katmani]] — rota, sigorta, şehir güvenliği, rapor/anlatı ürünleri

## Kaynaklar (sources/code/) — 33 modül

**Yapılandırma**
- [[sources/code/config]] — çok-bölgeli tipli yapılandırma · [[sources/code/api-schemas]] — Pydantic v2 istek/yanıt şemaları

**Veri (data/)**
- [[sources/code/data-crashes]] — CCRS kaza CSV ingestion · [[sources/code/data-crime]] — SFPD/ArcGIS suç verisi ·
  [[sources/code/data-weather]] — Open-Meteo arşiv+forecast · [[sources/code/data-exposure]] — PeMS trafik hacmi ·
  [[sources/code/data-roads]] — osmnx yol grafı · [[sources/code/data-ingest]] — Faz 1 orkestratörü ·
  [[sources/code/data-update]] — canlı artımlı güncelleme

**Özellik (features/)**
- [[sources/code/features-build_table]] — öznitelik boru hattı · [[sources/code/features-map_match]] — segment eşleme ·
  [[sources/code/features-adjacency]] — segment komşuluğu · [[sources/code/features-crime_index]] — suç yoğunluk indeksi ·
  [[sources/code/features-poi]] — POI/bağlam öznitelikleri

**Model (models/)**
- [[sources/code/models-baseline]] — CatBoost kaza riski baseline · [[sources/code/models-predict]] — RiskService skorlama ·
  [[sources/code/models-crime_model]] — suç modeli vs indeks · [[sources/code/models-backtest]] — rolling-origin backtest ·
  [[sources/code/models-ksi]] — KSI şiddet-öncelik modeli · [[sources/code/models-uncertainty]] — belirsizlik bantları ·
  [[sources/code/models-explain]] — SHAP açıklanabilirlik · [[sources/code/models-stgnn]] — STGNN eğitimi ·
  [[sources/code/models-stgnn_service]] — STGNN serving · [[sources/code/models-pricing]] — sigorta fiyatlama

**Yönlendirme (routing/)**
- [[sources/code/routing-safe_route]] — güvenli rota motoru · [[sources/code/routing-cost_model]] — USD kenar maliyeti ·
  [[sources/code/routing-batch_plan]] — toplu teslimat planı

**Ürün (product/)**
- [[sources/code/product-narrate]] — LLM doğal dil anlatı · [[sources/code/product-reports]] — istek-üzerine rapor motoru ·
  [[sources/code/product-report]] — haftalık brifing · [[sources/code/product-priority]] — Top-N önceliklendirme ·
  [[sources/code/product-interventions]] — kural tabanlı önlem eşlemesi

**API (api/)**
- [[sources/code/api-main]] — FastAPI çoklu-bölge servis katmanı

## Entity'ler (entities/)

- [[entities/risk-service]] · [[entities/ksi-service]] · [[entities/crime-index]] ·
  [[entities/crime-model-service]] · [[entities/stgnn-service]] · [[entities/risk-calibrator]] ·
  [[entities/uncertainty-bands]] · [[entities/catboost]] · [[entities/region-state]] ·
  [[entities/config-nesnesi]] · [[entities/settings-env]] · [[entities/map-match]] ·
  [[entities/adjacency]] · [[entities/cost-model]] · [[entities/ollama-qwen]] ·
  [[entities/batch-plan]] · [[entities/model-artefaktlari]] · [[entities/backtest-json]] ·
  [[entities/shap-aciklayici]] · [[entities/pricing-servisi]] · [[entities/road-graph]] ·
  [[entities/persona]]

## Kavramlar (concepts/)

- [[concepts/serving-egitim-paritesi]] · [[concepts/sizinti-guvenligi]] ·
  [[concepts/negatif-ornekleme]] · [[concepts/izotonik-kalibrasyon]] ·
  [[concepts/mekansal-capraz-dogrulama]] · [[concepts/zamansal-holdout]] ·
  [[concepts/rolling-origin-backtest]] · [[concepts/top-n-yakalama]] ·
  [[concepts/proaktif-vs-reaktif]] · [[concepts/emerging-risk]] ·
  [[concepts/risk-agirlikli-kenar-maliyeti]] · [[concepts/pareto-cephesi]] ·
  [[concepts/replay-vs-forecast]] · [[concepts/sunucu-tarafi-yeniden-hesaplama]] ·
  [[concepts/sayi-dogrulama-filtresi]] · [[concepts/deterministik-fallback]] ·
  [[concepts/bolumlu-anlati]] · [[concepts/suc-indeksi]] · [[concepts/belirsizlik-bandi]] ·
  [[concepts/karsi-olgu-simulasyon]] · [[concepts/coklu-bolge-mimari]] ·
  [[concepts/ozellik-muhendisligi-boru-hatti]] · [[concepts/usd-rota-maliyeti]] ·
  [[concepts/graceful-degradation]]

## Kararlar (decisions/)

- [[decisions/pr-auc-birincil-metrik]] · [[decisions/sinif-agirligi-vs-adasyn]] ·
  [[decisions/latlon-cv-grubu-feature-degil]] · [[decisions/negatif-ornekleme-random-varsayilan]] ·
  [[decisions/suc-modeli-ortogonal]] · [[decisions/backtest-ground-truth-matched-crashes]] ·
  [[decisions/narration-sayi-uretmez]] · [[decisions/narration-varsayilan-kapali]] ·
  [[decisions/coklu-bolge-tek-surec]] · [[decisions/orjson-gzip-performans]] ·
  [[decisions/suc-katmani-indeks-varsayilan]] · [[decisions/config-settings-gizli-ayrimi]] ·
  [[decisions/override-yalniz-yol-etkiler]] · [[decisions/visibility-dusuruldu]]

## Sorunlar (sorunlar/)

- [[sorunlar/nearest-segment-lineer-tarama]] · [[sorunlar/feature-frame-cogaltma]] ·
  [[sorunlar/deep-merge-liste-ezme]] · [[sorunlar/num-ok-yanlis-pozitif]] ·
  [[sorunlar/negatif-ornekleme-eksik-doldurma]] · [[sorunlar/koordinat-lat-lng-tuzagi]] ·
  [[sorunlar/private-api-kirilganligi]] · [[sorunlar/qwen-stokastik-kalite]] ·
  [[sorunlar/annotate-risk-yerinde-degistirme]] · [[sorunlar/modul-global-durum-worker]]

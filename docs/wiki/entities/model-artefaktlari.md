---
title: Model artefaktları
category: entity
tags: [artefakt, model-dosyalari, cbm, json, bolge]
date: 2026-07-18
status: active
---

# Model artefaktları

## Nedir
Eğitim süreçlerinin ürettiği ve serving'in yüklediği eğitilmiş model dosyalarıdır. Kaza tarafı: `catboost_risk.cbm` (model), `calibrator.json` (kalibratör), `feature_meta.json` (öznitelik listesi/sırası/kategorikler), `uncertainty.json` (belirsizlik bantları). Suç tarafı: `crime_catboost.cbm` ve `crime_model_meta.json`.

## Neden önemli
`feature_meta.json` içindeki öznitelik listesi, serving'in eğitim sırasıyla birebir aynı kolonları aynı sırada kurmasını sağlar (serving-eğitim paritesi). Artefaktlar bölge başına ayrı dizinlerde tutulur (`models/<slug>/`), böylece çoklu-bölge tek süreç aynı diskten farklı bölge modellerini yükler.

## Anahtar noktalar
- San Francisco → `models/`, diğer bölgeler → `models/<slug>` (`resolve_models_dir`).
- Eğitim `ROADRISK_MODELS_DIR` env değişkeniyle yönlendirilebilir (bölge swap SF'yi ezmez).
- `feature_meta.features` POI/exposure gibi opsiyonel öznitelikleri de belirler (geri uyumluluk).

## Geçtiği kaynaklar
- [[sources/code/models-baseline]]
- [[sources/code/models-predict]]

## İlgili
- [[entities/risk-calibrator]]
- [[entities/uncertainty-bands]]
- [[decisions/config-settings-gizli-ayrimi]]

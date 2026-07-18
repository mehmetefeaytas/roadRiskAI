---
title: CatBoost
category: entity
tags: [kutuphane, gradient-boosting, kategorik, model-cekirdegi]
date: 2026-07-18
status: active
---

# CatBoost

## Nedir
CatBoost, harici bir gradient boosting kütüphanesidir (`CatBoostClassifier`, `Pool`). RoadRisk AI'da hem kaza risk modelinin hem de suç tahmin modelinin çekirdeğini oluşturur. Kategorik öznitelikleri (`highway`, `weather_code`, `lit`) one-hot açmadan doğrudan destekler.

## Neden önemli
Kategorik destek, yol tipi gibi doğal kategorik değişkenlerin kayıpsız modellenmesini sağlar. Bu, ADASYN gibi sentetik-örnekleme yöntemlerinin kategorik veriyle uyumsuzluğu nedeniyle dengesizliğin `auto_class_weights="Balanced"` ile ele alınmasını gerektirir.

## Anahtar noktalar
- `Pool(x, y, cat_features=...)` ile kategorik indeksler modele bildirilir.
- Değerlendirme metriği `PRAUC`, kayıp `Logloss`; hiperparametreler `ModelConfig`'ten gelir.
- Eğitilmiş model `catboost_risk.cbm` / `crime_catboost.cbm` olarak kaydedilir.

## Geçtiği kaynaklar
- [[sources/code/models-baseline]]
- [[sources/code/models-crime_model]]
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/izotonik-kalibrasyon]]
- [[decisions/sinif-agirligi-vs-adasyn]]

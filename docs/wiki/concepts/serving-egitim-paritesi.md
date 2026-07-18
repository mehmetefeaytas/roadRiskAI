---
title: Serving-eğitim paritesi
category: concept
tags: [feature-engineering, serving, drift, mimari]
date: 2026-07-18
status: active
---

# Serving-eğitim paritesi

## Tanım
Serving-eğitim paritesi, bir modelin eğitim aşamasında ürettiği özelliklerle canlı skorlama (serving) aşamasında ürettiği özelliklerin birebir aynı kodla üretilmesi ilkesidir. İki yol ayrı kodlarla yazıldığında araya "özellik sürüklenmesi" (feature drift) girer; RoadRisk bu riski yapısal olarak ortadan kaldırır.

## RoadRisk'te nasıl kullanılıyor
Hem eğitim tablosu (`build_model_table`) hem de canlı skorlama (`RiskService._feature_frame`) aynı `build_table._add_*` fonksiyon zincirini (temporal/weather/road/historical/neighbor/interactions/context) çağırır. Kolon sırası eğitim sırasında `feature_meta.json`'a kaydedilir ve serving'de `prepare_x(df, features)` ile birebir aynı sırada yeniden kurulur. POI/exposure yalnız modelin gerçekten kullandığı öznitelikler varsa (`meta["features"]` üzerinden) yüklenir.

## Anahtar noktalar
- Tek özellik kod yolu → drift yapısal olarak imkânsız.
- `prepare_x` kategorikleri (highway/weather_code/lit) string'e, bool'ları int'e çevirir; eğitim ve serving'de aynı dönüşüm.
- Kolon sırası artefakt meta verisinden gelir; eğitimle birebir hizalanır.

## Kaynaklar
- [[sources/code/models-predict]]
- [[sources/code/features-build_table]]

## İlgili
- [[entities/risk-service]]
- [[sorunlar/private-api-kirilganligi]]

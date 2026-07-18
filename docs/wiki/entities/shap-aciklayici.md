---
title: SHAP Açıklayıcı
category: entity
tags: [xai, shap, aciklanabilirlik, explain]
date: 2026-07-18
status: active
---

# SHAP Açıklayıcı (explain)

## Nedir
`models/explain.py` içindeki, bir `(segment, zaman)` risk skorunu o tahmine en çok
katkı yapan özniteliklere ayrıştıran açıklanabilirlik (XAI) katmanı. SHAP değerleri
CatBoost'un NATIVE yöntemiyle (`get_feature_importance(..., type="ShapValues")`)
hesaplanır; `shap` kütüphanesi kategorik özniteliklerle (highway, weather_code)
sorun çıkardığı için kullanılmaz.

## Neden önemli
Risk skoruna "neden" sorusunun cevabıdır: segment kartındaki faktör çubukları,
öncelik listesindeki baskın faktör ve kural tabanlı önlem önerileri hep buradan
beslenir. Tüm açıklamalar GERÇEK SHAP değerlerinden gelir — hiçbir katkı/yön elle
gömülü değildir.

## Anahtar noktalar
- `explain` / `explain_batch` — tek segment veya toplu (tek `Pool`) açıklama; API
  demo bölgesini toplu ön-hesaplar.
- `_factors_from_shap` — en büyük |shap| olan `top_k` özniteliği seçer;
  `contribution_pct` bu top_k içinde 100'e normalize edilir; `direction` SHAP
  işaretinden (pozitif → riski artırıcı).
- `FEATURE_LABELS` + `_FORMATTERS` — özniteliği insan-okunur Türkçe etiket ve
  değer-ifadesine çevirir; test her modele bunların varlığını zorlar.

## Geçtiği kaynaklar
- [[sources/code/models-explain]] — modülün kendisi
- [[sources/code/product-priority]] — Top-N'de faktör + önlem için tüketir
- [[sources/code/models-predict]] — girdi çerçevesini ([[entities/risk-service]]) sağlar

## İlgili
- [[entities/risk-service]] · [[entities/catboost]] · [[sources/code/product-interventions]] ·
  [[concepts/karsi-olgu-simulasyon]]

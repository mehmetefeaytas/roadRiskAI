---
title: Özellik mühendisliği boru hattı
category: concept
tags: [feature-engineering, pipeline, build_table, panel]
date: 2026-07-18
status: active
---

# Özellik mühendisliği boru hattı

## Tanım
Özellik mühendisliği boru hattı, `(segment_id, saat)` anahtarlı bir temel çerçeveye sıralı `_add_*` merge fonksiyonlarıyla öznitelik katmanları ekleyerek nihai (segment, saat) panelini üreten zincirdir. Her adım bağımsız ve test edilebilir; sıra tekrarlanabilir.

## RoadRisk'te nasıl kullanılıyor
`build_model_table` pozitif + negatif satırları birleştirdikten sonra sırayla çağırır: `_add_temporal` (saat/gün/karanlık/tatil + döngüsel kodlama), `_add_weather` (arşiv hava, visibility düşürülür), `_add_road` (geometri/tip/şerit/hız/sinüzite), `_add_historical` (çoklu-pencere sızıntısız kaza sayımı), `_add_neighbor_history` (komşu propagasyonu), `_add_interactions` (ıslak+hızlı, karanlık+yağış), `_add_context` (POI + PeMS exposure). Aynı zincir serving ve backtest'te birebir yeniden kullanılır (parite). Komşuluk için `adjacency` matrisi kullanılır (tek-t hızlı yolu: seyrek matvec).

## Anahtar noktalar
- Adımlar sıralı merge; her `_add_*` bir öznitelik ailesi ekler.
- Aynı zincir eğitim/serving/backtest'te ortak (drift yok).
- Karıştırma deterministiktir (`random_seed`).

## Kaynaklar
- [[sources/code/features-build_table]]

## İlgili
- [[concepts/serving-egitim-paritesi]]
- [[concepts/sizinti-guvenligi]]
- [[entities/adjacency]]

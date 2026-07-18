---
title: backtest.json
category: entity
tags: [backtest, artefakt, rapor, gercek-metrik, rolling-origin]
date: 2026-07-18
status: active
---

# backtest.json

## Nedir
`reports/backtest.json` (yanında insan-okur `backtest.md`), rolling-origin backtest motorunun çıktı artefaktıdır. Yöntem meta bilgisi, ay-ay sonuçlar (model vs klasik hotspot Top-N yakalama, KSI, lift, örtüşme, emerging) ve havuzlanmış agregat kıyası içerir. Tüm sayılar GERÇEK eğitilmiş modelden gelir.

## Neden önemli
"Proaktif model, reaktif hotspot analizini geçiyor mu?" sorusunun kanıt dosyasıdır. Metrik uydurulmaz; model kaybederse kaybettiği ve nedeni raporlanır. `api-main` `/backtest/summary` bu JSON'u sunar ve rapor motoru yönetici brifingine gömer.

## Anahtar noktalar
- Bölge başına konumlanır: birincil → `reports/`, diğer → `reports/<slug>/`.
- Ground truth `matched_crashes.parquet` ay-içi gerçek kazalardan ölçülür (model_table değil).
- Payda `segments.parquet` toplam segment sayısıdır — rastgele-seçim kıyası dürüst olsun diye.

## Geçtiği kaynaklar
- [[sources/code/models-backtest]]
- [[sources/code/api-main]]

## İlgili
- [[concepts/rolling-origin-backtest]]
- [[concepts/proaktif-vs-reaktif]]

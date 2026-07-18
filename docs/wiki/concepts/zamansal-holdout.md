---
title: Zamansal holdout
category: concept
tags: [holdout, zaman, degerlendirme, leakage]
date: 2026-07-18
status: active
---

# Zamansal holdout

## Tanım
Zamansal holdout, veriyi bir kesim tarihinden bölerek öncesini eğitime, sonrasını teste ayıran değerlendirme yöntemidir. Zaman serisi doğasına saygı gösterir: model yalnız geçmişle eğitilir, gelecekte test edilir; gelecek verisi eğitime sızmaz.

## RoadRisk'te nasıl kullanılıyor
Kaza modelinde `temporal_split`, `cfg.model.temporal_holdout_date` (varsayılan 2023-07-01) kesimini kullanır: `timestamp_utc < cutoff` eğitim, `>= cutoff` test. Suç modelinde eğitim `< TRAIN_CUTOFF` (2023-01-01), test `[TRAIN_CUTOFF, TEST_END)` = H1 2023. Bu holdout aynı zamanda belirsizlik bantlarının ampirik kapsamını ölçmek için dokunulmamış test dilimini sağlar.

## Anahtar noktalar
- Kesim tarihi config'ten gelir; kod sabiti değildir (kaza modeli).
- Test dilimi eğitime hiç girmez; dürüst gelecek-performans göstergesi.
- Mekânsal CV ile birlikte kullanılır (biri coğrafi, biri zamansal ayrık).

## Kaynaklar
- [[sources/code/models-baseline]]
- [[sources/code/models-crime_model]]

## İlgili
- [[concepts/sizinti-guvenligi]]
- [[concepts/rolling-origin-backtest]]

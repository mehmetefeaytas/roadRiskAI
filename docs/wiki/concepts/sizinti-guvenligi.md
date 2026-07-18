---
title: Sızıntı güvenliği (leakage safety)
category: concept
tags: [leakage, feature-engineering, zaman, dürüstlük]
date: 2026-07-18
status: active
---

# Sızıntı güvenliği (leakage safety)

## Tanım
Sızıntı güvenliği, bir satırın hedefini tahmin ederken yalnızca o satırın zaman damgasından KESİNLİKLE önce oluşan bilginin kullanılmasıdır. Gelecekteki ya da aynı andaki olayların özelliklere karışması modeli gerçekte olduğundan iyi gösterir; RoadRisk tüm tarihsel öznitelikleri yarı-açık `[t-w, t)` penceresiyle üretir.

## RoadRisk'te nasıl kullanılıyor
Tarihsel kaza sayaçları (`_add_historical`, `_hist_counts`) `np.searchsorted(times, t, side="left")` ile t'den kesinlikle önceki kazaları sayar; komşu-kaza propagasyonu da aynı kuralı izler. Suç modelinde `hist_crime_*` ve `neigh_crime_30d` aynı `side="left"` deseniyle hesaplanır (`incident_dt_utc < t`). Backtest'te skorlama çerçevesine yalnız `crash_dt_utc < M başlangıcı` kazaları verilir.

## Anahtar noktalar
- `side="left"` → t anındaki olay asla sayılmaz.
- Çoklu pencere (7/30/90/365 gün) aynı sızıntısız yöntemle üretilir.
- Kural testle doğrulanır (`tests/test_crime_model.py`, features eşitlik testi).

## Kaynaklar
- [[sources/code/features-build_table]]
- [[sources/code/models-crime_model]]
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/zamansal-holdout]]
- [[concepts/ozellik-muhendisligi-boru-hatti]]

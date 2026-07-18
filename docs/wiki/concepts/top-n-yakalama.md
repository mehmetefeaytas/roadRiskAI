---
title: Top-N yakalama
category: concept
tags: [top-n, metrik, backtest, lift]
date: 2026-07-18
status: active
---

# Top-N yakalama

## Tanım
Top-N yakalama, sınırlı sayıda (N) segmentlik bir müdahale listesiyle belirli bir dönemdeki kazaların ne kadarının "yakalandığını" ölçen operasyonel bir metriktir. Belediye kaynağı kısıtlıdır; "en riskli N segmente odaklanırsam olayların yüzde kaçını kapsarım?" sorusunu yanıtlar.

## RoadRisk'te nasıl kullanılıyor
`_evaluate_topn` bir Top-N listesini ay-içi gerçek kazalara karşı değerlendirir: `hit_rate` (Top-N'de ≥1 kaza alan segment oranı), `crash_capture_pct` (ay kazalarının yakalanan payı), `ksi_capture_pct` (şiddet-ağırlıklı pay) ve `lift_vs_random` (yakalama payı / (N/toplam segment) — rastgele N seçime göre kaç kat iyi). Havuzlanmış (pooled) kıyas toplam sayımlardan hesaplanır. Backtest ve `/priority`/`/hotspots` endpoint'leri varsayılan N=20 kullanır. [GERÇEK/GÖRELİ: sayılar gerçek kazalardan; lift göreli bir oran.]

## Anahtar noktalar
- `lift_vs_random` rastgele seçim taban çizgisine kıyas verir.
- `ksi_capture_pct` şiddet ağırlıklarıyla (fatal=10/injury=5/pdo=1) ağırlıklandırılır.
- N kullanıcı-ayarlıdır (endpoint 1–100).

## Kaynaklar
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/rolling-origin-backtest]]

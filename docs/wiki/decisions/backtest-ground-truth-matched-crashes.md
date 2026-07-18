---
title: "Backtest ground truth: matched_crashes"
category: decision
tags: [backtest, degerlendirme, negatif-ornekleme]
date: 2026-07-18
status: active
---

# Backtest ground truth: matched_crashes

## Karar
Backtest'te gerçek referans (ground truth) `model_table` değil `matched_crashes`'tir; yakalama oranının paydası `segments.parquet` toplam segment sayısıdır.

## Gerekçe (neden)
`model_table` negatif-örneklenmiştir; gerçekleşen kazaların gerçek dağılımını temsil etmez ve gerçekleşme ölçümünü çarpıtır. Değerlendirmede ham eşlenmiş kazaları (matched_crashes) referans almak, payda olarak tüm segment havuzunu kullanmak rastgele kıyasın (baseline) dürüst kalmasını sağlar.

## Sonuç / ödünleşim
Yakalama oranları eğitim tablosundan bağımsız, gerçek olaylara dayalı hesaplanır; eğitim ve değerlendirme veri yolları ayrıldığı için boru hattı biraz daha karmaşıktır.

## Kaynaklar
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/rolling-origin-backtest]]
- [[concepts/negatif-ornekleme]]

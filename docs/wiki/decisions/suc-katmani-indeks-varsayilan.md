---
title: "Suç katmanı varsayılanı indeks"
category: decision
tags: [suc-indeksi, servis, graceful-degradation, etik]
date: 2026-07-18
status: active
---

# Suç katmanı varsayılanı indeks

## Karar
Serviste varsayılan suç katmanı İNDEKS'tir; model tabanlı suç katmanı yalnızca `crime.serve_model=true` ile opsiyonel olarak devreye girer ve model yüklenemezse otomatik olarak indekse düşer.

## Gerekçe (neden)
İndeks kural-tabanlı ve deterministiktir; basitliği ve tekrarlanabilirliği sağlar. Ayrıca suç verilerinde raporlama yanlılığı (reporting bias) bulunduğundan, model çıktısını varsayılan yapmak etik açıdan temkinsizdir. Modelin yüklenememesi durumunda indekse düşmek (graceful degradation) servisin her koşulda çalışmasını garanti eder.

## Sonuç / ödünleşim
Güvenli, deterministik ve etik olarak temkinli varsayılan; modelin sunabileceği ek ayrım gücü yalnızca bilinçli tercihle etkinleşir. İki kod yolunun (indeks + model) bakımı sürdürülür.

## Kaynaklar
- [[sources/code/models-crime_model]]
- [[sources/code/api-main]]

## İlgili
- [[entities/crime-index]]
- [[entities/crime-model-service]]
- [[concepts/graceful-degradation]]

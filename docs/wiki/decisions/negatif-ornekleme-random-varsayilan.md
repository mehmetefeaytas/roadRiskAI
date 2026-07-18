---
title: "Negatif örnekleme varsayılanı random"
category: decision
tags: [negatif-ornekleme, egitim-verisi, backtest]
date: 2026-07-18
status: active
---

# Negatif örnekleme varsayılanı random

## Karar
Negatif örnek tasarımının varsayılanı `random`'dur; segment_matched (eşlenmiş) tasarım varsayılan değildir.

## Gerekçe (neden)
Eşlenmiş tasarım, negatifleri pozitiflere benzer segmentlerden seçerek modeli ince ayrımlar öğrenmeye zorlar; ancak backtest'te tüm-şehir sıralamasında klasik hotspot (tarihsel kaza sayımı) temeline kaybettiği görüldü. Random negatifler modele tüm ağ genelinde ayırt edici sıralama öğretir ve proaktif risk tahmininde daha güçlü çıkar.

## Sonuç / ödünleşim
Random tasarım genel sıralamada üstün; eşlenmiş tasarımın sağladığı yerel ince ayrım kaybolabilir. Tasarım yapılandırılabilir kalır, böylece araştırma amaçlı eşlenmiş varyant yeniden denenebilir.

## Kaynaklar
- [[sources/code/features-build_table]]
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/negatif-ornekleme]]
- [[concepts/proaktif-vs-reaktif]]

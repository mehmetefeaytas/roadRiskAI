---
title: Rolling-origin backtest
category: concept
tags: [backtest, walk-forward, degerlendirme, dürüstlük]
date: 2026-07-18
status: active
---

# Rolling-origin backtest

## Tanım
Rolling-origin (walk-forward) backtest, her değerlendirme dönemi için yalnız o dönemin başlangıcından önceki veriyle model eğitip dönem içindeki gerçek sonuçlarla test eden bir yöntemdir. Tek statik split yerine zaman ilerledikçe kayan bir "başlangıç noktası" kullanır; gerçek konuşlanma akışını taklit eder.

## RoadRisk'te nasıl kullanılıyor
`run_backtest` her ay `M` için `timestamp_utc < M başlangıcı` satırlarıyla hafif bir CatBoost (300 iterasyon, Optuna kapalı) eğitir; ayın temsilî zamanlarında (hafta içi + hafta sonu × 4 saat profili) tüm segmentleri skorlar. Tarihsel özniteliklere yalnız ay öncesi kazalar verilir (sızıntısız). Ground truth model tablosundan DEĞİL, `matched_crashes.parquet` ay-içi gerçek kazalarından ölçülür. Varsayılan pencere 12 aydır (2022-07 … 2023-06). [GERÇEK: eğitilmiş modelden; DÜRÜSTLÜK: model kaybederse kaybettiği yazılır.]

## Anahtar noktalar
- Her ay bağımsız eğitilir → gelecek bilgisi asla sızmaz.
- Payda: `segments.parquet` TOPLAM segment sayısı (rastgele kıyas dürüst olsun diye).
- Metrikler model vs klasik hotspot olarak yan yana raporlanır.

## Kaynaklar
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/proaktif-vs-reaktif]]
- [[concepts/top-n-yakalama]]
- [[entities/backtest-json]]

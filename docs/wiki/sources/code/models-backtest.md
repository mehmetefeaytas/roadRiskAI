---
title: models/backtest.py — WP6 Rolling-Origin Backtest
category: source
tags: [backtest, rolling-origin, top-n, proaktif, degerlendirme]
source: raw/code/models-backtest.py
date: 2026-07-18
status: active
---

# models/backtest.py — WP6 Proaktif vs Reaktif Backtest

## TL;DR
WP6 backtest: proaktif CatBoost modelini reaktif hotspot yaklaşımına karşı rolling-origin (walk-forward) yöntemiyle kıyaslar. Her ay M yalnız M öncesindeki veriyle eğitilir ve ay-içi GERÇEK kazalar (matched_crashes) üzerinden Top-N (varsayılan 20) ile değerlendirilir. Dürüstlük mutlaktır: model kaybederse yazılır ve kök neden tartışılır.

## Ana sorumluluklar
- **`run_backtest`:** Rolling-origin döngüsünü yürütür, aylık sonuçları toplar, JSON + MD çıktıları üretir.
- **`_hotspot_topn`:** Reaktif temel; son ~3 yılın kaza sayımına göre Top-N segment.
- **`_model_topn`:** Proaktif model skoruna göre Top-N segment.
- **`_evaluate_topn`:** hit_rate, crash_capture_pct, ksi_capture_pct, lift_vs_random metriklerini hesaplar.
- **`_emerging_analysis`:** Son 365 günde sıfır kazalı olmasına rağmen isabet alan (yükselen risk) segmentleri bulur.
- **`_aggregate`:** Aylar arası pooled toplama.
- **`_conclusion_lines`:** Veriden dürüst bir verdict (sonuç) metni üretir.

## Tasarım ve kararlar
- **Ground truth = matched_crashes:** Değerlendirme, negatif-örneklemeli `model_table` yerine gerçek eşlenmiş kazalarla yapılır (model_table değerlendirmeyi bozardı). Bkz. [[decisions/backtest-ground-truth-matched-crashes]].
- **Payda = `segments.parquet` toplamı:** Yakalama yüzdeleri tüm şehir toplamına göre normalize edilir.
- **Hafif aylık modeller:** Her ay 300 iterasyonla, Optuna kapalı eğitilir (hız).
- **Doğrudan `build_table._add_*` skorlaması:** Aylık modeller `RiskService` yerine doğrudan `build_table` özellik fonksiyonlarıyla skorlanır (şema paritesi). Bkz. [[concepts/sizinti-guvenligi]].
- **Negatif örnekleme random varsayılan:** Bkz. [[decisions/negatif-ornekleme-random-varsayilan]], [[concepts/negatif-ornekleme]].

## Öne çıkan entity'ler
- [[entities/catboost]] — proaktif model çekirdeği.
- [[entities/backtest-json]] — `reports/backtest.json` çıktısı (yanında `backtest.md`).
- [[entities/map-match]] — kaza-segment eşleme.

## Gotcha / dikkat
- **Model tüm-şehir sıralamasında hotspot'a yapısal olarak kaybeder:** Negatif örnekleme "hangi segment" sinyalini çıkardığından, model şehir geneli sıralamada reaktif hotspot'a yapısal dezavantajla girer. Bu dürüstçe raporlanır.
- **Emerging (yükselen) iddia eşiği:** Bir segmentin "yükselen risk" sayılması için hits >= 3 ve beklentinin > 2 katı isabet gerekir.
- **Proaktif vs reaktif kavramı:** Bkz. [[concepts/proaktif-vs-reaktif]], [[concepts/emerging-risk]].

## Kaynaklar
- Kaynak kod: `raw/code/models-backtest.py` → `src/roadrisk/models/backtest.py`

## İlgili
- [[concepts/rolling-origin-backtest]]
- [[concepts/top-n-yakalama]]
- [[concepts/proaktif-vs-reaktif]]
- [[concepts/emerging-risk]]
- [[concepts/sizinti-guvenligi]]
- [[concepts/negatif-ornekleme]]
- [[sources/code/features-build_table]]
- [[sources/code/models-baseline]]

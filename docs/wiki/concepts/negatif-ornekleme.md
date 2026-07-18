---
title: Negatif örnekleme (case-control)
category: concept
tags: [ornekleme, case-control, class-imbalance, tasarim]
date: 2026-07-18
status: active
---

# Negatif örnekleme (case-control)

## Tanım
Nadir-olay modellemesinde pozitifler (kazalı segment-saatler) az, olası negatifler (kazasız segment-saatler) devasadır. Negatif örnekleme, negatifleri tüm uzaydan örnekleyerek eğitilebilir bir case-control tablosu kurar. Örnekleme deseni modelin ne öğrendiğini doğrudan belirler.

## RoadRisk'te nasıl kullanılıyor
`_sample_negatives` iki tasarım sunar (`cfg.neg_sampling`): `random` (v2 varsayılanı) negatifi TÜM ağ segmentlerinden ve rastgele saatten çeker → model segmentler-arası risk sıralamasını öğrenir (harita/hotspot/öncelik/backtest bunun üzerine kurulu). `segment_matched` her negatif için rastgele bir pozitifin segment ve günün-saatini alır → "hangi segment" sinyalini bilinçli nötrler, yalnız koşullu ("bu segment ne zaman riskli?") analiz için uygundur. Suç modeli bilinçle `segment_matched` kullanır. Oran her iki tasarımda `neg_pos_ratio` (varsayılan 5.0). [SİMÜLE: negatifler örneklenmiş satırlardır.]

## Anahtar noktalar
- Çakışan (segment, timestamp) yeniden örneklenir; pozitif-negatif çakışması engellenir.
- `random` tasarım için `all_segment_ids` zorunludur.
- Örnekleme deterministiktir (`random_seed`).

## Kaynaklar
- [[sources/code/features-build_table]]
- [[sources/code/models-crime_model]]

## İlgili
- [[decisions/negatif-ornekleme-random-varsayilan]]
- [[concepts/proaktif-vs-reaktif]]

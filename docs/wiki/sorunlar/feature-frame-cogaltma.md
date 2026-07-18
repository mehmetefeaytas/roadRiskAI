---
title: _feature_frame ve score_timeline — Özellik Kurulumu Çoğaltma
category: issue
tags: [parite, serving, teknik-borc, predict]
date: 2026-07-18
status: active
---

# _feature_frame ve score_timeline — Özellik Kurulumu Çoğaltma

## Belirti / risk
Özellik boru hattı iki ayrı yerde elle tekrarlanır; biri güncellenip diğeri unutulursa serving/eğitim paritesi sessizce bozulur.

## Kök neden
`predict.py` içinde hem `_feature_frame` hem `score_timeline`, aynı `build_table._add_temporal/_add_weather/_add_road/_add_historical/_add_neighbor_history/_add_interactions` + `_add_context` zincirini bağımsız olarak kurar. Tek kaynak yok. Ek olarak `overrides` (what-if) yalnız `_feature_frame`'de uygulanır; `score_timeline` override desteklemez.

## Etkilenen yerler
- `models/predict.py` → `_feature_frame`, `score_timeline`

## Öneri / durum
Özellik kurulumunu tek özel yardımcıya çıkarıp her iki yolun ona delege etmesi. Açık.

## Kaynaklar
- [[sources/code/models-predict]]

## İlgili
- [[concepts/serving-egitim-paritesi]]
- [[sorunlar/private-api-kirilganligi]]

---
title: Private API Bağımlılığı — Serving Sessizce Kırılır
category: issue
tags: [serving, parite, teknik-borc, private-api]
date: 2026-07-18
status: active
---

# Private API Bağımlılığı — Serving Sessizce Kırılır

## Belirti / risk
Serving/backtest kodu eğitim modüllerinin özel (`_` önekli) fonksiyonlarına doğrudan bağımlı; bu imzalar değişirse serving eğitimle paritesini sessizce yitirir veya patlar.

## Kök neden
`predict.py` ve `backtest.py`, özellik kurulumu için `build_table._add_temporal/_add_weather/_add_road/_add_historical/_add_neighbor_history/_add_interactions`, `poi._add_poi`, `exposure._add_exposure` gibi private fonksiyonları çağırır. Bu bilinçli bir parite kararıdır (aynı kod → aynı özellik), ama private API'ler kararlılık sözleşmesi vermez; bir imza/dönüş değişikliği testlerle yakalanmazsa serving çıktısı bozulur.

## Etkilenen yerler
- `models/predict.py` → `_feature_frame`, `_add_context`
- `models/backtest.py` → aynı `_add_*` çağrıları

## Öneri / durum
Paylaşılan özellik kurulumunu kararlı bir public arayüzün arkasına almak. Parite testleri şart. Açık.

## Kaynaklar
- [[sources/code/models-predict]]
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/serving-egitim-paritesi]]
- [[sorunlar/feature-frame-cogaltma]]

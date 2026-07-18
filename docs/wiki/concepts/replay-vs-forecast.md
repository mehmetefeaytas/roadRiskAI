---
title: Replay vs forecast
category: concept
tags: [serving, zaman, forecast, önbellek, dürüstlük]
date: 2026-07-18
status: active
---

# Replay vs forecast

## Tanım
İstek zamanı veri penceresinin içindeyse yanıt bir "replay"dir: geçmiş koşulun değişmez yeniden oynatımı, önbelleklenebilir. İstek geleceğe (şimdi..+48s) düşerse yanıt bir "forecast"tur: gerçek Open-Meteo tahmin havasıyla skorlama, önbelleklenemez. Bu ayrım UI rozetlerine ve HTTP önbellek başlıklarına beslenir.

## RoadRisk'te nasıl kullanılıyor
`_resolve_time` istek zamanını bölge veri penceresine göre çözer: `ts <= hi` → `replay`; veri penceresi ile bugün arası (kayıt yok) → pencere sonu, `replay`; gelecek → `min(ts, now+48s)`, `forecast`. `_cache_headers` replay için `Cache-Control: public, max-age=86400`, forecast için `no-store` verir. Forecast havası çekilemezse arşive düşülür ve eksik saat NaN kalır (uydurma yok). Skorlama tarafında `RiskService._wx` aynı arşiv/forecast birleşimini kurar.

## Anahtar noktalar
- Replay değişmez → tarayıcı bir gün önbellekler; forecast asla önbelleklenmez.
- `mode` alanı her ilgili yanıtta taşınır (dürüstlük rozeti).
- Forecast alınamazsa arşive dürüstçe düşülür.

## Kaynaklar
- [[sources/code/api-main]]
- [[sources/code/models-predict]]

## İlgili
- [[concepts/graceful-degradation]]
- [[entities/region-state]]

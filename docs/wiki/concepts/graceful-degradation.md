---
title: Graceful degradation
category: concept
tags: [dayaniklilik, fallback, serving, dürüstlük]
date: 2026-07-18
status: active
---

# Graceful degradation

## Tanım
Graceful degradation, opsiyonel bir bileşen yüklenemez ya da erişilemez olduğunda sistemin çökmek yerine daha basit ama dürüst bir davranışa düşmesidir. Kritik omurga (CatBoost risk skoru) her zaman çalışır; ek katmanlar birer iyileştirmedir ve yoklukları uydurma ile doldurulmaz.

## RoadRisk'te nasıl kullanılıyor
`_load_region` STGNN yüklenemezse yalnız CatBoost'la devam eder (`try/except`, log). Suç modeli (`serve_model: true`) yüklenemezse indekse düşülür; suç katmanı hiç yoksa `crime=None`. Forecast havası çekilemezse arşive düşülür, eksik saat NaN kalır. Narration LLM'i kapalı/hatalı/doğrulama-red ise deterministik metne düşülür. Belirsizlik bantları yoksa `risk_lo`/`risk_hi` eklenmez, skor yine döner. Bölge yüklenemezse atlanır (ama birincil bölge zorunludur).

## Anahtar noktalar
- Omurga her zaman ayakta; ekler opsiyonel.
- Her düşüş loglanır; sessiz veri uydurma yok.
- Eksik veri NaN kalır, sahte değer üretilmez.

## Kaynaklar
- [[sources/code/api-main]]
- [[sources/code/models-predict]]

## İlgili
- [[entities/stgnn-service]]
- [[entities/crime-model-service]]
- [[concepts/replay-vs-forecast]]

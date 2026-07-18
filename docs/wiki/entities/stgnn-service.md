---
title: STGNNService
category: entity
tags: [servis, grafik-sinir-agi, stgnn, opsiyonel, skorlama]
date: 2026-07-18
status: active
---

# STGNNService

## Nedir
`models/stgnn_service.py` içindeki `STGNNService`, uzay-zamansal grafik sinir ağı (STGNN) tabanlı bir skorlama servisidir. Segment grafı üzerinde mekânsal yayılım + zamansal dinamik ile risk skorları üretir. `api-main` içinde `RegionState.stgnn` olarak taşınır ve `/segments?model=stgnn` isteklerinde CatBoost'a alternatif olarak sunulur.

## Neden önemli
STGNN opsiyonel bir modeldir; yüklenemezse (`STGNNService.load` hata verirse) sistem sessizce yalnızca CatBoost ile çalışmaya devam eder. Bu graceful degradation, ağ modeli olmayan bölgelerin de sorunsuz servis verebilmesini sağlar.

## Anahtar noktalar
- Kapsamı `scope` alanıyla beyan edilir: tüm ağ (`full`) veya merkez koridor (`district`).
- `/models` endpoint'i yalnız yüklüyse STGNN'i seçenek olarak listeler.
- Yükleme başarısız olursa `stgnn=None`; harita CatBoost'a düşer.

## Geçtiği kaynaklar
- [[sources/code/api-main]]

## İlgili
- [[entities/risk-service]]
- [[concepts/graceful-degradation]]

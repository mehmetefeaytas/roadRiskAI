---
title: CrimeModelService
category: entity
tags: [suc, catboost, tahmin-modeli, servis, opsiyonel]
date: 2026-07-18
status: active
---

# CrimeModelService

## Nedir
`crime_model.py` içindeki `CrimeModelService`, suç katmanının OPSİYONEL model modudur. Eğitilmiş bir CatBoost suç tahmin modelini (`crime_catboost.cbm`) yükler ve `(segment, t)` için o saatteki tüm-segment tahminlerinin yüzdelik sırasını (0–100, göreli) döndürür. `CrimeIndex` ile birebir aynı arayüzü (`risk`, `risk_by_segment`, `meta`) uygular.

## Neden önemli
Aynı arayüz sayesinde API/rota kodu suç kaynağının indeks mi model mi olduğunu bilmeden çalışır. Yalnızca `cfg.crime.serve_model: true` iken lifespan bunu seçer; artefakt yoksa veya yükleme başarısızsa sessizce `CrimeIndex`'e düşülür (graceful degradation).

## Anahtar noktalar
- `load` artefakt yoksa `None` döner; `api-main` bu durumda indekse geçer.
- `meta.method = "catboost_model"` ile kaynağın model olduğu dürüstçe beyan edilir.
- Skor gerçek modelden gelir ama ölçek indeksle aynıdır (yüzdelik).

## Geçtiği kaynaklar
- [[sources/code/models-crime_model]]

## İlgili
- [[entities/crime-index]]
- [[concepts/graceful-degradation]]
- [[decisions/suc-katmani-indeks-varsayilan]]

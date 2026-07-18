---
title: Belirsizlik bandı
category: concept
tags: [belirsizlik, kapsam, GERÇEK, kalibrasyon]
date: 2026-07-18
status: active
---

# Belirsizlik bandı

## Tanım
Belirsizlik bandı, her risk skoruna bir alt-üst aralık (`risk_lo`/`risk_hi`) ekleyerek "skor ne kadar kesin?" sorusuna yanıt verir. Bandın kalitesi ampirik kapsamla (coverage) ölçülür: gerçek sonuçların yüzde kaçı band içinde kalıyor?

## RoadRisk'te nasıl kullanılıyor
Eğitimde bantlar (`fit_uncertainty`) EĞİTİME GİRMEMİŞ zamansal test dilimi ikiye bölünerek üretilir: ilk yarıdan bantlar fit edilir, ikinci (dokunulmamış) yarıda ampirik kapsam DÜRÜSTÇE ölçülür (`empirical_coverage`, hedef ~0.90). Bantlar `uncertainty.json`'a yazılır. Serving'de `RiskService.score`, bantlar mevcutsa `risk_lo`/`risk_hi` kolonlarını ekler; `/segments?include=interval` ve `/risk/{id}` bunları yanıta koyar. [GERÇEK: kapsam dokunulmamış holdout'ta ölçülür.]

## Anahtar noktalar
- Kapsam dokunulmamış dilimde ölçülür (fit ve ölçüm dilimleri ayrı).
- `refit_uncertainty` tam retrain olmadan bantları yeniden fit edebilir.
- Aralık 0–100 risk ölçeğindedir, kalibre skorla aynı eksen.

## Kaynaklar
- [[sources/code/models-baseline]]
- [[sources/code/models-predict]]

## İlgili
- [[entities/uncertainty-bands]]
- [[concepts/izotonik-kalibrasyon]]

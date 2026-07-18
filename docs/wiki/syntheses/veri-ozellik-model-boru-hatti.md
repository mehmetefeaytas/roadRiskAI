---
title: Veri → Özellik → Model Boru Hattı
category: synthesis
tags: [pipeline, ozellik, model, egitim]
date: 2026-07-18
status: active
---

# Veri → Özellik → Model Boru Hattı

## Tez

Ham kaza/yol/hava/suç/hacim verisi, sızıntısız bir öznitelik boru hattından geçip
CatBoost modeline, oradan kalibre edilmiş 0-100 risk skoruna dönüşür. Boru hattının
her adımı iki dürüstlük kısıtına tabidir: **[[concepts/sizinti-guvenligi|sızıntı güvenliği]]**
(yalnız `t`'den önceki bilgi) ve **[[concepts/serving-egitim-paritesi|serving–eğitim paritesi]]**.

## Akış

1. **Segmentleme + eşleme** — [[entities/map-match]] yol ağını segmentlere böler,
   kazaları segmentlere eşler, kararlı `segment_id` üretir.
2. **Panel + örnekleme** — [[sources/code/features-build_table]]: kazalı segment-saatler
   pozitif; kazasızlardan [[concepts/negatif-ornekleme|negatif örnekleme]] ile negatif
   (varsayılan `random`, bkz. [[decisions/negatif-ornekleme-random-varsayilan]]).
3. **Öznitelikler** — sıralı `_add_*` zinciri: zamansal, hava, yol, tarihsel kaza,
   komşu kaza ([[entities/adjacency]]), etkileşim, bağlam (POI + exposure). Bkz.
   [[concepts/ozellik-muhendisligi-boru-hatti]]. Not: [[decisions/visibility-dusuruldu|visibility düşürüldü]].
4. **Eğitim** — [[sources/code/models-baseline]]: CatBoost ([[entities/catboost]]) +
   [[concepts/izotonik-kalibrasyon|izotonik kalibrasyon]] → [[entities/risk-calibrator]].
   Doğrulama: [[concepts/mekansal-capraz-dogrulama]] + [[concepts/zamansal-holdout]].
   Metrik: [[decisions/pr-auc-birincil-metrik|PR-AUC birincil]]; dengesizlik:
   [[decisions/sinif-agirligi-vs-adasyn]].
5. **Belirsizlik** — [[entities/uncertainty-bands]], dokunulmamış holdout'ta ampirik
   kapsam ([[concepts/belirsizlik-bandi]]).
6. **Serving** — [[sources/code/models-predict]] / [[entities/risk-service]]: eğitimdeki
   `_add_*` fonksiyonlarını yeniden kullanır → drift yok. Artefaktlar:
   [[entities/model-artefaktlari]].

## Suç katmanı (paralel, ortogonal)

[[sources/code/models-crime_model]] ayrı bir hattır: kaza/hava GİRMEZ
([[decisions/suc-modeli-ortogonal]]); [[entities/crime-index]] (varsayılan) vs
[[entities/crime-model-service|model]] karşılaştırması. Bkz. [[concepts/suc-indeksi]].

## Kırılganlıklar

- [[sorunlar/private-api-kirilganligi]] · [[sorunlar/feature-frame-cogaltma]] ·
  [[sorunlar/negatif-ornekleme-eksik-doldurma]]

## Kaynaklar
- [[sources/code/features-build_table]] · [[sources/code/models-baseline]] ·
  [[sources/code/models-predict]] · [[sources/code/models-crime_model]]

## İlgili
- [[syntheses/mimari-genel-bakis]] · [[syntheses/durustluk-sozlesmesi]]

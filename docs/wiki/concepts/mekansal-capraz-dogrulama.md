---
title: Mekânsal çapraz doğrulama
category: concept
tags: [cross-validation, mekansal, leakage, degerlendirme]
date: 2026-07-18
status: active
---

# Mekânsal çapraz doğrulama

## Tanım
Coğrafi olarak birbirine yakın segmentler benzer risk taşır; rastgele k-fold bu komşuları hem eğitime hem teste koyarak modeli olduğundan iyi gösterir (mekânsal sızıntı). Mekânsal çapraz doğrulama, test fold'unu coğrafi olarak eğitimden ayrık tutarak genelleme gücünü dürüst ölçer.

## RoadRisk'te nasıl kullanılıyor
`spatial_groups` segment merkezlerini (`seg_lat`, `seg_lon`) KMeans ile mekânsal kümelere böler; `spatial_cv` bu kümeleri grup olarak `GroupKFold`'a verir, böylece bir kümenin tüm segmentleri ya eğitimde ya testtedir. Her fold PR-AUC ile değerlendirilir; ortalama ve std raporlanır. Optuna hiperparametre araması da aynı mekânsal grupları kullanır. Ham lat/lon YALNIZCA bölme grubu olarak kullanılır, öznitelik değildir.

## Anahtar noktalar
- KMeans kümeleri → coğrafi ayrık fold; komşu-segment sızıntısı önlenir.
- Küme sayısı `cfg.model.cv_folds` (varsayılan 5).
- `seg_lat`/`seg_lon` model özniteliği olarak HARİÇ tutulur.

## Kaynaklar
- [[sources/code/models-baseline]]

## İlgili
- [[concepts/sizinti-guvenligi]]
- [[decisions/latlon-cv-grubu-feature-degil]]

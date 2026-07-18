---
title: RiskService
category: entity
tags: [servis, skorlama, catboost, serving, predict]
date: 2026-07-18
status: active
---

# RiskService

## Nedir
`models/predict.py` içindeki `RiskService` dataclass'ı, RoadRisk AI'ın paylaşımlı skorlama servisidir: bir `(segment, zaman)` çiftini alıp 0–100 arası risk skoru döndürür. Eğitilmiş CatBoost modelini, izotonik kalibratörü ve gerekli tabloları (segmentler, eşleşmiş kazalar, opsiyonel POI/exposure, belirsizlik bantları, komşuluk CSR) bellekte bir kez yükler (`load`).

## Neden önemli
API katmanı, rota motoru ve XAI açıklama üretimi hep bu tek servisi tüketir; böylece risk skoru üretimi tek noktadan gelir. Öznitelik çerçevesi eğitimle birebir aynı `build_table._add_*` fonksiyonlarıyla kurulur — serving ile eğitim arasında sürüklenme (drift) olmaz.

## Anahtar noktalar
- `score`, `score_all`, `score_timeline`, `risk_by_segment`, `feature_row` metotlarını sunar.
- Belirsizlik bantları yüklüyse çıktıya `risk_lo`/`risk_hi` eklenir.
- `overrides` ile karşı-olgu (what-if) skorlaması: yalnız yol özniteliği değişir, tarihsel/komşu sinyaller etkilenmez (dürüst davranış).
- `models_dir` parametresiyle bölge başına artefakt yükler (çoklu-bölge API).

## Geçtiği kaynaklar
- [[sources/code/models-predict]]

## İlgili
- [[entities/risk-calibrator]]
- [[entities/catboost]]
- [[concepts/serving-egitim-paritesi]]
- [[concepts/belirsizlik-bandi]]
- [[concepts/karsi-olgu-simulasyon]]

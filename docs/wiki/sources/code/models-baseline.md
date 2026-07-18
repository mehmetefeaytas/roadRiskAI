---
title: models/baseline.py — Faz 3 Baseline Risk Modeli
category: source
tags: [model, catboost, kalibrasyon, capraz-dogrulama, egitim]
source: raw/code/models-baseline.py
date: 2026-07-18
status: active
---

# models/baseline.py — Faz 3 Baseline CatBoost Risk Modeli

## TL;DR
CCRS kaza verisiyle bir CatBoost sınıflandırıcı eğitir, izotonik kalibrasyonla çıktısını 0-100 aralığında bir risk skoruna çevirir ve nadir-olay metrikleriyle değerlendirir. Sızıntısız mekânsal (KMeans + GroupKFold) ve zamansal (tarih holdout) çapraz doğrulama, opsiyonel Optuna hiperparametre araması ve MLflow izleme içerir.

## Ana sorumluluklar
- **Eğitim + değerlendirme:** `train_and_evaluate` ile CatBoost eğitir; PR-AUC (birincil), lift, ROC-AUC, Brier, eşikli F1 metrikleriyle raporlar.
- **Kalibrasyon:** Ham olasılığı izotonik regresyonla düzeltir ve 0-100 risk skoruna eşler.
- **Belirsizlik yeniden fit'i:** `refit_uncertainty` ile belirsizlik bantlarını dokunulmamış holdout üzerinde ölçer.
- **Model yükleme:** `load_trained`, `ROADRISK_MODELS_DIR` üzerinden çoklu-bölge artefakt yüklemesini destekler.
- **CV yardımcıları:** `spatial_cv` (mekânsal), `temporal_split` (zamansal) sızıntısız bölmeler üretir.

## Tasarım ve kararlar
- **PR-AUC birincil metrik:** Kaza nadir olay olduğundan PR-AUC seçilir. Bkz. [[decisions/pr-auc-birincil-metrik]].
- **Sınıf-ağırlığı (ADASYN değil):** CatBoost'un kategorik özellikleriyle ADASYN uyumsuz olduğundan dengesizlik sınıf ağırlığıyla ele alınır. Bkz. [[decisions/sinif-agirligi-vs-adasyn]].
- **lat/lon feature değil, yalnız CV grubu:** Koordinatlar özellik olarak modele girmez; yalnızca mekânsal CV gruplaması için kullanılır. Bkz. [[decisions/latlon-cv-grubu-feature-degil]].
- **Sızıntı korumaları:** `crash_count`, `ksi_weighted` gibi hedefe sızan sütunlar özellik kümesinden dışlanır. Bkz. [[concepts/sizinti-guvenligi]].
- **Belirsizlik dokunulmamış holdout'ta:** Belirsizlik bantları eğitimde görülmeyen veride ölçülür. Bkz. [[concepts/belirsizlik-bandi]].
- **Serving-eğitim paritesi:** Aynı özellik üretimi hem eğitimde hem servingde kullanılır. Bkz. [[concepts/serving-egitim-paritesi]].

## Öne çıkan entity'ler
- [[entities/risk-calibrator]] — `RiskCalibrator`; izotonik regresyon + 0-100 `risk_score` dönüşümü + `to_json`/`from_json` serileştirme.
- [[entities/catboost]] — sınıflandırıcı çekirdek.
- [[entities/uncertainty-bands]] — belirsizlik bantları.
- [[entities/model-artefaktlari]] — üretilen çıktı dosyaları.
- [[entities/config-nesnesi]] — yapılandırma nesnesi.

## Gotcha / dikkat
- Bağımlılıklar: CatBoost, sklearn (`IsotonicRegression`, `KMeans`, `GroupKFold`), opsiyonel `optuna` ve `mlflow`.
- Belirsizlik ölçümü mutlaka dokunulmamış holdout üzerinde yapılmalı; eğitim verisinde ölçülürse yanıltıcı olur.
- Sızıntı riski taşıyan sütunların dışlanması manuel bir sözleşmeye dayanır; yeni sütun eklenirken gözden kaçabilir.

## Artefaktlar
- `catboost_risk.cbm` — eğitilmiş model
- `calibrator.json` — kalibratör
- `feature_meta.json` — özellik meta bilgisi
- `uncertainty.json` — belirsizlik parametreleri
- `reports/baseline_metrics.md` — metrik raporu

## Kaynaklar
- Kaynak kod: `raw/code/models-baseline.py` → `src/roadrisk/models/baseline.py`

## İlgili
- [[concepts/mekansal-capraz-dogrulama]]
- [[concepts/zamansal-holdout]]
- [[concepts/sizinti-guvenligi]]
- [[concepts/belirsizlik-bandi]]
- [[concepts/izotonik-kalibrasyon]]
- [[concepts/serving-egitim-paritesi]]
- [[sources/code/features-build_table]]
- [[sources/code/models-predict]]

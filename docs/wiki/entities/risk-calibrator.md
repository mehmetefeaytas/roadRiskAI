---
title: RiskCalibrator
category: entity
tags: [kalibrasyon, izotonik, risk-skoru, serilestirme]
date: 2026-07-18
status: active
---

# RiskCalibrator

## Nedir
`baseline.py` içindeki `RiskCalibrator`, CatBoost'un ham olasılık çıktısını izotonik regresyonla (sklearn `IsotonicRegression`) düzelten ve ardından 0–100 arası `risk_score`'a eşleyen sınıftır (`100 * kalibre_P(kaza)`). `calibrate`, `risk_score`, `to_json`, `from_json`, `fit` metotlarını sunar.

## Neden önemli
Ham gradient boosting olasılıkları nadir-olay verisinde iyi kalibre olmayabilir; izotonik kalibrasyon çıktıyı gerçek gözlem frekansına hizalar. `to_json`/`from_json`, kalibratörü eşik noktalarından (`X_thresholds_`, `y_thresholds_`) yeniden fit ederek disk üzerinde taşınabilir kılar — serving'de eğitimdeki eşleme aynen yüklenir.

## Anahtar noktalar
- `IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1)` ile monoton, sınırlı eşleme.
- `risk_score` çıktısı `np.clip(round(...), 0, 100)` ile tam sayı 0–100 aralığında.
- Artefaktı `calibrator.json`; `RiskService` yüklerken bundan yeniden kurulur.

## Geçtiği kaynaklar
- [[sources/code/models-baseline]]

## İlgili
- [[concepts/izotonik-kalibrasyon]]
- [[entities/risk-service]]

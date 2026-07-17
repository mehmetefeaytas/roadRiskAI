# Faz 3 — CatBoost Baseline Metrikleri

- Bölge: San Francisco, California | Aralık: 2021-01-01–2023-06-30
- Dengesizlik yöntemi: `balanced`
- Zamansal holdout: 2023-01-01 ve sonrası test

## Zamansal holdout (test) metrikleri

| Metrik | Değer |
|---|---|
| PR-AUC (birincil) | 0.2207 |
| PR-AUC / taban oran (lift) | 1.32× |
| ROC-AUC | 0.5890 |
| Partial ROC-AUC (FPR≤0.2) | 0.5327 |
| Brier skoru | 0.2257 |
| Taban pozitif oranı | 0.1666 |
| En iyi eşik (F1) | 0.479 (F1=0.310) |
| Belirsizlik bandı kapsamı (hedef ~0.90) | 0.889 |
| Confusion @eşik | TP=477 FP=1770 FN=355 TN=2391 |

## Mekânsal çapraz doğrulama (KMeans kümeli GroupKFold)

- PR-AUC: 0.2128 ± 0.0187

## Kalibrasyon eğrisi (test, HAM model olasılıkları)

| Ort. tahmin | Gözlem frekansı | n |
|---|---|---|
| 0.195 | 0.400 | 5 |
| 0.271 | 0.122 | 164 |
| 0.360 | 0.102 | 845 |
| 0.456 | 0.159 | 2380 |
| 0.533 | 0.206 | 1458 |
| 0.638 | 0.315 | 111 |
| 0.740 | 0.360 | 25 |
| 0.826 | 0.400 | 5 |

## Optuna en iyi hiperparametreler

- `depth` = 6
- `learning_rate` = 0.03507173583792677
- `l2_leaf_reg` = 9.118618713143888
- `iterations` = 300
- `bagging_temperature` = 0.692389268391235

## Öznitelik önemi (top 12)

| Öznitelik | Önem |
|---|---|
| day_of_year | 6.81 |
| hist_crash_count | 6.49 |
| est_hourly_volume | 5.51 |
| neigh_crash_count | 5.38 |
| hour_cos | 5.34 |
| wind_speed_10m | 4.90 |
| dow_sin | 4.53 |
| day_of_week | 4.50 |
| dow_cos | 3.99 |
| weather_code | 3.85 |
| temperature_2m | 3.74 |
| hour | 3.52 |

## Dürüstlük notları
- Metrikler gerçek CCRS verisiyle eğitilmiş gerçek modelden gelir.
- Nadir olay: PR-AUC taban orana göre okunmalı (lift daha anlamlı).
- Mekânsal CV, komşu segment sızıntısını önlemek için coğrafi ayrık test kullanır.
- Yeni feature'lar (çoklu tarihsel pencere, komşu propagasyon, döngüsel zaman) sızıntı-güvenlidir (t'den kesinlikle önce).
- `visibility` ERA5 arşivinde bulunmadığından model dışıdır.

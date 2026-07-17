# Faz 3 — CatBoost Baseline Metrikleri

- Bölge: San Francisco, California | Aralık: 2021-01-01–2023-06-30
- Dengesizlik yöntemi: `balanced`
- Zamansal holdout: 2023-01-01 ve sonrası test

## Zamansal holdout (test) metrikleri

| Metrik | Değer |
|---|---|
| PR-AUC (birincil) | 0.9721 |
| PR-AUC / taban oran (lift) | 5.77× |
| ROC-AUC | 0.9877 |
| Partial ROC-AUC (FPR≤0.2) | 0.9813 |
| Brier skoru | 0.0188 |
| Taban pozitif oranı | 0.1685 |
| En iyi eşik (F1) | 0.683 (F1=0.945) |
| Belirsizlik bandı kapsamı (hedef ~0.90) | 0.750 |
| Confusion @eşik | TP=790 FP=50 FN=42 TN=4056 |

## Mekânsal çapraz doğrulama (KMeans kümeli GroupKFold)

- PR-AUC: 0.7576 ± 0.3542

## Kalibrasyon eğrisi (test, HAM model olasılıkları)

| Ort. tahmin | Gözlem frekansı | n |
|---|---|---|
| 0.026 | 0.005 | 3720 |
| 0.139 | 0.041 | 268 |
| 0.240 | 0.050 | 60 |
| 0.340 | 0.125 | 24 |
| 0.445 | 0.100 | 10 |
| 0.548 | 0.167 | 6 |
| 0.644 | 0.417 | 12 |
| 0.749 | 0.143 | 7 |
| 0.858 | 0.300 | 10 |
| 0.993 | 0.957 | 821 |

## Optuna en iyi hiperparametreler

- `depth` = 7
- `learning_rate` = 0.020061976414380286
- `l2_leaf_reg` = 9.266587024653475
- `iterations` = 400
- `bagging_temperature` = 0.8070981661063031

## Öznitelik önemi (top 12)

| Öznitelik | Önem |
|---|---|
| length_m | 9.05 |
| est_hourly_volume | 8.89 |
| highway | 7.22 |
| maxspeed_kph | 6.63 |
| hour_cos | 6.55 |
| dist_school_m | 4.92 |
| neigh_crash_count | 4.56 |
| sinuosity | 4.21 |
| lit | 3.05 |
| n_nightlife_250m | 2.87 |
| day_of_year | 2.86 |
| hour | 2.81 |

## Dürüstlük notları
- Metrikler gerçek CCRS verisiyle eğitilmiş gerçek modelden gelir.
- Nadir olay: PR-AUC taban orana göre okunmalı (lift daha anlamlı).
- Mekânsal CV, komşu segment sızıntısını önlemek için coğrafi ayrık test kullanır.
- Yeni feature'lar (çoklu tarihsel pencere, komşu propagasyon, döngüsel zaman) sızıntı-güvenlidir (t'den kesinlikle önce).
- `visibility` ERA5 arşivinde bulunmadığından model dışıdır.

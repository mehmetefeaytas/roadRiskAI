# Faz 3 — CatBoost Baseline Metrikleri

- Bölge: Los Angeles (Downtown), California | Aralık: 2021-01-01–2023-06-30
- Dengesizlik yöntemi: `balanced`
- Zamansal holdout: 2023-01-01 ve sonrası test

## Zamansal holdout (test) metrikleri

| Metrik | Değer |
|---|---|
| PR-AUC (birincil) | 0.9134 |
| PR-AUC / taban oran (lift) | 5.91× |
| ROC-AUC | 0.9852 |
| Partial ROC-AUC (FPR≤0.2) | 0.9630 |
| Brier skoru | 0.0385 |
| Taban pozitif oranı | 0.1546 |
| En iyi eşik (F1) | 0.840 (F1=0.886) |
| Belirsizlik bandı kapsamı (hedef ~0.90) | 1.000 |
| Confusion @eşik | TP=1579 FP=338 FN=68 TN=8665 |

## Mekânsal çapraz doğrulama (KMeans kümeli GroupKFold)

- PR-AUC: 0.9036 ± 0.0280

## Kalibrasyon eğrisi (test, HAM model olasılıkları)

| Ort. tahmin | Gözlem frekansı | n |
|---|---|---|
| 0.028 | 0.003 | 8120 |
| 0.136 | 0.015 | 342 |
| 0.246 | 0.085 | 82 |
| 0.343 | 0.071 | 42 |
| 0.447 | 0.080 | 25 |
| 0.546 | 0.056 | 18 |
| 0.651 | 0.143 | 35 |
| 0.757 | 0.263 | 38 |
| 0.866 | 0.509 | 175 |
| 0.970 | 0.848 | 1773 |

## Optuna en iyi hiperparametreler

- `depth` = 7
- `learning_rate` = 0.020112848844316345
- `l2_leaf_reg` = 6.910117117542594
- `iterations` = 500
- `bagging_temperature` = 0.843980101711195

## Öznitelik önemi (top 12)

| Öznitelik | Önem |
|---|---|
| length_m | 12.71 |
| highway | 11.14 |
| maxspeed_kph | 6.12 |
| sinuosity | 5.15 |
| hour_cos | 5.00 |
| lanes | 4.45 |
| neigh_crash_count | 4.44 |
| hour | 4.22 |
| hist_crash_365d | 3.91 |
| dist_school_m | 2.94 |
| day_of_week | 2.79 |
| hist_crash_count | 2.74 |

## Dürüstlük notları
- Metrikler gerçek CCRS verisiyle eğitilmiş gerçek modelden gelir.
- Nadir olay: PR-AUC taban orana göre okunmalı (lift daha anlamlı).
- Mekânsal CV, komşu segment sızıntısını önlemek için coğrafi ayrık test kullanır.
- Yeni feature'lar (çoklu tarihsel pencere, komşu propagasyon, döngüsel zaman) sızıntı-güvenlidir (t'den kesinlikle önce).
- `visibility` ERA5 arşivinde bulunmadığından model dışıdır.

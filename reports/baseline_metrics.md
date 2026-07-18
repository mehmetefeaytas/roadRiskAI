# Faz 3 — CatBoost Baseline Metrikleri

- Bölge: Los Angeles (Merkez), California | Aralık: 2021-01-01–2023-06-30
- Dengesizlik yöntemi: `balanced`
- Zamansal holdout: 2023-01-01 ve sonrası test

## Zamansal holdout (test) metrikleri

| Metrik | Değer |
|---|---|
| PR-AUC (birincil) | 0.9385 |
| PR-AUC / taban oran (lift) | 5.87× |
| ROC-AUC | 0.9873 |
| Partial ROC-AUC (FPR≤0.2) | 0.9702 |
| Brier skoru | 0.0386 |
| Taban pozitif oranı | 0.1599 |
| En iyi eşik (F1) | 0.840 (F1=0.901) |
| Belirsizlik bandı kapsamı (hedef ~0.90) | 1.000 |
| Confusion @eşik | TP=2604 FP=375 FN=197 TN=14345 |

## Mekânsal çapraz doğrulama (KMeans kümeli GroupKFold)

- PR-AUC: 0.9237 ± 0.0180

## Kalibrasyon eğrisi (test, HAM model olasılıkları)

| Ort. tahmin | Gözlem frekansı | n |
|---|---|---|
| 0.039 | 0.003 | 12393 |
| 0.139 | 0.014 | 956 |
| 0.243 | 0.029 | 308 |
| 0.349 | 0.027 | 225 |
| 0.446 | 0.103 | 194 |
| 0.547 | 0.137 | 182 |
| 0.650 | 0.207 | 140 |
| 0.742 | 0.333 | 96 |
| 0.856 | 0.491 | 169 |
| 0.980 | 0.891 | 2858 |

## Optuna en iyi hiperparametreler

- `depth` = 5
- `learning_rate` = 0.026148433441650583
- `l2_leaf_reg` = 4.029609736691054
- `iterations` = 500
- `bagging_temperature` = 0.4166718907762207

## Öznitelik önemi (top 12)

| Öznitelik | Önem |
|---|---|
| neigh_crash_count | 19.44 |
| length_m | 11.57 |
| maxspeed_kph | 11.35 |
| hour_cos | 5.96 |
| highway | 5.74 |
| hist_crash_count | 5.46 |
| hist_crash_365d | 3.98 |
| hour | 2.98 |
| lanes | 2.87 |
| dist_school_m | 2.73 |
| oneway | 2.41 |
| hour_sin | 2.07 |

## Dürüstlük notları
- Metrikler gerçek CCRS verisiyle eğitilmiş gerçek modelden gelir.
- Nadir olay: PR-AUC taban orana göre okunmalı (lift daha anlamlı).
- Mekânsal CV, komşu segment sızıntısını önlemek için coğrafi ayrık test kullanır.
- Yeni feature'lar (çoklu tarihsel pencere, komşu propagasyon, döngüsel zaman) sızıntı-güvenlidir (t'den kesinlikle önce).
- `visibility` ERA5 arşivinde bulunmadığından model dışıdır.

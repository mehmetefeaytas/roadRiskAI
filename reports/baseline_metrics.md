# Faz 3 — CatBoost Baseline Metrikleri

- Bölge: San Francisco, California | Aralık: 2021-01-01–2023-06-30
- Dengesizlik yöntemi: `balanced`
- Zamansal holdout: 2023-01-01 ve sonrası test

## Zamansal holdout (test) metrikleri

| Metrik | Değer |
|---|---|
| PR-AUC (birincil) | 0.2185 |
| PR-AUC / taban oran (lift) | 1.31× |
| ROC-AUC | 0.5835 |
| Partial ROC-AUC (FPR≤0.2) | 0.5274 |
| Brier skoru | 0.2151 |
| Taban pozitif oranı | 0.1666 |
| En iyi eşik (F1) | 0.452 (F1=0.307) |
| Confusion @eşik | TP=504 FP=1943 FN=328 TN=2218 |

## Mekânsal çapraz doğrulama (KMeans kümeli GroupKFold)

- PR-AUC: 0.2154 ± 0.0202

## Kalibrasyon eğrisi (test, HAM model olasılıkları)

| Ort. tahmin | Gözlem frekansı | n |
|---|---|---|
| 0.176 | 0.133 | 30 |
| 0.263 | 0.109 | 350 |
| 0.355 | 0.130 | 1120 |
| 0.453 | 0.159 | 2195 |
| 0.535 | 0.219 | 1150 |
| 0.633 | 0.274 | 124 |
| 0.730 | 0.364 | 22 |
| 0.847 | 1.000 | 2 |

## Optuna en iyi hiperparametreler

- `depth` = 7
- `learning_rate` = 0.030991975593278768
- `l2_leaf_reg` = 4.782454029470291
- `iterations` = 400
- `bagging_temperature` = 0.8671181303046166

## Öznitelik önemi (top 12)

| Öznitelik | Önem |
|---|---|
| day_of_year | 6.97 |
| hist_crash_count | 6.52 |
| wind_speed_10m | 6.50 |
| neigh_crash_count | 5.78 |
| hour_cos | 4.93 |
| temperature_2m | 4.83 |
| dow_sin | 4.68 |
| day_of_week | 4.49 |
| hour | 4.44 |
| hour_sin | 4.09 |
| dow_cos | 3.92 |
| weather_code | 3.62 |

## Dürüstlük notları
- Metrikler gerçek CCRS verisiyle eğitilmiş gerçek modelden gelir.
- Nadir olay: PR-AUC taban orana göre okunmalı (lift daha anlamlı).
- Mekânsal CV, komşu segment sızıntısını önlemek için coğrafi ayrık test kullanır.
- Yeni feature'lar (çoklu tarihsel pencere, komşu propagasyon, döngüsel zaman) sızıntı-güvenlidir (t'den kesinlikle önce).
- `visibility` ERA5 arşivinde bulunmadığından model dışıdır.

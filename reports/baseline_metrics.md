# Faz 3 — CatBoost Baseline Metrikleri

- Bölge: San Francisco, California | Aralık: 2021-01-01–2023-06-30
- Dengesizlik yöntemi: `balanced`
- Zamansal holdout: 2023-01-01 ve sonrası test

## Zamansal holdout (test) metrikleri

| Metrik | Değer |
|---|---|
| PR-AUC (birincil) | 0.2141 |
| PR-AUC / taban oran (lift) | 1.29× |
| ROC-AUC | 0.5632 |
| Partial ROC-AUC (FPR≤0.2) | 0.5312 |
| Brier skoru | 0.2133 |
| Taban pozitif oranı | 0.1666 |
| En iyi eşik (F1) | 0.455 (F1=0.287) |
| Confusion @eşik | TP=456 FP=1891 FN=376 TN=2270 |

## Mekânsal çapraz doğrulama (KMeans kümeli GroupKFold)

- PR-AUC: 0.1998 ± 0.0171

## Kalibrasyon eğrisi (test, HAM model olasılıkları)

| Ort. tahmin | Gözlem frekansı | n |
|---|---|---|
| 0.077 | 0.094 | 159 |
| 0.147 | 0.136 | 369 |
| 0.253 | 0.141 | 454 |
| 0.355 | 0.155 | 871 |
| 0.454 | 0.161 | 1632 |
| 0.541 | 0.187 | 1231 |
| 0.639 | 0.245 | 212 |
| 0.739 | 0.339 | 56 |
| 0.837 | 0.625 | 8 |
| 0.901 | 0.000 | 1 |

## Dürüstlük notları
- Metrikler gerçek CCRS verisiyle eğitilmiş gerçek modelden gelir.
- Nadir olay: PR-AUC taban orana göre okunmalı (lift daha anlamlı).
- Mekânsal CV, komşu segment sızıntısını önlemek için coğrafi ayrık test kullanır.
- `visibility` ERA5 arşivinde bulunmadığından model dışıdır.

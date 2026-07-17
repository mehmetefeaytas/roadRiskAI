# Faz 4 — STGNN vs CatBoost (aynı alt-graf, günlük, aynı split)

- Alt-graf: SF merkez koridoru, **1073 segment**, 911 gün.
- Split: son %20 gün test (H1 2023). Test pozitif: **4 segment-gün** (taban oran 2.04e-05).

| Model | PR-AUC | Taban üstü lift |
|---|---|---|
| STGNN (mekânsal+zamansal) | 0.0001 | 3.7× |
| CatBoost (komşuluksuz, günlük) | 0.0007 | 32.4× |

## ⚠️ Dürüst yorum — bu YEREL çalıştırma göstergesel DEĞİL
- **Günlük × tek-segment kaza aşırı seyrektir**: 1073 segmentte test penceresinde yalnızca 4 pozitif segment-gün var. Bu ölçekte PR-AUC her iki modelde de düşük/gürültülüdür — anlamlı bir mimari karşılaştırması vermez. Sayılar UYDURULMAMIŞTIR; olduğu gibi raporlanır.
- STGNN'in asıl değeri (komşu segmentlere risk **propagasyonu**) daha büyük alt-graf, daha çok epoch ve daha yoğun hedef formülasyonuyla değerlendirilir: `notebooks/04_stgnn_colab.ipynb` (A100). CU/süre notu README Faz 4'e eklenir.
- Günlük çözünürlük, saatlik CatBoost baseline'ından (Faz 3) farklıdır; bu tablo SADECE aynı günlük alt-graf görevinde iki mimariyi karşılaştırır.
- Bu yerel koşu esas olarak **pipeline'ın uçtan uca çalıştığını** doğrular (ST-graf kurulumu, GCN+GRU eğitimi, sızıntısız hedef, export).

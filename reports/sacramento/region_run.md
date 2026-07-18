# Sacramento (Merkez) — Bölge Pipeline Koşusu

Tarih: 2026-07-18 · Bölge config: `config/regions/sacramento.yaml` · Model dizini: `models/sacramento/`
Komutlar `ROADRISK_REGION=sacramento ROADRISK_MODELS_DIR=models/sacramento` ile çalıştırıldı.

## Veri adımları

| Adım | Sonuç |
|---|---|
| Kazalar (CCRS, `data.crashes`) | 973.401 ham satır → bbox+tarih sonrası **8.950** kaza (pdo 6.006 / injury 2.886 / fatal 58); aralık 2021-01-01 → 2023-07-01 (UTC) |
| Yol ağı (OSM bbox, `data.roads`) | **8.040 düğüm, 21.138 kenar** (graph_from_bbox: −121.56, 38.52, −121.40, 38.62) |
| Hava (Open-Meteo arşiv, `data.weather`) | 1 grid noktası, **21.864 saatlik satır** (2021-01-01 → 2023-06-30); `visibility` arşivde yok (%100 null → model dışı) |
| Suç (ArcGIS FeatureServer, `data.crime`) | 3 yıllık katman, 102 sayfa: **201.076 ham kayıt** (2021: 66.838 / 2022: 69.169 / 2023: 65.069). Koordinatlı: 113.648 (%56,5 — kalan kayıtlar kaynakta geometrisiz). Temizlik (bbox + tarih + koordinat + ağırlık>0) sonrası **31.540 ağırlıklı olay** |
| Suç indeksi (`features.crime_index`) | 21.138 segment × 12 zaman bandı = **253.656 satır** (`crime_index.parquet`) |
| POI (`features.poi`) | 21.138 segment; ort. okul mesafesi ≈ 531 m, ort. 250 m gece-hayatı POI 0,14 |
| Map-match (`features.map_match`) | **8.651/8.950 kaza ≤ 50 m'ye bağlandı (%96,7)**, 1.530 tekil segment |
| Modelleme tablosu (`features.build_table`) | **51.132 satır**, pozitif oranı 0,167 |

### Suç kategorisi dağılımı (ağırlıklı 31.540 olay)

LARCENY 11.348 · BURGLARY 6.848 · STOLEN VEHICLE 3.279 · AGG ASSAULT 1.996 · ROBBERY 1.602 · WEAPON OFFENSE 1.583 · BATTERY 1.552 · VEHICLE THEFT 1.247 · AUTO THEFT 1.027 · ASSAULT 776 · ARSON 258 · HOMICIDE 24

## Model metrikleri

### CatBoost baseline (`models.baseline`, zamansal holdout: 2023-01-01+)

| Metrik | Değer |
|---|---|
| PR-AUC (birincil) | **0,9050** |
| PR-AUC / taban oran (lift) | **5,88×** (taban 0,1539) |
| ROC-AUC | 0,9766 |
| Partial ROC-AUC (FPR≤0.2) | 0,9474 |
| Brier | 0,0660 |
| En iyi eşik (F1) | 0,839 (F1=0,855) |
| Confusion @eşik | TP=1331 FP=256 FN=195 TN=8133 |
| Mekânsal CV PR-AUC (5 fold) | **0,8699 ± 0,0427** |
| Belirsizlik bandı kapsamı | 1,000 (hedef ~0,90 — bantlar bu bölgede geniş) |

Eğitim/test bölünmesi: 41.217 / 9.915 satır. En önemli öznitelikler: length_m, neigh_crash_count, hist_crash_count, maxspeed_kph, dist_school_m.

Not: Optuna araması bu bölgede kapatıldı (`sacramento.yaml` → `model.optuna_trials: 0`): 30 trial ölçülen hızla (~105 sn/trial) ~50+ dk sürecekti, 25 dk bütçesini aşar. Model taban config'in sabit hiperparametreleriyle (600 iter, depth 6, lr 0.05) eğitildi.

### KSI öncelik modeli (`models.ksi`)

| Metrik | Değer |
|---|---|
| Spearman (holdout) | 0,589 |
| PR-AUC (ksi>0) | 0,8579 |
| Yakalama @ %10 | 0,578 |

Artifact'lar: `models/sacramento/{catboost_risk.cbm, calibrator.json, feature_meta.json, uncertainty.json, catboost_ksi.cbm, ksi_meta.json}`.

## ArcGIS yolunda yapılan düzeltme

- `src/roadrisk/data/crime.py` / `load_crime`: sayfa deseni `page_*.json` → `*page_*.json`. ArcGIS sayfaları `arcgis_NN_page_MMM.json` adıyla yazıldığından eski desen hiçbirini bulamıyor ve `FileNotFoundError` veriyordu; yeni desen Socrata (`page_000.json`) ve ArcGIS adlarının ikisini de yakalar. Suç birim testleri (26 test) düzeltme sonrası geçti; SFPD/LAPD yolu değişmedi.
- `_download_arcgis` ve datetime parse DEĞİŞMEDİ: `Occurrence_Date_PT` ('MM/DD/YYYY HH:MM') `pd.to_datetime` ile uyarısız parse edildi (`-W error::UserWarning` altında doğrulandı); GeoJSON çıktısı WGS84 döndürüyor (servisin yerel SR'si State Plane wkid 2226 olmasına rağmen).

## Kısıtlar / dürüstlük notları

- **Exposure (trafik hacmi) yok**: risk skorları maruziyete normalize DEĞİL; yoğun yollar salt hacimden ötürü yüksek skor alabilir.
- Suç kayıtlarının **%43,5'i kaynakta geometrisiz** (özellikle 2021 başı); bu kayıtlar indekse giremedi. Suç indeksi bu yüzden gerçek yoğunluğun alt-örneklemesidir.
- `visibility` ERA5 arşivinde yok → model dışı.
- Kaza penceresi 2023-06-30'da bitiyor; holdout yalnız 2023 H1 (tek mevsim yarısı).
- Kalibrasyon eğrisinde orta olasılık bantlarında aşırı-tahmin var (ör. ort. 0,45 tahmine karşı 0,06 gözlem); skor kullanımında kalibratör (isotonic) çıktısı esas alınmalı.
- Belirsizlik bandı kapsamı 1,000 (hedef 0,90): bantlar fazla geniş, bilgilendiriciliği sınırlı.
- Tüm metrikler gerçek CCRS/OSM/Open-Meteo/Sacramento PD verisinden eğitilmiş gerçek modellerden gelir; hiçbir değer elle üretilmedi.

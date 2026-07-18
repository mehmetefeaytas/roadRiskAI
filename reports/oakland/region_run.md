# Bölge Koşusu — Oakland (Merkez)

Amaç: LA'dan sonra üçüncü bölgeyle pipeline taşınabilirliğini doğrulamak.
Tek bölge dosyası (`config/regions/oakland.yaml`) + iki ortam değişkeni
(`ROADRISK_REGION=oakland`, `ROADRISK_MODELS_DIR=models/oakland`) ile pipeline
uçtan uca, **kod değişikliği olmadan** koştu. LA'dan farkı: **suç katmanı
AÇIK** (Oakland CrimeWatch, Socrata `ppgh-7dqv`, GeoJSON point `field_map`).

Koşu tarihi: 2026-07-18. Aralık: 2021-01-01 – 2023-06-30 (SF/LA ile aynı).
bbox: 37.770–37.850 K, −122.310–−122.220 D (Oakland merkez, ~8×9 km).

## Adım adım sayılar

| Adım | Çıktı | Sayı |
|---|---|---|
| Kaza (CCRS, statewide→bbox filtre) | `data/oakland/interim/crashes.parquet` | **4.556 kaza** (fatal 17, injury 1.005, pdo 3.534; 973.401 satırdan filtre) |
| Yol grafı (bbox'tan, `place: null`) | `data/oakland/interim/road_graph.graphml` | **5.081 düğüm / 13.622 kenar** |
| Hava (Open-Meteo arşiv, tek nokta) | `data/oakland/interim/weather.parquet` | 21.864 saatlik satır (null yalnız `visibility`: ERA5'te yok, model dışı) |
| Suç (CrimeWatch Socrata, GeoJSON point) | `data/oakland/interim/crime.parquet` | **63.569 kayıt** (ham 171.919; bbox+kategori temizliği sonrası; en sık: BURG-AUTO 17.963, STOLEN VEHICLE 10.856) |
| Suç indeksi (KDE σ=150 m, 12 zaman bandı) | `data/oakland/processed/crime_index.parquet` | 163.464 satır (13.622 segment × 12 band) |
| Segmentler | `data/oakland/processed/segments.parquet` | 13.622 segment |
| Map-match (≤50 m) | `data/oakland/interim/matched_crashes.parquet` | **4.458/4.556 = %97,8** (701 tekil segment) |
| POI (osmnx) | `data/oakland/processed/poi_features.parquet` | 13.622 satır; `has_signal` ort. 0,22; `lit` %92,8 unknown |
| Modelleme tablosu | `data/oakland/processed/model_table.parquet` | **26.238 satır** (4.373 pozitif + 21.865 negatif, oran ~5,0; pozitif oranı 0,167) |

## Eğitim (CatBoost, Optuna 30 trial, ~10,3 dk arama + CV/holdout ~1 dk)

Zamansal holdout: eğitim 2021–2022 (21.170 satır), test H1 2023 (5.068 satır).
Metrikler MLflow koşu kaydından (`roadrisk-baseline`, n_rows=26238,
bitiş 2026-07-18 11:02 UTC) — uydurma yok.

| Metrik | Oakland | LA (referans) | SF (referans) |
|---|---|---|---|
| PR-AUC (test) | **0,9473** | 0,9134 | 0,9721 |
| Lift (PR-AUC / taban 0,1577) | **6,01×** | 5,91× | 5,77× |
| ROC-AUC | 0,9833 | 0,9852 | — |
| Partial ROC-AUC (FPR≤0,2) | 0,9716 | 0,9630 | — |
| Brier | 0,0501 | 0,0385 | — |
| En iyi eşik (F1) | 0,922 (F1=0,913; TP=735 FP=76 FN=64 TN=4.193) | — | — |
| Mekânsal CV PR-AUC (5 fold, KMeans GroupKFold) | **0,8220 ± 0,1547** | 0,9036 ± 0,0280 | — |
| Belirsizlik bandı ampirik kapsamı (hedef ~0,90) | **1,000** | 1,000 | — |

- Optuna en iyi CV PR-AUC = 0,8718; params: depth=6, lr≈0,0247, l2≈6,63,
  iterations=400, bagging_temperature≈0,58.
- **Mekânsal CV std yüksek (±0,155):** coğrafi kümeler arası performans LA'ya
  göre çok daha değişken — Oakland'da kaza yoğunluğu mekânsal olarak daha
  düzensiz; bazı fold'larda genelleme zayıf. DÜRÜSTLÜK gereği olduğu gibi
  raporlanır; tek sayı (ortalama 0,822) tek başına okunmamalı.
- Kapsam 1,000: bantlar bu holdout'ta muhafazakâr (fazla geniş) — LA ile aynı
  durum, olduğu gibi raporlanır.

## KSI (şiddet) modeli

`models/oakland/catboost_ksi.cbm` — holdout:

| Metrik | Değer |
|---|---|
| Spearman | 0,602 |
| PR-AUC (ksi>0) | 0,8887 |
| Yakalama@%10 | 0,592 |

## Neler değişti / neler otomatik çalıştı

**Değişen tek şey (kod DEĞİL, konfigürasyon):**
- `config/regions/oakland.yaml` (repo'da hazırdı): bbox, `place: null`,
  `paths: data/oakland/*`, CrimeWatch Socrata `crime` bloğu (GeoJSON point
  `field_map` + gerçek `crimetype` değerlerinden kategori ağırlıkları).
- İki ortam değişkeni: `ROADRISK_REGION`, `ROADRISK_MODELS_DIR`.
- Bir symlink: `data/oakland/raw/crashes → data/raw/crashes` (CCRS CSV'leri
  statewide; yeniden indirme gerekmedi, download adımı önbelleği görüp atladı).

**Otomatik çalışanlar (sıfır kod değişikliği):**
- CCRS statewide CSV → bbox+tarih filtresi (973.401 → 4.556 satır).
- `place: null` → graf doğrudan bbox'tan (osmnx `graph_from_bbox`).
- **Yeni sağlayıcı yolu ilk kez kullanıldı:** Socrata GeoJSON point
  `field_map` (`location` alanı) — SFPD şemasından farklı olmasına rağmen
  suç indirme + KDE indeksi sorunsuz koştu; `crime_risk` öznitelikleri
  modelleme tablosuna girdi (LA'da bu katman kapalıydı).
- POI/segment/map-match/tablo/eğitim/belirsizlik zinciri aynen koştu.

## Kısıtlar (etiketli, dürüst)

- **Exposure (PeMS hacmi) YOK:** Oakland için PeMS indirilmedi; hacim
  özniteliği tabloya girmedi (config-off). SF ile birebir aynı öznitelik
  kümesi değildir.
- `visibility` ERA5 arşivinde yok → model dışı (tüm bölgelerde aynı).
- `lit` etiketi segmentlerin %92,8'inde `unknown` (OSM kapsamı LA'dan da zayıf).
- Kapsama alanı yalnız Oakland merkez (~8×9 km); tüm şehir değil.
- Map-match edilemeyen 98 kaza (%2,2) 50 m eşiğinin dışında.
- Mekânsal CV varyansı yüksek (±0,155) — bölge içi genelleme LA/SF'den zayıf.
- Suç temizliği ham 171.919 kaydı 63.569'a düşürdü (bbox dışı + ağırlık
  tablosunda olmayan kategoriler elendi); bu beklenen davranış.
- **Operasyonel not:** `reports/baseline_metrics.md` yolu bölgeden bağımsız
  (REPORTS_DIR sabit) ve bu koşu sırasında eşzamanlı başka bölge koşuları da
  (San Jose n=31.920, Sacramento n=51.132 MLflow'da görünüyor) aynı dosyayı
  ezdi. Oakland metrikleri bu yüzden dosyadan değil MLflow koşu kaydından
  alındı; koşu sonunda dosyanın **SF sürümü `git checkout` ile geri
  getirildi**. Ayrıca ilk baseline denemesi arka planda sinyalle sonlandı
  (exit 144, log'da traceback yok); ön planda tekrar sorunsuz tamamlandı.

## Sonuç

Üçüncü bölge doğrulandı: yalnız bölge YAML'ı + env değişkenleriyle Oakland
merkez için uçtan uca veri→öznitelik→eğitim koştu; test PR-AUC 0,9473
(lift 6,01×), KSI Spearman 0,602. Suç katmanı ilk kez SFPD dışı bir şemayla
(CrimeWatch GeoJSON point) kod değişikliği olmadan çalıştı. Zayıf nokta
mekânsal CV varyansı (0,822 ± 0,155) — etiketli biçimde raporlandı.

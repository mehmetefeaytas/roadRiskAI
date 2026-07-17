# Bölge Değişimi Kanıtı — Los Angeles (Downtown)

Amaç: RoadRisk AI pipeline'ının SF'ye özgü olmadığını göstermek. Tek bölge
dosyası (`config/regions/los_angeles.yaml`) + iki ortam değişkeni
(`ROADRISK_REGION=los_angeles`, `ROADRISK_MODELS_DIR=models/la`) ile pipeline
uçtan uca, **kod değişikliği olmadan** koştu. SF verisi/artifact'ları
dokunulmadan korundu (LA yolları `data/la/*`, modeller `models/la/`).

Koşu tarihi: 2026-07-17. Aralık: 2021-01-01 – 2023-06-30 (SF ile aynı).
bbox: 34.010–34.077 K, −118.290–−118.200 D (Downtown LA çevresi).

## Adım adım sayılar

| Adım | Çıktı | Sayı |
|---|---|---|
| Kaza (CCRS, statewide→bbox filtre) | `data/la/interim/crashes.parquet` | **9.445 kaza** (fatal 61, injury 2.514, pdo 6.870) |
| Yol grafı (bbox'tan, `place: null`) | `data/la/interim/road_graph.graphml` | **3.916 düğüm / 10.866 kenar** |
| Hava (Open-Meteo arşiv, tek nokta) | `data/la/interim/weather.parquet` | 21.864 saatlik satır (null yalnız `visibility`: ERA5'te yok, model dışı) |
| Segmentler | `data/la/processed/segments.parquet` | 10.866 segment |
| Map-match (≤50 m) | `data/la/interim/matched_crashes.parquet` | **9.358/9.445 = %99,1** (726 tekil segment) |
| POI (osmnx: okul/gece hayatı/sinyal/lit) | `data/la/processed/poi_features.parquet` | 10.866 satır; `has_signal` ort. 0,33; `lit` %83 unknown |
| Modelleme tablosu (`neg_sampling: random`) | `data/la/processed/model_table.parquet` | **54.720 satır** (9.120 pozitif + 45.600 negatif, oran 5,0; pozitif oranı 0,167) |

## Eğitim (CatBoost, Optuna 30 trial, ~13,5 dk)

Zamansal holdout: eğitim 2021–2022 (44.070 satır), test H1 2023 (10.650 satır).

| Metrik | LA (Downtown) | SF (referans) |
|---|---|---|
| PR-AUC (test) | **0,9134** | 0,9721 |
| Lift (PR-AUC / taban 0,1546) | **5,91×** | 5,77× |
| ROC-AUC | 0,9852 | — |
| Partial ROC-AUC (FPR≤0,2) | 0,9630 | — |
| Brier | 0,0385 | — |
| Mekânsal CV PR-AUC (5 fold, KMeans GroupKFold) | **0,9036 ± 0,0280** | — |
| Belirsizlik bandı ampirik kapsamı (hedef ~0,90) | **1,000** | — |

- Optuna en iyi CV PR-AUC = 0,9141; params: depth=7, lr≈0,020, l2≈6,91,
  iterations=500, bagging_temperature≈0,84.
- Kapsam 1,000: hedef ~0,90'ın üzerinde → bantlar bu holdout'ta muhafazakâr
  (fazla geniş); DÜRÜSTLÜK gereği olduğu gibi raporlanır.
- En önemli öznitelikler SF ile benzer karakterde: `length_m`, `highway`,
  `maxspeed_kph`, `sinuosity`, saat döngüsel kodlaması, komşu/tarihsel kaza
  pencereleri. Ayrıntı: `reports/baseline_metrics_la.md`.

## Neler değişti / neler otomatik çalıştı

**Değişen tek şey (kod DEĞİL, konfigürasyon):**
- `config/regions/los_angeles.yaml`: bölge adı, bbox, `place: null`,
  `paths: data/la/*`, `crime: null`.
- İki ortam değişkeni: `ROADRISK_REGION`, `ROADRISK_MODELS_DIR`.
- Bir symlink: `data/la/raw/crashes → data/raw/crashes` (CCRS CSV'leri
  statewide olduğundan yeniden indirme gerekmedi; download adımı önbelleği
  görüp atladı).

**Otomatik çalışanlar (sıfır kod değişikliği):**
- CCRS statewide CSV → bbox+tarih filtresi (973.401 → 9.445 satır).
- `place: null` → graf doğrudan bbox'tan kuruldu (osmnx `graph_from_bbox`).
- Hava durumu bbox merkezinden (34,0435, −118,2450) çekildi.
- POI/segment/map-match/tablo/eğitim/belirsizlik/rapor zinciri aynen koştu.
- Optuna hiperparametre araması dahil eğitim 20 dk bütçesine sığdı
  (`optuna_trials: 0` devre dışı bırakmaya gerek kalmadı).

## Kısıtlar (etiketli, dürüst)

- **Exposure (PeMS hacmi) YOK:** LA için PeMS indirilmedi;
  `load_exposure` None döndü ve hacim özniteliği tabloya hiç girmedi
  (config-off, kod bu durumu destekliyor). SF-LA metrikleri bu yüzden
  birebir aynı öznitelik kümesiyle değildir.
- **Suç katmanı KAPALI:** SFPD şeması SF'ye özgü; LAPD verisi eşlenmedikçe
  `crime: null` — suç indeksi/rota suç maliyeti LA'da üretilmez (uydurma yok).
- `visibility` ERA5 arşivinde yok → model dışı (SF'de de aynı).
- `lit` etiketi segmentlerin %83'ünde `unknown` (OSM kapsama sınırı).
- Kapsama alanı yalnız Downtown çevresi (~9×8 km); tüm LA değil
  (tüm şehir ~500k+ kenar, demo bütçesi dışı).
- Map-match edilemeyen 87 kaza (%0,9) 50 m eşiğinin dışında kaldı.
- `reports/baseline_metrics.md` SF sürümü korunmuştur; LA metrikleri
  `reports/baseline_metrics_la.md` dosyasındadır.

## Sonuç

Bölge değişimi kanıtlandı: yalnız bölge YAML'ı + env değişkenleriyle LA
Downtown için uçtan uca veri→öznitelik→eğitim koştu; test PR-AUC 0,9134
(lift 5,91×, SF'deki 5,77×'e benzer), mekânsal CV 0,9036 ± 0,0280.
Pipeline'ın SF'ye kodlanmış hiçbir varsayımı tetiklenmedi; eksik katmanlar
(exposure, crime) sessizce uydurulmak yerine etiketli biçimde devre dışı.

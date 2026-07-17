# RoadRisk AI

**Mekânsal-zamansal (spatio-temporal) kaza riski tahmin demosu — San Francisco**

Geleneksel yol güvenliği analizi **reaktiftir**: bir noktada kazaların yıllarca birikmesini bekler.
RoadRisk AI **proaktif** alternatiftir — her ~100 m'lik yol segmenti için, dört sinyali tek bir
modelde birleştirerek kaza riski skoru üretir, **neden** riskli olduğunu açıklar (Açıklanabilir
Yapay Zekâ) ve **en güvenli alternatif rotayı** önerir (sadece en hızlıyı değil).

Birleştirilen dört sinyal:

1. **Yol geometrisi** — uzunluk, tip, şerit, hız limiti, virajlılık
2. **Canlı hava durumu** — yağış, görüş, sıcaklık, rüzgâr
3. **Geçmiş kaza örüntüleri** — segment bazlı sızıntısız (leakage-safe) geçmiş
4. **Zaman** — saat, gün, hafta sonu, karanlık, tatil

## Mimari

```mermaid
flowchart LR
    A[CCRS Kazalar] --> M[Map-matching]
    B[OSM Yol Grafı<br/>osmnx] --> M
    C[Open-Meteo<br/>Hava Arşivi] --> F[Feature Tablosu<br/>segment × saat]
    M --> F
    F --> D[CatBoost Baseline]
    F --> E[STGNN<br/>risk propagasyonu]
    D --> X[SHAP Açıklama]
    D --> R[Risk Skoru 0-100]
    R --> G[Güvenli Rota<br/>NetworkX]
    R --> API[FastAPI]
    X --> API
    G --> API
    API --> UI[Leaflet Arayüz<br/>zaman kaydırıcısı]
```

## Gerçek vs Simüle (dürüstlük notu)

Bu bir **demo**dur. Ayrımı net tutuyoruz:

- **GERÇEK** (uydurma yok): Risk modeli gerçek CCRS kaza verisi + gerçek hava arşivi + gerçek OSM
  grafı üzerinde eğitilir. Tüm metrikler eğitilmiş modellerden gelir. SHAP açıklamaları gerçek model
  katkılarıdır. Güvenli rota gerçek graf üzerinde hesaplanır.
- **SİMÜLE** (açıkça etiketli): "Gerçek zamanlı" akış altyapısı (Kafka/Spark/Triton) kurulmaz.
  Bunun yerine geçmiş veri, aynı pipeline'dan bir **zaman kaydırıcısıyla yeniden oynatılır**. Bu
  bir mühendislik ölçekleme boşluğudur, yetenek boşluğu değildir.

## Kurulum & Çalıştırma

```bash
make setup      # Python 3.11 sanal ortam + bağımlılıklar (uv)
make data       # Faz 1: kaza + yol + hava verisini indir
make features   # Faz 2: modelleme tablosu
make train      # Faz 3: CatBoost baseline
make serve      # Faz 6: API (http://127.0.0.1:8000/docs)
make web        # Faz 8: arayüz (http://127.0.0.1:5500)
```

Diğer: `make lint`, `make test`, `make format`, `make clean`, `make help`.

## Bilinen kısıtlar

- **"Gerçek zamanlı" simüledir:** akış altyapısı (Kafka/Spark/Triton) yok; geçmiş veri
  replay ile taklit edilir. Bilinçli mühendislik tercihi, UI + burada etiketli.
- **Veri penceresi 2023-06'da biter:** CCRS SF raporlaması bu tarihe kadar tam; sonrası
  eksik (raporlama gecikmesi). Model bu tam-veri penceresiyle sınırlıdır.
- **`visibility` yok:** Open-Meteo arşivi (ERA5) bu değişkeni döndürmez; modelden çıkarıldı
  (uydurulmadı). Brief'teki "görüş 50 m'ye düştü" gibi örnekler bu demoda yer almaz.
- **Baseline gücü mütevazı:** segment-saat düzeyinde nadir kaza tahmini doğası gereği zordur
  (PR-AUC ~0,21, ~1,3× lift). Değer mutlak sınıflandırmada değil; göreli risk sıralaması,
  açıklanabilirlik, propagasyon ve rota kararında.
- **Risk skoru göreli indekstir:** negatif örnekleme priorine göre 0–100'e kalibre; mutlak
  saatlik kaza olasılığı değildir (ısı haritası/sıralama için doğru).
- **STGNN alt-graf ölçeğinde:** Colab bütçesi için merkez koridor (6.725 segment, günlük).

## Bölge değiştirme

`config/config.yaml` içinde `place`, `bbox` ve tarih aralığını güncelleyin — pipeline geri kalanı
bölgeden bağımsızdır.

## Veri kaynakları & lisanslar

- **Kazalar:** California CCRS — [data.ca.gov](https://data.ca.gov) (loginsiz CSV). Zenginleştirme
  için Berkeley TIMS/SWITRS ([tims.berkeley.edu](https://tims.berkeley.edu), ücretsiz hesap).
- **Yollar:** OpenStreetMap, `osmnx` ile — ODbL lisansı. © OpenStreetMap katkıcıları.
- **Hava:** [Open-Meteo Archive API](https://open-meteo.com) — ücretsiz, anahtar gerektirmez.

## Geliştirme Turu 2 (v0.2)

- **Model iyileştirme (sızıntı-güvenli):** döngüsel zaman kodlaması, çoklu tarihsel pencere
  (7/30/90/365g), **komşu-segment propagasyon sinyali** (graf komşuluğu) ve etkileşimler +
  **Optuna** hiperparametre araması (mekânsal-CV amaçlı). Mekânsal CV PR-AUC **0,200 → 0,215**
  (±0,020); zamansal holdout 0,214 → **0,219**. Rapor: `reports/baseline_metrics.md`.
- **Aydınlık, görünür harita** (CartoDB Voyager) + serin indigo kroma, yeşil→kırmızı risk rampası.
- **Model seçici:** CatBoost (saatlik, tüm ağ) ↔ **STGNN** (günlük, merkez koridor). STGNN artık
  servise bağlı (`stgnn_service.py`; günlük-ilçe risk gridi, yüzdelik göreli ölçek).
- **Zamanla rota yeniden hesabı**, **detaylı segment kartı** (yol/hava/geçmiş + top-6 SHAP +
  24s risk sparkline), **hotspot paneli**, **hava rozeti**, **rota segment dökümü**.
- ⚠️ *Servise bağlı STGNN, A100 benchmark'ıyla AYNI mimari/pipeline'ın **yerelde** eğitilmiş bir
  örneğidir (CPU için merkez 1073-segment koridor). A100 6.725-segment benchmark koşusu
  `reports/stgnn_vs_catboost.md`'de kayıtlıdır (VM oturumu kapandığı için o ağırlıklar
  indirilememişti).*

## İlerleme (Progress)

- [x] **Faz 0** — İskele (config, Makefile, paket yapısı, testler)
- [x] **Faz 1** — Veri ingestion (CCRS + OSM + Open-Meteo)
  - Kazalar: 973.401 statewide → **4.658 SF kazası** (2021-01 … 2023-06).
  - Yollar: SF sürülebilir graf — **10.039 düğüm / 27.633 kenar** (osmnx).
  - Hava: 26.280 saatlik kayıt. ⚠️ *Not: Open-Meteo arşivi (ERA5) `visibility` döndürmüyor (%100 null) — düşürülür, uydurulmaz.*
  - ⚠️ **Veri penceresi 2023-06-30'da biter:** CCRS SF kaza raporlaması bu tarihe kadar tamdır; 2023-07 kısmi, sonrası eksiktir (raporlama gecikmesi). Eksik dönemden negatif örneklememek için aralık daraltıldı.
- [x] **Faz 2** — Map-matching & feature engineering
  - Map-match: 4.370/4.719 kaza ≤50 m'ye bağlandı (**%92,6 eşleşme**); 436 tekil segment.
  - Modelleme tablosu: **25.542 satır** (4.257 pozitif + 21.285 negatif, oran 1:5, class balance 0,167).
  - Negatif örnekleme: pozitif segment + saat dağılımına eşlenmiş. Tarihsel feature'lar **sızıntı-güvenli** (t'den kesinlikle önce; birim testiyle doğrulandı).
- [x] **Faz 3** — CatBoost baseline (PR-AUC, kalibrasyon, spatial-CV)
  - Zamansal holdout (eğitim 2021–22, test H1 2023): **PR-AUC 0,214** (taban 0,167 → **1,29× lift**), ROC-AUC 0,563.
  - Mekânsal CV (KMeans kümeli GroupKFold): **PR-AUC 0,200 ± 0,017**.
  - Dengesizlik: CatBoost `auto_class_weights=Balanced`. Risk skoru: izotonik kalibrasyon sonrası `100×P(kaza)`. MLflow'a loglanır.
  - 🔎 *Dürüst değerlendirme: Segment-saat düzeyinde nadir kaza tahmini doğası gereği zordur; model gerçek ama **mütevazı** kaldıraç sağlar. Asıl değer göreli risk sıralaması + XAI + propagasyon (STGNN) + rotadadır. Rapor: `reports/baseline_metrics.md`.*
- [x] **Faz 4** — STGNN (Colab A100, risk propagasyonu)
  - **Gerçek A100 (NVIDIA A100-SXM4-80GB) eğitimi** (~328 s / 150 epoch, ~5 CU). Merkez koridor 6.725 segment, 911 gün, günlük.
  - Test (220 pozitif segment-gün, taban 1,79e-04): **STGNN PR-AUC 0,0300 (167,6× lift)** ≈ CatBoost 0,0298 (166,8×) — STGNN kıl payı önde; propagasyonun küçük ama gerçek katkısı.
  - Kod: `src/roadrisk/models/stgnn.py` (yerel), `notebooks/04_stgnn_colab.ipynb` + `notebooks/colab_full.py` (A100). Rapor: `reports/stgnn_vs_catboost.md`.
- [ ] **Faz 5** — SHAP açıklanabilirlik
- [ ] **Faz 6** — FastAPI serving
- [ ] **Faz 7** — Güvenli rota motoru
- [x] **Faz 8** — Frontend (Türkçe, Leaflet + replay)
  - Kontrol-odası estetiği (koyu tema, indigo kroma, yeşil→kırmızı risk rampası), tümüyle **Türkçe**.
  - 4 özellik canlı API'ye karşı doğrulandı: risk ısı haritası, zaman kaydırıcısı replay, segment→SHAP açıklama kartı, en hızlı vs en güvenli rota + trade-off.
- [x] **Faz 9** — Dokümantasyon & demo cilası (README, `DEMO_SCRIPT.md`, `Dockerfile`)

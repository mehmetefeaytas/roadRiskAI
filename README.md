<div align="center">

# 🛣️ RoadRisk AI

### Mekânsal-zamansal kaza + güvenlik riski platformu

**5 Kaliforniya bölgesi tek API'de — SF ve çevresi · LA merkez · Oakland · Sacramento · San Jose**

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![CatBoost](https://img.shields.io/badge/CatBoost-ML-FFCC00?logo=catboost&logoColor=black)](https://catboost.ai/)
[![PyTorch](https://img.shields.io/badge/STGNN-PyTorch-EE4C2C?logo=pytorch&logoColor=white)](https://pytorch.org/)
[![Leaflet](https://img.shields.io/badge/Harita-Leaflet-199900?logo=leaflet&logoColor=white)](https://leafletjs.com/)
[![Dürüstlük](https://img.shields.io/badge/Dürüstlük-GERÇEK%20%7C%20SİMÜLE%20%7C%20KURAL%20%7C%20VARSAYIM-8A2BE2)](#-gerçek-vs-simüle-vs-kural-tabanlı-dürüstlük-sözleşmesi)

<img src="docs/assets/v2-city.png" alt="RoadRisk AI — Şehir Güvenliği modu: segment riski, SHAP açıklaması ve suç katmanı" width="90%"/>

*Şehir Güvenliği modu — segment başına risk skoru, SHAP faktör dökümü ve tarihsel suç yoğunluk katmanı*

</div>

---

Geleneksel yol güvenliği analizi **reaktiftir**: bir noktada kazaların yıllarca birikmesini
bekler. RoadRisk AI **proaktif** alternatiftir — her ~100 m yol segmenti için kaza riskini
skorlar, **neden** riskli olduğunu açıklar (SHAP), belirsizliğini söyler ve bunu **karara**
çevirir: belediye için önceliklendirilmiş müdahale listesi, filo için çok-amaçlı rota,
sigorta için maruziyet-tabanlı fiyatlama.

## 📑 İçindekiler

- [Tek motor, üç müşteri](#-tek-motor-üç-müşteri)
- [Ekran görüntüleri](#-ekran-görüntüleri)
- [Mimari](#-mimari)
- [Metrikler](#-metrikler-gerçek-eğitimden)
- [Dürüstlük sözleşmesi](#-gerçek-vs-simüle-vs-kural-tabanlı-dürüstlük-sözleşmesi)
- [Güvenlik (suç) katmanı](#-güvenlik-suç-katmanı--filo-senaryosunun-kalbi)
- [Çok-amaçlı rota maliyeti](#-çok-amaçlı-rota-maliyeti-usd)
- [v4–v6 ürün yüzeyleri](#-v4v6--persona-ürünleştirme-doğal-dil-ve-rapor-motoru)
- [Kurulum & Çalıştırma](#%EF%B8%8F-kurulum--çalıştırma)
- [Docker ile Kurulum (ekip için önerilen)](#-docker-ile-kurulum-ekip-için-önerilen)
- [Çoklu bölge](#-bölge-değiştirme-kanıtlı--çoklu-şehir-suç-verisi)
- [Bilinen kısıtlar](#-bilinen-kısıtlar)
- [Ekip](#-ekip)

## 🎯 Tek motor, üç müşteri

| Persona | Soru | Teslimat |
|---|---|---|
| 🏛️ **Belediye / Vision Zero** (birincil) | "Sırada nereye, neden müdahale edelim?" | KSI-ağırlıklı Top-20 + emerging-risk rozeti + kural-tabanlı önlemler + backtest kanıtı + haftalık brifing + **müdahale simülasyonu (what-if)** |
| 🚚 **Yüksek değerli kargo filosu** (ikincil) | "Hangi rota, hangi saatte?" | Zaman+yakıt+kaza+**suç** maliyetini ($) minimize eden rota + kalkış-saati önerisi + **toplu teslimat planlama (50-500 durak)** |
| 🛡️ **Sigorta** (üçüncül) | "Bu adresin/rotanın maruziyeti ne? Hasar bağlamı?" | **Poliçe fiyatlama** (yıllık maruziyet → USD prim) + **hasar bağlamı** (yer-zaman risk persentili) — API + arayüz |

Arayüzde üst şeritte mod anahtarı: **Şehir Güvenliği | Filo Operasyonları | Sigorta**.

## 📸 Ekran görüntüleri

| | |
|:---:|:---:|
| <img src="docs/assets/v2-segment.png" alt="Tüm-şehir risk haritası ve SHAP segment kartı"/> | <img src="docs/assets/v2-fleet-tuned.png" alt="Filo modu — kalkış saati taraması"/> |
| **Tüm-şehir risk haritası** — 37.309 segment, canvas renderer, SHAP faktör dökümü | **Kalkış-saati taraması** — aynı rota için 12 saatlik maliyet eğrisi, en iyi kalkış önerisi |
| <img src="docs/assets/v3-sacramento.png" alt="Sacramento — çoklu bölge, KSI öncelik listesi"/> | <img src="docs/assets/v2-city-backtest.png" alt="Doğrulama paneli — rolling-origin backtest"/> |
| **Çoklu bölge** — 5 şehir tek süreçte, KSI-ağırlıklı Top-20 + YENİ RİSK rozeti | **Doğrulama paneli** — rolling-origin backtest, model vs klasik hotspot (dürüst kıyas) |

## 🏗 Mimari

```mermaid
flowchart LR
    A[CCRS Kazalar<br/>+ şiddet/KSI] --> M[Map-matching]
    P[SFPD Suç Olayları] --> CI[Suç Yoğunluk İndeksi<br/>12 zaman bandı]
    B[OSM Yol Grafı + POI<br/>okul/gece hayatı/lit/sinyal] --> M
    X[PeMS Trafik Hacmi] --> F
    C[Open-Meteo<br/>Arşiv + 48s Tahmin] --> F[Feature Tablosu]
    M --> F
    F --> D[CatBoost P-kaza<br/>+ belirsizlik bandı]
    F --> K[CatBoost KSI<br/>Tweedie]
    F --> E[STGNN propagasyon]
    D --> SH[SHAP] --> IV[Kural-tabanlı önlemler<br/>etiketli]
    K --> PR[Top-N Öncelik + emerging]
    D --> BT[Backtest vs klasik hotspot]
    D & CI --> RT[Çok-amaçlı rota $<br/>+ kalkış taraması]
    PR & BT & RT & SH --> API[FastAPI] --> UI[Şehir Güvenliği | Filo Ops | Sigorta]
    API --> NR[Narration LLM<br/>qwen2.5 · sayısal doğrulamalı]
    NR --> RP[Rapor Motoru<br/>HTML → PDF]
```

> 📚 Ayrıntılı bilgi tabanı: [`docs/wiki/`](docs/wiki/) — 110 sayfalık Obsidian uyumlu
> vault (33 kaynak modül, 22 varlık, 24 kavram, 14 mimari karar, 888 çapraz bağlantı).

## 📊 Metrikler (gerçek eğitimden)

*v3.1, genişletilmiş SF ağı: 37.309 segment*

| Metrik | Değer |
|---|---|
| Zamansal holdout PR-AUC (P-kaza, sıralama tasarımı) | **0.9400** (taban 0.162, lift 5.82×) |
| Mekânsal CV PR-AUC | 0.890 ± 0.083 (v2'de 0.758 ± 0.354 — belirgin iyileşme) |
| Belirsizlik bandı ampirik kapsamı | **1.00** (hedef ≥0.90; muhafazakâr) |
| KSI modeli (Tweedie) Spearman | 0.604; KSI-yakalama@%10 = 0.580 |
| Backtest (12 ay, Top-20/37.309): model kaza yakalama | **%26.1** (486× rastgele) |
| Backtest: klasik hotspot yakalama | **%29.1** (543×) — *hotspot hâlâ önde* |
| Suç modeli vs indeks (H1 2023) | PR-AUC 0.199 vs 0.174 — varsayılan servis indeks |

```mermaid
xychart-beta
    title "12 aylık backtest — Top-20 kaza yakalama %"
    x-axis ["Rastgele beklenti", "Model (CatBoost)", "Klasik hotspot (3 yıl)"]
    y-axis "Yakalama %" 0 --> 35
    bar [0.05, 26.1, 29.1]
```

> 🔎 **En önemli dürüst bulgu:** v0.2'nin segment-eşlenmiş negatif örneklemesi tüm-şehir
> sıralamasında modeli çökertmişti (yakalama %0.1 — backtest yakaladı, commit `dff673d`).
> Örnekleme `random` tasarıma çevrilip yeniden eğitildi → %44.2 (v2 şehir-içi ağı;
> v3.1 genişletilmiş ağda %26.1 — havuz büyüdü, oran düştü). Yine de salt "gelecek ay
> nerede kaza olur" sorusunda 3-yıllık kaza sayımı (klasik hotspot) hâlâ birkaç puan
> önde: modelin katma değeri koşul/zaman boyutu (saat, hava, kalkış planlama), tüm-ağ
> skoru ve açıklanabilirlik; ham mekânsal yakalamada değil. Satış hikâyesi buna göre
> kurulmalı — sayı masajlanmadı.
>
> **v5 kapatma deneyi (iki yaklaşım denendi, ikisi de ölçüldü):** Kök neden eksik özellik
> DEĞİL (geçmiş kaza sayımı zaten feature), eğitim hedefi (kalibre olasılık vs sıralama).
> **B1 — hotspot penceresi özelliği** (`hist_crash_1095d`): %26.05 → **%26.31** (+0.27 puan;
> açığı kapatmadı). **B2 — learning-to-rank** (CatBoost YetiRank): **%23.39** — daha kötü.
> Her iki değişiklik de production'a alınmadı; üretim modeli el değmeden bırakıldı.
> Bulgu gizlenmedi — dürüst duruş taze deneyle doğrulandı (`make backtest` ile yeniden üretilebilir).

## 🤝 Gerçek vs simüle vs kural-tabanlı (dürüstlük sözleşmesi)

Platformun her çıktısı kaynağına göre etiketlenir — **metrik uydurulmaz, sayı masajlanmaz**:

| Etiket | Kapsam |
|---|---|
| ✅ **GERÇEK** | CCRS kazaları (severity dahil), SFPD olayları, OSM graf + POI, Open-Meteo arşiv **ve** canlı 48s tahmini, PeMS istasyon hacimleri, tüm model metrikleri, SHAP katkıları, backtest gerçekleşmeleri, belirsizlik kapsam ölçümü |
| 🔄 **SİMÜLE** | "Gerçek zamanlı" = geçmiş replay (rozet: *Simüle gerçek zamanlı*). Gelecek = yalnız 48s tahmin penceresi. Akış altyapısı (Kafka/Spark/Triton) bilinçli kurulmadı |
| 📋 **KURAL-TABANLI** | Müdahale önerileri SHAP faktör ailesinden sabit kural tablosuyla türetilir (`source: "rule_based"`); hava uyarıları config eşikleriyle üretilir — tahmin modeli değil, mühendislik etüdünün yerine geçmez |
| ⚙️ **VARSAYIM** | Rota maliyetindeki zaman/yakıt birim fiyatları; sigorta primi taban+risk_yükü katsayıları (`config.yaml → pricing`, aktüeryal); şehir içi sokakların hacim profili |
| 📐 **GÖRELİ** | What-if simülasyonu (`/simulate`) ve KSI skoru karşı-olgu/yüzdelik farkı verir — **mutlak** önlenen kaza/can sayısı DEĞİLDİR; toplu rota sıralaması sezgiseldir (`nn_2opt`, optimal değil) |
| 🗣 **NARRATION** | Doğal dil özetleri yalnız gerçek model sayılarını yeniden ifade eden AI düzyazısıdır; **yeni sayı üretmez** (sayısal doğrulama filtresi, geçmezse deterministik metne düşülür) |

## 🚨 Güvenlik (suç) katmanı — filo senaryosunun kalbi

"Kaza az" rota tehlikeli mahalleden geçebilir. Yüksek güvenlikli taşımalar (değerli kargo,
konvoy) için **SFPD olay kayıtlarından** (163.617 gerçek, kategori-ağırlıklı olay,
2021-2023) zaman-bantlı bir **tarihsel suç yoğunluk indeksi** üretilir (12 bant: 6
saat-dilimi × hafta içi/sonu; Gauss kernel σ=150 m; bant içi yüzdelik 0-100).

> ⚠️ **Dürüstlük:** Bu katman bir tahmin modeli DEĞİLDİR; yöntem beyanı `/crime/meta`
> endpoint'indedir ve arayüzde "tarihsel indeks" etiketiyle gösterilir. Karşılaştırma
> için bir CatBoost suç tahmin modeli de eğitildi (`reports/crime_layer.md`) — varsayılan
> servis indekste kaldı.

## 💰 Çok-amaçlı rota maliyeti (USD)

```
kenar_maliyeti($) = zaman(dk)·c_time + km·(L/100km)/100·yakıt_fiyatı
                  + λ_kaza·(kaza_riski/100)·km + μ_suç·(suç_riski/100)·km
```

Kargo profilleri (`config.yaml → personas`): `standard` (λ=0.5, μ=0), `high_value`
(λ=3, **μ=6**, zırhlı araç yakıtı), `hazmat` (λ=10, μ=1.5). λ, μ ≥ 0 → maliyet riskte
monoton (property testli). Zaman/yakıt birim fiyatları **açık varsayımdır** (config),
model çıktısı değildir; UI bunu söyler.

## 🧩 v4–v6 — Persona ürünleştirme, doğal dil ve rapor motoru

Mevcut eğitilmiş modeller (retrain YOK) üç personaya dönük yeni yüzeylere bağlandı:

- 🏛️ **Kamu — müdahale simülasyonu (what-if)** `POST /simulate`: seçili segmentlerin
  hız limiti / yol tipi / şerit sayısını bellekte değiştirip modeli **karşı-olgu**
  (counterfactual) yeniden skorlar; ÖNCE/SONRA risk + KSI farkını döner. ⚠️ Skorlar
  **görelidir**; "önlenen kaza/can sayısı" gibi mutlak birim üretilmez (yanıt + UI beyanı).
- 🚚 **Filo — toplu rota planlama** `POST /route/batch`: depo + N durak (≤500) için
  maliyet matrisi → **en-yakın-komşu + 2-opt** sezgisel sıralama. `method: "nn_2opt"` —
  optimal tur **garanti edilmez** (beyan). `departure_scan` insan-okunur kalkış önerisi döner.
- 🛡️ **Sigorta — fiyatlama + hasar bağlamı** `POST /pricing/exposure`, `POST /pricing/claim`:
  yıllık **maruziyet** = segment risklerinin 192-noktalı temsili zaman ızgarasında
  zaman-ağırlıklı toplamı (gerçek modelden). Prim katsayıları **açık aktüeryal varsayımdır**.
- 🗣 **Doğal dil katmanı** (`product/narrate.py`, ollama / `qwen2.5:7b-instruct`): gerçek
  model sayılarını akıcı Türkçe düzyazıya çevirir — **hiçbir yeni sayı üretmeden**. Üç
  savunma hattı: kısıtlı prompt → sayısal doğrulama filtresi (`_validate_numbers`) →
  yeniden üretim + deterministik fallback. Varsayılan **KAPALI** (`ROADRISK_LLM_ENABLED=1`).
- 📄 **İstek-üzerine rapor motoru** (`product/reports.py`): her panel için zengin
  **standalone HTML rapor** (Yazdır→PDF). Türler: `route`, `batch`, `pricing`, `claim`,
  `simulate`, `segment`, `backtest`, `executive`, `compare`. `POST /report/render`
  sonucu **sunucuda yeniden hesaplar** (istemci sayısına güvenilmez) ve
  `reports/<bölge>/generated/` arşivine yazar (path-traversal korumalı).
- 🌦 **Ortak altyapı**: `GET /weather/alerts` (kural tabanlı), `GET /risk/{id}/monthly`
  (aylık trend), haftalık brifingde `@media print`. CHP canlı feed temporal tutarsızlık
  nedeniyle bilinçli kapsam dışı.

## ⚙️ Kurulum & Çalıştırma

```bash
make setup      # Python 3.11 venv + bağımlılıklar (uv)
make data       # kaza + yol + hava + suç (SFPD) verisi
make features   # modelleme tablosu (KSI + POI + exposure)
make train      # P(kaza) modeli + kalibrasyon + belirsizlik bantları
make train-ksi  # KSI (şiddet-ağırlıklı) öncelik modeli
make backtest   # rolling-origin: model vs klasik hotspot
make report     # haftalık belediye brifingi (HTML)
make serve      # API → http://127.0.0.1:8000/docs
make web        # arayüz → http://127.0.0.1:5500
```

**PeMS (exposure) manuel adımı:** pems.dot.ca.gov'da ücretsiz hesap açın, kimlik
bilgilerini `.env`'e yazın (`PEMS_USERNAME/PEMS_PASSWORD`). D4 `station_hour` aylık
dosyaları + istasyon metadata'sı `data/raw/pems/` altına indirilir (Clearinghouse);
`python -m roadrisk.data.exposure` profilleri üretir. Dosyalar yoksa hacim özniteliği
tabloya hiç girmez (etiketli config-off — sahte hacim üretilmez).

## 🐳 Docker ile Kurulum (ekip için önerilen)

Yerel Python/uv kurulumu gerektirmez — tek gereksinim
[Docker Desktop](https://www.docker.com/products/docker-desktop/) (macOS/Windows)
veya Docker Engine + Compose v2 (Linux).

### Hızlı başlangıç

```bash
git clone <repo-url> && cd roadRiskAI

# 1) İmajı build et (~5-10 dk, torch CPU wheel'i indirilir)
make docker-build          # veya: docker compose build

# 2a) data/ dizinin VARSA (bir ekip arkadaşından kopyaladıysan — önerilen):
make docker-up             # veya: docker compose up -d

# 2b) data/ dizinin YOKSA — konteyner içinde sıfırdan üret:
make docker-pipeline       # veri indir + öznitelik tablosu + model eğit (saatler sürer)
make docker-up
```

Açılan servisler:

| Servis | Adres | Ne yapar |
|---|---|---|
| `roadrisk-api` | http://127.0.0.1:8000/docs | FastAPI — risk, rota, fiyatlama, rapor uçları |
| `roadrisk-web` | http://127.0.0.1:5500 | Statik arayüz (nginx) — harita + üç persona paneli |

API konteyneri healthcheck'lidir; web arayüzü API sağlıklı olana kadar bekler.
İlk açılış bölge verilerini yüklediği için 1-2 dk sürebilir — `make docker-logs`
ile izlenebilir.

### Bilinmesi gerekenler

- **`data/` ve `models/` imaja gömülmez** — host'tan volume olarak bağlanır
  (`docker-compose.yml`). Veri/model güncellemesi rebuild gerektirmez; konteyneri
  yeniden başlatmak yeterlidir (`docker compose restart api`).
- **`models/` repodadır** (~6 MB, eğitilmiş artifact'lar) — clone sonrası eğitim
  gerekmez. Tek istisna STGNN grid önbelleği (`models/*.grid.npz`, ~76 MB):
  repoya girmez, ilk API açılışında `stgnn_weights.pt`'den otomatik yeniden
  üretilir (bu yüzden ilk açılış birkaç dakika uzayabilir).
- **`data/` git'te YOKTUR** (≈1,2 GB, bilinçli olarak ignore'lu). Yeni ekip üyesi
  ya `make docker-pipeline` ile üretir ya da mevcut bir üyeden `data/` dizinini
  kopyalar — ikincisi çok daha hızlıdır.
- **`.env` opsiyoneldir** (`cp .env.example .env`). Hiçbir değişken zorunlu
  değildir; PeMS kimlik bilgileri yalnızca exposure verisi indirmek için gerekir.
  Portları değiştirmek için: `API_PORT=8080 WEB_PORT=3000 docker compose up -d`.
- **Çoklu bölge:** `.env` içine `ROADRISK_REGIONS=san_francisco,los_angeles,...`
  yazıp `docker compose restart api` (bölgelerin veri + modeli mevcut olmalı).
- **Offline basemap (opsiyonel):** `web/tiles/*.pmtiles` varsa API `/tiles`
  altından sunar; yoksa arayüz ücretsiz OSM tile'larına düşer.
- **Doğal dil (narration) katmanı** varsayılan kapalıdır ve Ollama gerektirir.
  Konteynerden host'taki Ollama'ya erişmek için bölge yaml'ında
  `narration.base_url: http://host.docker.internal:11434` ayarlanır ve `.env`'e
  `ROADRISK_LLM_ENABLED=1` yazılır. Kapalıyken tüm metinler deterministik üretilir.
- **Linux notu:** `make docker-pipeline` konteyner içinde root çalışır (bind
  mount'lara yazabilmek için); üretilen dosyalar root sahipli olursa
  `sudo chown -R $USER data models` yeterlidir.
- **Geliştirme (hot-reload):** kod değişikliğinde imajı yeniden build etmek
  yerine `docker-compose.override.yml` ile `./src` bağlanıp `--reload` verilebilir;
  ekip üyeleri yerel geliştirme için `make setup + make serve` akışını da
  kullanabilir (Docker yalnızca çalıştırma katmanını standardize eder).

```mermaid
graph LR
    subgraph Host
        D[data/ ≈1.2GB]:::vol
        M[models/ ≈80MB]:::vol
        T[web/tiles/ opsiyonel]:::vol
        W[web/ statik dosyalar]:::vol
    end
    subgraph Docker
        API["roadrisk-api<br/>FastAPI :8000"]
        WEB["roadrisk-web<br/>nginx :5500"]
        PIPE["pipeline (profil)<br/>data→features→train"]
    end
    D --> API
    M --> API
    T --> API
    W --> WEB
    PIPE -. üretir .-> D
    PIPE -. üretir .-> M
    Tarayıcı((Tarayıcı)) --> WEB
    Tarayıcı --> API
    classDef vol fill:#f5f5f5,stroke:#999;
```

## 🌉 Bölge değiştirme (kanıtlı) + çoklu-şehir suç verisi

```bash
ROADRISK_REGION=los_angeles ROADRISK_MODELS_DIR=models/la make data features train
```

`config/regions/*.yaml` taban config üzerine derin-birleşir; veri/model yolları SF'den
izole edilir. LA koşu sonucu: `reports/region_swap_la.md`.

**Çoklu-bölge servis (v3):** API birden çok bölgeyi TEK süreçte sunar:

```bash
ROADRISK_REGIONS="san_francisco,los_angeles,oakland,sacramento,san_jose" make serve
```

İlk bölge birinceldir (geri uyumlu); arayüzde bölge seçici belirir, `GET /regions`
yetenekleri listeler (STGNN yalnız SF'de, suç katmanı bölgeye göre).

Suç katmanı **sağlayıcı-parametriktir** (`crime.field_map`). Doğrulanmış kaynaklar:

| Bölge | Suç kaynağı | Pencere kaydı | Şema farkı |
|---|---|---|---|
| San Francisco | SFPD Socrata `wg3w-h783` | 324.216 → ağırlıklı 163.617 | tek datetime + düz lat/lon |
| Los Angeles (Merkez) | LAPD Socrata `2nrs-mtv8` | 115.471 (genişletilmiş bbox) | `date_occ` + `time_occ` (HHMM) |
| Oakland (Merkez) | CrimeWatch Socrata `ppgh-7dqv` | 171.919 | GeoJSON Point (`location`) |
| Sacramento (Merkez) | **ArcGIS FeatureServer** (yıllık katmanlar) | 201.076 → ağırlıklı 31.540 | ~%43'ü kaynakta geometrisiz (etiketli) |
| San Jose (Merkez) | — (dürüstçe kapalı) | — | SJPD nokta koordinatı YAYINLAMAZ; uydurma koordinat üretilmez |

**Genişletilmiş alanlar (v3.1):** SF bölgesi güneye doğru Daly City, Colma, Brisbane,
South San Francisco ve San Bruno'nun kuzeyini; LA bölgesi Hollywood, Koreatown,
Silver Lake/Echo Park, Boyle Heights ve USC/Exposition Park'ı kapsar.
**Kapsam dürüstlüğü:** kaza verisi (CCRS) eyalet genelidir; suç verisi şehir polis
teşkilatının yetki alanıyla sınırlıdır. Bu alanlarda suç skoru 0 = "veri yok",
"güvenli" değil (`/crime/meta.coverage_note` ile beyan edilir).

**Banliyö suç verisi araştırması (2026-07, sonuç: eklenMEDİ — dürüst gerekçe):**
San Bruno / Daly City / Brisbane / Colma → CitizenRIMS portalı; koordinatlı gerçek veri
var ama retention yalnız ~son 1,5 yıl (San Bruno'da doğrulandı: Ocak 2023 = 1 kayıt).
Modelleme penceresi (2021-01 → 2023-06) bu retention'dan önce kaldığından temporal
tutarlılığı bozmadan katılamaz — bu alanlar suç katmanında "veri yok" olarak kalır.

## ⚡ Performans notları

- API yanıtları **gzip'li** (tüm-şehir GeoJSON 7,8 MB → ~0,6 MB tel üzerinde).
- `/segments` geometri önbelleği: koordinatlar ~1 m'ye yuvarlanır, bbox filtresi numpy
  maskesiyle; sıcak saat isteği ~0,3 s.
- Harita **canvas renderer** (27 bin SVG DOM düğümü yerine tek canvas) + %30 tamponlu
  bbox ve 250 ms debounce: küçük pan/zoom'lar hiç istek üretmez.
- Saatlik skor önbelleği (64 saat, bölge-başına) rota/hotspot/öncelik uçlarınca paylaşılır.
- **Yerel PMTiles basemap** (`make tiles`, bölge başına ~6-13 MB): varsa harita dış tile
  sağlayıcısına hiç çıkmaz (tam çevrimdışı). Atıf: © OpenStreetMap · Protomaps.

## 🔄 Canlı veri otomasyonu

`make update` üç kaynağı **pencere-sınırlı** (`date_end` aşılmaz) günceller: suç
(Socrata, idempotent artımlı), hava (Open-Meteo arşiv, ~5 gün gecikmeli), kazalar
(CCRS; pencere dışı yeni yıllar yalnız raporlanır — genişletme kararı insana aittir).

```cron
0 6 * * * cd /path/to/roadRiskAI && make update >> logs/update.log 2>&1
```

> ⚠️ **Dürüstlük:** otomatik retrain YAPILMAZ. Güncelleme yalnız veri parquet'lerini ve
> suç indeksini tazeler; modeller insan kararı olmadan yeniden eğitilmez.

## 🚧 Bilinen kısıtlar

- **Veri penceresi 2023-06-30'da biter** (CCRS raporlama gecikmesi); replay bu pencerede,
  ileriye dönük yalnız 48s tahmin penceresi vardır.
- **Belirsizlik bantları muhafazakârdır** (kapsam 1.00, hedef ≥0.90) — yöntem
  `uncertainty.py` docstring'inde; yeniden fit: `--refit-uncertainty`.
- **Exposure kabadır:** yalnız otoyol segmentleri (159) gerçek istasyon profiliyle
  eşleşir; şehir içi sokaklar yol-sınıfı ölçekli ağ ortalamasıdır (etiketli).
- **Klasik hotspot, ham mekânsal yakalamada hâlâ önde** (metrikler tablosu).
- **OSM `lit` kapsamı eksik:** etiketsiz segmentler `unknown` (uydurulmadı).
- **STGNN alt-graf ölçeğinde** (A100 benchmark: `reports/stgnn_vs_catboost.md`).
- **`visibility` yok:** ERA5 arşivi döndürmüyor; modelden çıkarıldı.
- **PDF brifing yerine HTML** (weasyprint sistem bağımlılıkları demo kurulumunu
  ağırlaştırdığından; HTML yazdırılabilir).

## 📚 Veri kaynakları & lisanslar

- **Kazalar:** California CCRS — [data.ca.gov](https://data.ca.gov) (loginsiz CSV).
- **Suç:** SFPD / LAPD / Oakland / Sacramento açık veri portalleri (loginsiz Socrata + ArcGIS).
- **Yollar + POI:** OpenStreetMap (`osmnx`) — ODbL. © OpenStreetMap katkıcıları.
- **Hava:** [Open-Meteo](https://open-meteo.com) arşiv + forecast — ücretsiz, anahtarsız.
- **Trafik hacmi:** Caltrans PeMS — ücretsiz hesap (manuel adım yukarıda).

## 🗺 İlerleme

- [x] v0.1 — Faz 0-9: veri, feature, CatBoost, STGNN (A100), SHAP, API, rota, arayüz, docs
- [x] v0.2 — model iyileştirme (Optuna, komşu propagasyon), STGNN servis, aydınlık UI
- [x] **v2 WP1-9** — suç katmanı, USD rota maliyeti + personalar, KSI (Tweedie), POI,
  PeMS exposure, belirsizlik bantları, 48s tahmin, backtest motoru + örnekleme bulgusu,
  kural-tabanlı önlemler, iki modlu arayüz, bölge değişimi (LA)
- [x] **v3 / v3.1** — çoklu-bölge API (5 şehir), PMTiles, Pareto rota, STGNN tüm-ağ,
  SF+LA alan genişletme + suç kapsam beyanı
- [x] **v4** — kamu what-if simülasyonu, filo toplu rota (NN+2-opt), sigorta fiyatlama +
  hasar bağlamı, hava uyarıları + aylık trend
- [x] **v5** — doğal dil narration katmanı (qwen2.5, sayısal doğrulamalı) + model
  iyileştirme deneyi (B1 + L2R ölçüldü, hotspot hâlâ önde — dürüstçe raporlandı)
- [x] **v6** — istek-üzerine rapor motoru (9 rapor türü, arşiv, yönetici brifingi)

## 👥 Ekip

| | Ekip üyesi |
|:---:|---|
| 🧑‍💻 | **Mehmet Efe Aytaş** |
| 🧑‍💻 | **Lokman** |
| 🧑‍💻 | **Sıla Saatli** |
| 🧑‍💻 | **Ramazan Bozkurt** |
| 🧑‍💻 | **Sümeyye Eliaçık** |

---

<div align="center">

*RoadRisk AI — sayı masajlamadan, etiketli dürüstlükle proaktif yol güvenliği.*

</div>

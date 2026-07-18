# RoadRisk AI

**Mekânsal-zamansal kaza + güvenlik riski platformu — 5 Kaliforniya bölgesi tek API'de
(SF ve çevresi, LA merkez, Oakland, Sacramento, San Jose)**

Geleneksel yol güvenliği analizi **reaktiftir**: bir noktada kazaların yıllarca birikmesini
bekler. RoadRisk AI **proaktif** alternatiftir — her ~100 m yol segmenti için kaza riskini
skorlar, **neden** riskli olduğunu açıklar (SHAP), belirsizliğini söyler ve bunu **karara**
çevirir: belediye için önceliklendirilmiş müdahale listesi, filo için çok-amaçlı rota.

## Tek motor, üç müşteri

| Persona | Soru | Teslimat |
|---|---|---|
| **Belediye / Vision Zero** (birincil) | "Sırada nereye, neden müdahale edelim?" | KSI-ağırlıklı Top-20 + emerging-risk rozeti + kural-tabanlı önlemler + backtest kanıtı + haftalık brifing + **müdahale simülasyonu (what-if)** |
| **Yüksek değerli kargo filosu** (ikincil) | "Hangi rota, hangi saatte?" | Zaman+yakıt+kaza+**suç** maliyetini ($) minimize eden rota + kalkış-saati önerisi + **toplu teslimat planlama (50-500 durak)** |
| **Sigorta** (üçüncül) | "Bu adresin/rotanın maruziyeti ne? Hasar bağlamı?" | **Poliçe fiyatlama** (yıllık maruziyet → USD prim) + **hasar bağlamı** (yer-zaman risk persentili) — API + arayüz |

Arayüzde üst şeritte mod anahtarı: **Şehir Güvenliği | Filo Operasyonları | Sigorta**.

## Güvenlik (suç) katmanı — filo senaryosunun kalbi

"Kaza az" rota tehlikeli mahalleden geçebilir. Yüksek güvenlikli taşımalar (değerli kargo,
konvoy) için **SFPD olay kayıtlarından** (163.617 gerçek, kategori-ağırlıklı olay,
2021-2023) zaman-bantlı bir **tarihsel suç yoğunluk indeksi** üretilir (12 bant: 6
saat-dilimi × hafta içi/sonu; Gauss kernel σ=150 m; bant içi yüzdelik 0-100).

> ⚠️ **Dürüstlük:** Bu katman bir tahmin modeli DEĞİLDİR; yöntem beyanı `/crime/meta`
> endpoint'indedir ve arayüzde "tarihsel indeks" etiketiyle gösterilir. Karşılaştırma
> için bir CatBoost suç tahmin modeli de eğitildi (`reports/crime_layer.md`) — varsayılan
> servis indekste kaldı.

## Çok-amaçlı rota maliyeti (USD)

```
kenar_maliyeti($) = zaman(dk)·c_time + km·(L/100km)/100·yakıt_fiyatı
                  + λ_kaza·(kaza_riski/100)·km + μ_suç·(suç_riski/100)·km
```

Kargo profilleri (`config.yaml → personas`): `standard` (λ=0.5, μ=0), `high_value`
(λ=3, **μ=6**, zırhlı araç yakıtı), `hazmat` (λ=10, μ=1.5). λ, μ ≥ 0 → maliyet riskte
monoton (property testli). Zaman/yakıt birim fiyatları **açık varsayımdır** (config),
model çıktısı değildir; UI bunu söyler.

## v4 — Persona ürünleştirme (yeni karar-destek yüzeyleri)

Mevcut eğitilmiş modeller (retrain YOK) üç personaya dönük dört yeni yüzeye bağlandı:

- **Kamu — müdahale simülasyonu (what-if)** `POST /simulate`: seçili segmentlerin
  hız limiti / yol tipi / şerit sayısını bellekte değiştirip modeli **karşı-olgu**
  (counterfactual) yeniden skorlar; ÖNCE/SONRA risk + KSI farkını döner. Feature
  çerçevesi runtime kurulur (`segments.parquet`'e dokunulmaz); kaza geçmişi + komşu
  propagasyonu değişmez. ⚠️ Skorlar **görelidir** (kalibre P(kaza) 0-100, KSI
  yüzdelik); "önlenen kaza/can sayısı" gibi **mutlak birim üretilmez** (yanıt + UI beyanı).
- **Filo — toplu rota planlama** `POST /route/batch`: depo + N durak (≤500) için tek
  `annotate_risk` + N+1 `single_source_dijkstra` (maliyet matrisi + gerçek yol) →
  **en-yakın-komşu + 2-opt** sezgisel sıralama. `method: "nn_2opt"` — optimal tur
  **garanti edilmez** (beyan). Ayrıca `departure_scan` insan-okunur kalkış önerisi döner.
- **Sigorta — fiyatlama + hasar bağlamı** `POST /pricing/exposure` (adres|rota|segment),
  `POST /pricing/claim`: yıllık **maruziyet** = segment risklerinin 192-noktalı temsili
  zaman ızgarasında (mevsim×gün×saat) zaman-ağırlıklı toplamı (gerçek modelden). Prim =
  `base_rate + risk_load · maruziyet · profil` — katsayılar `config.yaml → pricing`
  altında **açık aktüeryal varsayımdır** (modelden gelmez, `cost_model` deseni). Hasar
  bağlamı: yer-zamanın risk skoru + **ağ persentili** (gerçek dağılımdan) + belirsizlik bandı.
- **Ortak altyapı**: `GET /weather/alerts` (config eşikli **kural tabanlı** uyarı —
  tahmin modeli değil), `GET /risk/{id}/monthly` (aylık risk trendi, segment kartı
  mini-grafiği), haftalık brifingde `@media print` + "PDF olarak kaydet" (weasyprint
  eklenmez). **CHP canlı feed** temporal tutarsızlık nedeniyle bilinçli kapsam dışı.

## v5–v6 — Doğal dil (narration) + istek-üzerine rapor motoru

Yerel LLM (**ollama / `qwen2.5:7b-instruct`**, varsayılan `http://localhost:11434`) gerçek
model sayılarını akıcı Türkçe düzyazıya çevirir — **hiçbir yeni sayı üretmeden**.

- **Doğal dil katmanı** (`product/narrate.py`): üç savunma hattı ile dürüstlük programatik
  olarak zorlanır — (1) kısıtlı prompt (yalnız verilen sayılar, hesap yasak), (2) **sayısal
  doğrulama filtresi** `_validate_numbers` (çıktıdaki her sayı girdiden yuvarlama-toleranslı
  türetilebilmeli; aksi halde REDDEDİLİR), (3) doğrulama başarısızsa **yeniden üretim**
  (stokastik başıboş sayı için), sonrasında **graceful fallback** (deterministik metin).
  Bölümlü mod (`detail=True`): *Durum değerlendirmesi → Öne çıkan bulgular → Önerilen aksiyon*.
  `POST /narrate {kind, facts}` → `{text, source, fallback}`. Varsayılan **KAPALI**
  (`ROADRISK_LLM_ENABLED=1` ile açılır) → commit'li artifact'lar deterministik kalır.
- **İstek-üzerine rapor motoru** (`product/reports.py` + `templates/reports/*.j2`): her panel
  için zengin **standalone HTML rapor** (Yazdır→PDF, weasyprint yok). Türler: `route`, `batch`,
  `pricing`, `claim`, `simulate`, `segment`, `backtest`, `executive` (çok-modlu yönetici
  brifingi), `compare` (segment karşılaştırma). `POST /report/render {kind, params}` sonucu
  **sunucuda YENİDEN HESAPLAR** (istemci sayısına güvenilmez — dürüstlük), bölümlü doğal dil
  özetini ekler ve `reports/<bölge>/generated/` **arşivine** yazar. `GET /report/list` +
  `GET /report/open/{name}` (path-traversal korumalı). UI'da her sonuç kartında "📄 Rapor
  oluştur", öncelik panelinde "📄 Yönetici brifingi" + "🗂 Rapor arşivi", segment kartında
  "⊕ Karşılaştırmaya ekle" düğmeleri.
- **NARRATION etiketi (yeni):** AI ile yazılmış düzyazı, yalnız gerçek sayıları yeniden ifade
  eder; rozet + dürüstlük eki her raporda görünür. LLM kapalıyken bölümlü deterministik özete
  düşülür (rapor yine tam çıkar).

## Mimari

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
    PR & BT & RT & SH --> API[FastAPI] --> UI[Şehir Güvenliği | Filo Ops]
```

## Gerçek vs simüle vs kural-tabanlı (dürüstlük sözleşmesi)

- **GERÇEK:** CCRS kazaları (severity dahil), SFPD olayları, OSM graf + POI, Open-Meteo
  arşiv **ve** canlı 48s tahmini, PeMS istasyon hacimleri, tüm model metrikleri, SHAP
  katkıları, backtest gerçekleşmeleri, belirsizlik kapsam ölçümü.
- **SİMÜLE (etiketli):** "Gerçek zamanlı" = geçmiş replay (rozet: *Simüle gerçek
  zamanlı*). Gelecek = yalnız 48s tahmin penceresi (rozet: *Tahmin (48 saat)*).
  Akış altyapısı (Kafka/Spark/Triton) bilinçli kurulmadı.
- **KURAL-TABANLI (etiketli):** Müdahale önerileri SHAP faktör ailesinden sabit kural
  tablosuyla türetilir; API'de `source: "rule_based"`, arayüzde "kural" rozeti.
  Hava uyarıları (`/weather/alerts`) config eşikleriyle üretilir — tahmin modeli değil.
  Model çıktısı değildir, mühendislik etüdünün yerine geçmez.
- **VARSAYIM (etiketli):** Rota maliyetindeki zaman/yakıt birim fiyatları; sigorta primi
  taban+risk_yükü katsayıları (`config.yaml → pricing`, aktüeryal); şehir içi sokakların
  hacim profili (aşağıda).
- **GÖRELİ (etiketli):** What-if simülasyonu (`/simulate`) ve KSI skoru karşı-olgu/
  yüzdelik farkı verir — **mutlak** önlenen kaza/can sayısı DEĞİLDİR (kalibre aktüeryal
  veri olmadan uydurulmaz); toplu rota sıralaması sezgiseldir (`nn_2opt`, optimal değil).
- **NARRATION (etiketli):** Doğal dil özetleri (`/narrate`, raporlar) yalnız gerçek model
  sayılarını yeniden ifade eden AI düzyazısıdır; **yeni sayı üretmez** (çıktı sayısal
  doğrulama filtresinden geçer, geçmezse deterministik metne düşülür).

## Metrikler (gerçek eğitimden — v3.1, genişletilmiş SF ağı: 37.309 segment)

| Metrik | Değer |
|---|---|
| Zamansal holdout PR-AUC (P-kaza, sıralama tasarımı) | **0.9400** (taban 0.162, lift 5.82×) |
| Mekânsal CV PR-AUC | 0.890 ± 0.083 (genişletilmiş ağda belirgin iyileşme; v2'de 0.758 ± 0.354) |
| Belirsizlik bandı ampirik kapsamı | **1.00** (hedef ≥0.90; muhafazakâr — 3-parça split + genişletme kalibrasyonu) |
| KSI modeli (Tweedie) Spearman | 0.604; KSI-yakalama@%10 = 0.580 |
| Backtest (12 ay, Top-20/37.309): model kaza yakalama | **%26.1** (486× rastgele) |
| Backtest: klasik hotspot yakalama | **%29.1** (543×) — *hotspot hâlâ önde* |
| Suç modeli vs indeks (H1 2023) | PR-AUC 0.199 vs 0.174 — varsayılan servis indeks |

> Not: v2 (yalnız şehir içi, 27.633 segment) metrikleri git geçmişinde ve
> `reports/` altında korunur; Top-20 yakalama yüzdeleri ağ büyüyünce doğal
> olarak düşer (aynı 20 segment daha büyük havuzdan seçilir) — sayılar
> karşılaştırılırken segment havuzu birlikte okunmalıdır.

> 🔎 **En önemli dürüst bulgu:** v0.2'nin segment-eşlenmiş negatif örneklemesi tüm-şehir
> sıralamasında modeli çökertmişti (yakalama %0.1 — backtest yakaladı, commit dff673d).
> Örnekleme `random` tasarıma çevrilip yeniden eğitildi → %44.2 (v2 şehir-içi ağı;
> v3.1 genişletilmiş ağda %26.1 — havuz büyüdü, oran düştü). Yine de salt "gelecek ay
> nerede kaza olur" sorusunda 3-yıllık kaza sayımı (klasik hotspot) hâlâ birkaç puan
> önde: modelin katma değeri koşul/zaman boyutu (saat, hava, kalkış planlama), tüm-ağ
> skoru ve açıklanabilirlik; ham mekânsal yakalamada değil. Satış hikâyesi buna göre
> kurulmalı — sayı masajlanmadı.
>
> **v5 kapatma deneyi (bu açığı kapatmak için iki yaklaşım denendi, ikisi de ölçüldü):**
> Kök neden analizi eksik özellik DEĞİL: geçmiş kaza sayımı zaten feature
> (`hist_crash_count` tüm-zaman + 7/30/90/365 gün + komşu propagasyonu). Sorun eğitim
> hedefi (kalibre olasılık vs sıralama). İki deney:
> - **B1 — hotspot penceresi özelliği:** `hist_crash_1095d` (hotspot'un tam 3-yıl
>   penceresi) feature olarak eklendi → model yakalama %26.05 → **%26.31** (+0.27 puan;
>   hotspot ile örtüşme 13.2→14.5). Küçük ve gerçek ama açığı (−2.8 puan) KAPATMADI.
> - **B2 — learning-to-rank:** CatBoost YetiRank (group=gün, relevance=kaza sayısı,
>   P(kaza) modeline paralel) → yakalama **%23.39** — sınıflandırıcıdan da hotspot'tan
>   da DAHA KÖTÜ.
>
> Sonuç: ne özellik mühendisliği ne de L2R, 3-yıllık hotspot'u ham mekânsal yakalamada
> geçti. Her iki değişiklik de production'a alınmadı (gürültü seviyesi/negatif); üretim
> modeli el değmeden bırakıldı. Bulgu gizlenmedi — dürüst duruşu taze deneyle doğruluyor.
> (Deney betiği oturum scratchpad'inde; `make backtest` ile yeniden üretilebilir.)

## Kurulum & Çalıştırma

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

## Bölge değiştirme (kanıtlı) + çoklu-şehir suç verisi

```bash
ROADRISK_REGION=los_angeles ROADRISK_MODELS_DIR=models/la make data features train
```
`config/regions/*.yaml` taban config üzerine derin-birleşir; veri/model yolları SF'den
izole edilir. LA koşu sonucu: `reports/region_swap_la.md`.

**Çoklu-bölge servis (v3):** API birden çok bölgeyi TEK süreçte sunar:

```bash
ROADRISK_REGIONS="san_francisco,los_angeles,oakland,sacramento,san_jose" make serve
```
İlk bölge birinceldir (region parametresiz istekler ona gider — geri uyumlu);
arayüzde üst şeritte bölge seçici belirir, `GET /regions` yetenekleri listeler
(STGNN yalnız SF'de, suç katmanı bölgeye göre). Yüklenemeyen bölge loglanıp atlanır.

Suç katmanı **sağlayıcı-parametriktir** (`crime.field_map`): her şehrin açık veri şeması
farklı olsa da aynı indeks pipeline'ı çalışır. Doğrulanmış kaynaklar (hepsi loginsiz Socrata):

| Bölge | Suç kaynağı | Pencere kaydı | Şema farkı |
|---|---|---|---|
| San Francisco | SFPD Socrata `wg3w-h783` | 324.216 → ağırlıklı 163.617 | tek datetime + düz lat/lon |
| Los Angeles (Merkez) | LAPD Socrata `2nrs-mtv8` | 115.471 (genişletilmiş bbox, temizlik sonrası) | `date_occ` + `time_occ` (HHMM) |
| Oakland (Merkez) | CrimeWatch Socrata `ppgh-7dqv` | 171.919 | GeoJSON Point (`location`) |
| Sacramento (Merkez) | **ArcGIS FeatureServer** (yıllık katmanlar) | 201.076 → ağırlıklı 31.540 | epoch dışı str datetime; kayıtların ~%43'ü kaynakta geometrisiz (etiketli) |
| San Jose (Merkez) | — (dürüstçe kapalı) | — | SJPD nokta koordinatı YAYINLAMAZ (yalnız adres-blok); uydurma koordinat üretilmez |

Beş bölgenin tümü eğitilmiş modellerle servis edilir (`/regions`); San Jose kaza-riski
bölgesidir (suç katmanı kapalı, arayüzde düğme gizlenir).

**Genişletilmiş alanlar (v3.1):** SF bölgesi güneye doğru Daly City, Colma, Brisbane,
South San Francisco ve San Bruno'nun kuzeyini; LA bölgesi Downtown'a ek olarak
Hollywood, Koreatown, Silver Lake/Echo Park, Boyle Heights ve USC/Exposition Park'ı
kapsar. **Kapsam dürüstlüğü:** kaza verisi (CCRS) eyalet genelidir ve tüm alanı kapsar;
suç verisi ise şehir polis teşkilatının yetki alanıyla sınırlıdır — SFPD şehir dışı
banliyöleri, LAPD ise şehir-dışı cepleri KAPSAMAZ. Bu alanlarda suç skoru 0 görünür;
bu "veri yok" demektir, "güvenli" değil. Not `/crime/meta.coverage_note` ile API'den
beyan edilir ve arayüzde gösterilir. LA doğu sınırı bilinçli olarak Indiana St'te
tutuldu: ötesi (East LA) LAPD değil LASD yetki alanıdır.

**Banliyö suç verisi araştırması (2026-07-18, sonuç: eklenMEDİ — dürüst gerekçe):**
Genişletilen banliyölerin (Daly City, Colma, Brisbane, South San Francisco, San Bruno
ve LA'daki Vernon cebi) polis teşkilatları için suç kaynakları tek tek araştırıldı.
Bulgular:
- **San Bruno, Daly City, Brisbane, Colma, SMC Sheriff** → hepsi **CitizenRIMS** canlı
  şeffaflık portalı. Koordinatlı gerçek olay verisi var, ama retention yalnızca
  **~son 1,5 yıl**: San Bruno'da doğrulandı — 2025-01'den itibaren ~1500 kayıt/ay,
  ama tüm 2023 için toplam yalnız birkaç artık kayıt (Ocak 2023 = 1). Modelleme
  penceremiz (2021-01 → 2023-06) bu retention'dan ÖNCE kaldığı için o dönemde veri yok.
- **South San Francisco** → yalnızca ALPR/drone şeffaflık panosu; olay-düzeyi suç verisi
  yayınlamıyor.
- **Vernon (LA)** → yalnızca FBI özet istatistiği; nokta koordinatı yok.

Mevcut 2025-2026 banliyö verisini 2021-2023 geçmiş replay'ine katmak temporal tutarlılığı
ve dürüstlük sözleşmesini bozardı (platformun kaza verisi dahil her şeyi 2021-2023).
Bu nedenle bu alanlar suç katmanında "veri yok" olarak kalır (kullanıcı kararı).

## Performans notları

- API yanıtları **gzip'li** (tüm-şehir GeoJSON 7,8 MB → ~0,6 MB tel üzerinde).
- `/segments` geometri önbelleği: koordinatlar ~1 m'ye yuvarlanır, bbox filtresi numpy
  maskesiyle; sıcak saat isteği ~0,3 s.
- Harita **canvas renderer** kullanır (27 bin SVG DOM düğümü yerine tek canvas) +
  %30 tamponlu bbox ve 250 ms debounce: küçük pan/zoom'lar hiç istek üretmez.
- Saatlik skor önbelleği (64 saat, bölge-başına) rota/hotspot/öncelik uçlarınca paylaşılır.
- **Yerel PMTiles basemap** (`make tiles` → `web/tiles/<bölge>.pmtiles`, bölge başına
  ~6-13 MB): varsa harita dış tile sağlayıcısına HİÇ çıkmaz (tam çevrimdışı);
  yoksa raster zinciri (OSM→Esri→Carto) devrededir. Atıf: © OpenStreetMap · Protomaps.

## Canlı veri otomasyonu

`make update` (`python -m roadrisk.data.update`) üç kaynağı **pencere-sınırlı**
(`date_end` aşılmaz) günceller:

- **Suç (Socrata):** parquet'teki son kayıttan SONRAKİ olaylar çekilir (`>` filtresi →
  idempotent, mükerrer eklenmez); yeni kayıt geldiyse suç yoğunluk indeksi yeniden kurulur.
- **Hava (Open-Meteo arşiv):** son saatten `min(date_end, bugün−5 gün)` tarihine kadar ek
  saatlik satırlar eklenir (arşiv ~5 gün gecikmeli yayımlanır).
- **Kazalar (CCRS):** pencere içi eksik yıl CSV'leri indirilir (cache'li); pencere dışı
  yeni yıl kaynakları yalnız RAPORLANIR — pencere genişletme kararı insana aittir
  (raporlama gecikmesi analizi gerekir).

Crontab örneği (her gün 06:00):

```cron
0 6 * * * cd /path/to/roadRiskAI && make update >> logs/update.log 2>&1
```

> ⚠️ **Dürüstlük:** otomatik retrain YAPILMAZ. Güncelleme yalnız veri parquet'lerini ve
> suç indeksini tazeler; modelleme tablosu, P(kaza)/KSI modelleri ve skorlar insan kararı
> olmadan yeniden üretilmez/eğitilmez.

## Bilinen kısıtlar

- **Veri penceresi 2023-06-30'da biter** (CCRS raporlama gecikmesi); replay bu pencerede,
  ileriye dönük yalnız 48s tahmin penceresi vardır.
- **Belirsizlik bantları muhafazakârdır (kapsam 1.00, hedef ≥0.90):** bimodal skor
  dağılımı için sabit-genişlik binler + ayar diliminde genişletme kalibrasyonu + %30
  değerlendirme-gürültüsü payı kullanılır; bin sayısı az olduğundan kapsam 0.8/1.0
  granülerdir ve güvenli taraf seçilir. Yöntem `uncertainty.py` docstring'inde;
  yeniden fit: `python -m roadrisk.models.baseline --refit-uncertainty`.
- **Exposure kabadır:** yalnız otoyol segmentleri (159) gerçek istasyon profiliyle eşleşir;
  şehir içi sokaklar yol-sınıfı ölçekli ağ ortalamasıdır (`source="class_profile"` her
  satırda etiketli).
- **Klasik hotspot, ham mekânsal yakalamada hâlâ önde** (yukarıdaki tablo).
- **OSM `lit` kapsamı eksik:** etiketsiz segmentler `unknown` (uydurulmadı).
- **STGNN alt-graf ölçeğinde** (merkez koridor; A100 benchmark raporu
  `reports/stgnn_vs_catboost.md`, servis edilen yerel eğitimli örnektir).
- **`visibility` yok:** ERA5 arşivi döndürmüyor; modelden çıkarıldı.
- **PDF brifing yerine HTML:** weasyprint sistem bağımlılıkları demo kurulumunu
  ağırlaştırdığından bağımsız HTML tercih edildi (yazdırılabilir).

## Veri kaynakları & lisanslar

- **Kazalar:** California CCRS — [data.ca.gov](https://data.ca.gov) (loginsiz CSV).
- **Suç:** SFPD Incident Reports 2018-Present — [DataSF](https://data.sfgov.org)
  Socrata API (loginsiz).
- **Yollar + POI:** OpenStreetMap (`osmnx`) — ODbL. © OpenStreetMap katkıcıları.
- **Hava:** [Open-Meteo](https://open-meteo.com) arşiv + forecast — ücretsiz, anahtarsız.
- **Trafik hacmi:** Caltrans PeMS — ücretsiz hesap (manuel adım yukarıda).

## İlerleme

- [x] v0.1 — Faz 0-9: veri, feature, CatBoost, STGNN (A100), SHAP, API, rota, arayüz, docs
- [x] v0.2 — model iyileştirme (Optuna, komşu propagasyon), STGNN servis, aydınlık UI
- [x] **v2 WP1** — SFPD suç katmanı (tarihsel indeks, 12 bant) + `/crime/meta` beyanı
- [x] **v2 WP2** — genelleştirilmiş USD rota maliyeti + kargo personaları (monotonluk testli)
- [x] **v2 WP3** — suç tahmin modeli + indeks kıyası (`reports/crime_layer.md`)
- [x] **v2 WP4** — KSI hedefi (Tweedie), POI, PeMS exposure, belirsizlik bantları
- [x] **v2 WP5** — 48s gerçek hava tahmini modu + kalkış-saati taraması
- [x] **v2 WP6** — backtest motoru + örnekleme tasarım bulgusu ve düzeltmesi
- [x] **v2 WP7** — kural-tabanlı önlemler + KSI Top-N + haftalık brifing
- [x] **v2 WP8** — iki modlu arayüz (Şehir Güvenliği | Filo Operasyonları)
- [x] **v2 WP9** — bölge değişimi (LA), insurance notebook, dokümantasyon
- [x] **v3 / v3.1** — çoklu-bölge API (5 şehir), PMTiles, Pareto rota, STGNN tüm-ağ,
  SF+LA alan genişletme + suç kapsam beyanı
- [x] **v4/K1** — kamu müdahale simülasyonu (what-if, karşı-olgu skorlama; göreli)
- [x] **v4/F1** — filo toplu rota planlama (NN+2-opt sezgisel) + kalkış önerisi
- [x] **v4/S1** — sigorta poliçe fiyatlama + hasar bağlamı (API + arayüz)
- [x] **v4/O1** — hava uyarıları (kural), aylık risk trendi, PDF (print) — CHP feed kapsam dışı

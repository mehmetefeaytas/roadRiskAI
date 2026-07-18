# Suç Katmanı — Tarihsel İndeks vs Tahmin Modeli (WP3)

- Bölge: San Francisco, California | Veri aralığı: 2021-01-01–2023-06-30
- Zamansal holdout: eğitim < 2023-01-01, test H1 2023 (2023-01-01 – 2023-07-01)
- Eğitim satırı: 692,944 | Test satırı: 171,742

## Yöntem özeti

| | Tarihsel indeks (`crime_index`) | Tahmin modeli (`crime_model`) |
|---|---|---|
| Ne yapar | Geçmiş olayların kategori-ağırlıklı Gauss kernel yoğunluğunun bant içi yüzdelik sırası (0-100) | CatBoost sınıflandırıcı: P(saat içinde >=1 ağırlıklı olay) |
| Zaman çözünürlüğü | 12 bant (6 saat dilimi × hafta içi/sonu) | Saatlik |
| Girdi | Yalnız geçmiş olay konum/zamanları | Zamansal + yol + sızıntı-güvenli suç geçmişi pencereleri + komşu suç (kaza/hava GİRMEZ) |
| İddia | Tahmin DEĞİL, tarihsel yoğunluk beyanı | Gerçek tahmin modeli |

Her iki yöntem de AYNI test satırları (H1 2023) üzerinde skorlanmıştır; indeksin skoru satırın `(segment_id, bant)` çiftindeki `crime_density` değeridir.

## Test metrikleri (H1 2023, aynı satırlar)

| Metrik | Model (CatBoost) | İndeks (tarihsel yoğunluk) |
|---|---|---|
| PR-AUC | 0.1991 | 0.1741 |
| PR-AUC / taban (lift) | 1.19x | 1.04x |
| ROC-AUC | 0.5540 | 0.5137 |
| Taban pozitif oranı | 0.1677 | 0.1677 |

Segment-düzeyi Spearman (test segmentlerinde ort. model skoru vs ort. indeks yoğunluğu): **rho = -0.011** (p=3.96e-01, n=6032). Yorum için aşağıdaki dürüst değerlendirmeye bakınız.

## Dürüst değerlendirme

Bu test kesitinde **model indeksi geçti** (PR-AUC 0.1991 vs 0.1741; lift 1.19x vs 1.04x). Fark büyük ölçüde sızıntı-güvenli suç geçmişi pencerelerinden gelir: model, aynı segmentin YAKIN geçmişteki olay temposunu görürken indeks yalnızca tüm dönemin ortalama yoğunluğunu görür. Yine de mutlak ayrım gücü mütevazıdır (model ROC-AUC 0.5540): segment + günün-saati dağılımı eşlenmiş bu örnekleme tasarımında geriye kalan öğrenilebilir sinyal (tarih/tempo dinamiği) sınırlıdır.

Önemli örnekleme uyarısı: negatifler pozitiflerin **segment + günün-saati** dağılımına eşlenerek örneklendiği için "hangi segment" sinyalinin büyük kısmı bu karşılaştırmada bilinçli olarak nötrleştirilmiştir. İndeksin asıl gücü (kronik mekânsal kümelenme) bu tasarımda kısmen görünmez; indeksin satır düzeyinde ayrımı çoğunlukla bant (saat dilimi × hafta içi/sonu) farklarından gelir. Bu nedenle satır-düzeyi PR-AUC tek başına "indeks işe yaramaz" anlamına gelmez.

Segment-düzeyi Spearman korelasyonu pratikte sıfırdır (rho=-0.011, n=6032 segment). Bu, iki yöntemin çeliştiği anlamına GELMEZ: örnekleme tasarımı segment kimlik sinyalini nötrleştirdiği için modelin bu satırlardaki segment-ortalama skoru kronik yoğunluğu izlemek zorunda değildir — model yakın-geçmiş TEMPOYU, indeks KRONİK seviyeyi ölçer; iki eksen bu kesitte bağımsız çıkmıştır.

## Neden varsayılan olarak İNDEKS servis ediliyor?

- **Dürüst beyan:** indeks bir olasılık iddia etmez; "geçmişte burada, bu saat bandında yoğun olay kaydedildi" der. UI/API etiketi bunu açıkça belirtir (`/crime/meta`). Model çıktısı ise kalibrasyon, izleme ve yeniden eğitim disiplini gerektiren bir olasılıktır.
- **Basitlik ve kararlılık:** indeks deterministiktir, sürüm/deploy yükü yoktur ve rota maliyetinde bant bazlı O(1) sorgulanır.
- **Etik temkin:** suç verisi raporlama yanlılığı taşır; "tahmin" olarak sunmak yanlılığı otorite kazandırarak büyütebilir. Tarihsel indeks bu iddiayı bilinçli olarak sınırlar.
- Model çıktısını servis etmek isteyen kurulumlar için `config.yaml` içindeki **`crime.serve_model: true`** bayrağı ayrılmıştır (varsayılan `false`); eğitilmiş model `models/crime_catboost.cbm` olarak hazırdır.

## v3 opsiyonu

- Suç modelini kaza modeliyle ortak bir çok-görevli (multi-task) STGNN gövdesinde birleştirmek: segment grafı üzerinde mekânsal yayılım + saatlik dinamik; suç ve kaza başları ayrı kalibre edilir.
- İndeks + model hibrit skoru (ör. indeks tabanı üzerine modelin kısa-vadeli sapma düzeltmesi) ve karar eşiklerinin persona bazında ayarlanması.
- Karşılaştırmayı segment-dengeli negatif örnekleme ile tekrarlayıp indeksin kronik-mekânsal gücünü de ayrıca ölçmek.

## Dürüstlük notları

- Tüm sayılar bu depoda eğitilmiş gerçek modelden ve gerçek SFPD verisinden gelir; hiçbir metrik elle yazılmamıştır (üreten kod: `src/roadrisk/models/crime_model.py`).
- `hist_crime_*` ve `neigh_crime_30d` sayaçları t'den KESİNLİKLE önceki olayları sayar (testle doğrulanır: `tests/test_crime_model.py`).
- Kaza ve hava verisi bu modele bilinçli olarak GİRMEZ; katmanlar ortogonal tutulur.

## Servis modu (v3 / M2 — model artık servise BAĞLANABİLİR)

`crime.serve_model: true` yapıldığında API, indeks yerine CatBoost suç modelini
servis eder (`CrimeModelService`: saatlik tüm-segment tahmini → yüzdelik 0-100,
saat önbelleğiyle ~0,6 s/saat). `/crime/meta` yöntemi `catboost_model` olarak
beyan eder; arayüz etiketi otomatik "Suç tahmini (model)" olur.

**Dürüst kıyas (SF, 2023-02-15):** model servis skorları ile indeks arasında
şehir-geneli Spearman **−0,10 (gece) / −0,22 (öğlen)**; top-100 kesişimi
**3/100 ve 2/100**. Neden: model segment-EŞLENMİŞ negatiflerle eğitildi
(koşullu soru için doğru tasarım) — tüm-şehir SIRALAMASI bu tasarımın dağılım
dışıdır (kaza modelindeki backtest bulgusunun birebir aynısı). Bu yüzden:

- **Varsayılan `serve_model: false` KALIYOR** — rota maliyetine giren suç
  sinyali için kronik mekânsal yoğunluğu doğru temsil eden indeks kullanılır.
- Model servis modu, `random` örneklemeli bir suç-model yeniden eğitimi
  yapılmadan AÇILMAMALIDIR (v4 adayı); bu kısıt koda değil bu rapora ve
  README'ye yazılmıştır — sayı masajlanmadı.

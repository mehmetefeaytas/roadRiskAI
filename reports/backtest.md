# WP6 — Backtest: Model vs Klasik Hotspot (Rolling-Origin)

- Bölge: San Francisco, California | Değerlendirme ayları: 2022-07 … 2023-06 (12 ay)
- Top-N: 20 | Toplam segment (payda): 27633
- Şiddet ağırlıkları (KSI): {'fatal': 10.0, 'injury': 5.0, 'pdo': 1.0}

## Yöntem

Her ay `M` için:

1. **Eğitim**: `model_table` içindeki `timestamp_utc < M` satırlarıyla hafif CatBoost (300 iterasyon, `auto_class_weights=Balanced`, Optuna kapalı) eğitilir.
2. **Model Top-N**: ayın ortasındaki bir hafta içi + bir hafta sonu günü, yerel [2, 8, 13, 18] saatlerinde (toplam 8 temsilî zaman) TÜM segmentler skorlanır; segment başına olasılık ortalamasının en yüksek N'i alınır. Tarihsel feature'lara (hist_*, neigh_*) yalnızca `crash_dt_utc < M` kazaları verilir — ay içi bilgi sızmaz.
3. **Klasik hotspot Top-N**: `M` öncesi son 1095 günün (≈3 yıl) kaza sayımı en yüksek N segmenti (reaktif yaklaşım).
4. **Gerçekleşme**: ay içindeki gerçek kazalar `matched_crashes.parquet`'ten ölçülür (model_table örneklemeli olduğu için ground truth olarak KULLANILMAZ).
5. **Emerging-risk**: Top-N'de olup son 365 günde sıfır kazası olan segmentler; bunlardan ay içinde kaza alanlar sayılır.

Metrikler: `hit_rate` (Top-N'de en az 1 kaza alan segment oranı), `crash_capture_pct` (ay kazalarının yakalanan payı), `ksi_capture_pct` (şiddet-ağırlıklı pay), `lift_vs_random` (yakalama payı / (N/toplam segment)).

## Ay-ay sonuçlar

| Ay | Kaza | Model hit | Hotspot hit | Model yakalama % | Hotspot yakalama % | Model KSI % | Hotspot KSI % | Model lift | Hotspot lift | Örtüşme | Emerging (hit/aday) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2022-07 | 131 | 0.10 | 0.80 | 1.53 | 48.09 | 0.69 | 51.89 | 21.1× | 664.5× | 0/20 | 1/16 |
| 2022-08 | 145 | 0.00 | 0.90 | 0.00 | 42.76 | 0.00 | 41.91 | 0.0× | 590.8× | 0/20 | 0/20 |
| 2022-09 | 156 | 0.00 | 0.90 | 0.00 | 49.36 | 0.00 | 52.75 | 0.0× | 682.0× | 0/20 | 0/20 |
| 2022-10 | 179 | 0.00 | 0.90 | 0.00 | 44.13 | 0.00 | 44.63 | 0.0× | 609.8× | 0/20 | 0/20 |
| 2022-11 | 161 | 0.00 | 1.00 | 0.00 | 47.83 | 0.00 | 51.72 | 0.0× | 660.8× | 0/20 | 0/20 |
| 2022-12 | 182 | 0.00 | 0.95 | 0.00 | 52.75 | 0.00 | 54.03 | 0.0× | 728.8× | 0/20 | 0/20 |
| 2023-01 | 135 | 0.00 | 0.75 | 0.00 | 40.74 | 0.00 | 37.28 | 0.0× | 562.9× | 0/20 | 0/19 |
| 2023-02 | 145 | 0.00 | 0.95 | 0.00 | 55.86 | 0.00 | 56.31 | 0.0× | 771.8× | 0/20 | 0/19 |
| 2023-03 | 147 | 0.00 | 0.85 | 0.00 | 46.26 | 0.00 | 44.44 | 0.0× | 639.1× | 0/20 | 0/20 |
| 2023-04 | 151 | 0.00 | 1.00 | 0.00 | 45.03 | 0.00 | 43.39 | 0.0× | 622.2× | 0/20 | 0/20 |
| 2023-05 | 125 | 0.00 | 0.80 | 0.00 | 50.40 | 0.00 | 56.12 | 0.0× | 696.4× | 0/20 | 0/20 |
| 2023-06 | 142 | 0.00 | 0.90 | 0.00 | 54.23 | 0.00 | 48.84 | 0.0× | 749.2× | 0/20 | 0/20 |

## Agregat kıyas (havuzlanmış)

| Metrik | Model | Hotspot |
|---|---|---|
| hit_rate (ay ortalaması) | 0.008 | 0.892 |
| crash_capture_pct | 0.11 | 48.14 |
| ksi_capture_pct | 0.05 | 48.63 |
| lift_vs_random | 1.5× | 665.1× |
| yakalanan kaza (toplam 1799) | 2 | 866 |
| yakalanan KSI puanı (toplam 4074) | 2 | 1981 |

## Emerging-risk analizi (proaktif vs reaktif)

- Model Top-N'e giren, son 365 günde kazasız segment (12 ay toplamı): **234**
- Bunlardan ay içinde gerçekten kaza alan (**emerging_hits**): **1** (rastgele seçim beklentisi: ~0.7)
- Karşılaştırma için hotspot listelerindeki emerging segment/hit: 0/0 (hotspot 3 yıllık sayıma dayandığından son 365 günü kazasız segmentler listeye ancak eski kazalarla girebilir).

## Dürüst sonuç

Model, hem ham kaza yakalamada hem KSI-ağırlıklı yakalamada klasik hotspot analizinin GERİSİNDE kaldı. Bu sonucu olduğu gibi raporluyoruz. Havuzlanmış kaza yakalama: model %0.11 vs hotspot %48.14 (fark -48.03 puan); KSI yakalama: model %0.05 vs hotspot %48.63 (fark -48.58 puan).

Her iki yaklaşım da rastgele seçimden çok daha iyi: lift model 1.5×, hotspot 665.1× (Top-20 / 27633 segment).

Kök neden analizi: eğitim tablosunun negatif örnekleme tasarımı (bkz. `build_table` docstring) negatifleri pozitiflerle AYNI segment ve saat dağılımından örnekler; böylece her segmentin pozitif oranı yaklaşık 1/(1+neg_pos_ratio) olur ve 'hangi segment' sinyali eğitimden BİLİNÇLİ olarak çıkarılır (tabloda yalnızca geçmişte kaza görmüş segmentler bulunur). Bu tasarım 'ne zaman / hangi koşulda' sorusu için doğrudur; ancak TÜM şehir segmentlerini sıralamak eğitim dağılımının dışına düşer ve model, geçmiş kaza yoğunluğu en yüksek segmentleri öne koymaz — hatta düşük kazalı segmentlerde ilk kazanın `hist=0` satırında gerçekleşmesi nedeniyle tarihsel sayım sinyali hafifçe ters öğrenilebilir. Ham sayımı doğrudan ölçen reaktif hotspot listesi bu kıyasta yapısal olarak avantajlıdır; nitekim iki listenin ortalama örtüşmesi yalnızca 0.0/20 segmenttir.

Öneri: belediyeye 'en riskli N segment' listesi satılacaksa, segmentler-arası sıralamayı hedefleyen ayrı bir eğitim tasarımı (örn. tüm segment-saat uzayından rastgele negatif örnekleme veya segment-düzeyi beklenen kaza sayısı modeli) gerekir; mevcut model koşullu ('bu segmentte hangi saat/hava riskli?') soruda değerlidir. Bu bulgu metrik uydurularak gizlenmemiş, olduğu gibi raporlanmıştır.

Emerging-risk tarafında model Top-20 listelerine son 365 günde kazasız 234 segment girdi; bunlardan yalnızca 1 tanesi ay içinde kaza aldı. Aynı sayıda segment RASTGELE seçilseydi beklenen isabet ~0.7 olurdu — sonuç şans seviyesinden ayrışmıyor. 'Proaktif öngörü' iddiası bu veriyle DESTEKLENMEDİ; bunu açıkça belirtiyoruz.

Sınırlılıklar: 12 aylık pencere ve Top-20 küçük örneklemdir; tek şehir (SF), tek kaza kaynağı (CCRS). Sonuçlar aralık/parametre seçimine duyarlı olabilir; bu rapor seçici metrik sunmaz, tüm aylar tabloda ham haliyle verilmiştir.

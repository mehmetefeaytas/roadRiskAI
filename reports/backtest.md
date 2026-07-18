# WP6 — Backtest: Model vs Klasik Hotspot (Rolling-Origin)

- Bölge: San Francisco ve Çevresi, California | Değerlendirme ayları: 2022-07 … 2023-06 (12 ay)
- Top-N: 20 | Toplam segment (payda): 37309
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
| 2022-07 | 218 | 0.80 | 0.85 | 27.98 | 30.73 | 27.24 | 29.07 | 522.0× | 573.3× | 14/20 | 0/0 |
| 2022-08 | 257 | 0.80 | 0.95 | 24.12 | 25.68 | 23.00 | 22.46 | 450.0× | 479.1× | 12/20 | 0/0 |
| 2022-09 | 269 | 0.90 | 0.90 | 26.39 | 29.74 | 28.62 | 32.03 | 492.4× | 554.8× | 14/20 | 0/0 |
| 2022-10 | 310 | 0.80 | 0.90 | 21.94 | 26.45 | 17.65 | 23.28 | 409.2× | 493.4× | 11/20 | 0/0 |
| 2022-11 | 281 | 0.90 | 1.00 | 23.13 | 26.69 | 22.28 | 25.03 | 431.5× | 497.9× | 12/20 | 0/0 |
| 2022-12 | 343 | 0.85 | 1.00 | 26.24 | 28.86 | 24.33 | 26.30 | 489.5× | 538.4× | 15/20 | 0/0 |
| 2023-01 | 228 | 0.60 | 0.75 | 20.18 | 24.56 | 16.80 | 22.66 | 376.4× | 458.2× | 13/20 | 0/0 |
| 2023-02 | 226 | 0.80 | 0.90 | 30.09 | 34.07 | 28.69 | 31.27 | 561.3× | 635.6× | 14/20 | 0/0 |
| 2023-03 | 229 | 0.85 | 0.85 | 28.38 | 30.57 | 25.73 | 26.69 | 529.5× | 570.2× | 13/20 | 0/0 |
| 2023-04 | 234 | 0.90 | 1.00 | 26.92 | 29.06 | 24.66 | 26.41 | 502.2× | 542.1× | 14/20 | 0/0 |
| 2023-05 | 200 | 0.65 | 0.80 | 27.50 | 31.00 | 26.44 | 31.34 | 513.0× | 578.3× | 14/20 | 0/0 |
| 2023-06 | 219 | 0.80 | 0.85 | 32.42 | 34.70 | 31.69 | 33.40 | 604.8× | 647.4× | 12/20 | 0/0 |

## Agregat kıyas (havuzlanmış)

| Metrik | Model | Hotspot |
|---|---|---|
| hit_rate (ay ortalaması) | 0.804 | 0.896 |
| crash_capture_pct | 26.05 | 29.13 |
| ksi_capture_pct | 24.36 | 27.07 |
| lift_vs_random | 485.9× | 543.4× |
| yakalanan kaza (toplam 3014) | 785 | 878 |
| yakalanan KSI puanı (toplam 7421) | 1808 | 2009 |

## Emerging-risk analizi (proaktif vs reaktif)

- Model Top-N'e giren, son 365 günde kazasız segment (12 ay toplamı): **0**
- Bunlardan ay içinde gerçekten kaza alan (**emerging_hits**): **0** (rastgele seçim beklentisi: ~0.0)
- Karşılaştırma için hotspot listelerindeki emerging segment/hit: 0/0 (hotspot 3 yıllık sayıma dayandığından son 365 günü kazasız segmentler listeye ancak eski kazalarla girebilir).

## Dürüst sonuç

Model, hem ham kaza yakalamada hem KSI-ağırlıklı yakalamada klasik hotspot analizinin GERİSİNDE kaldı. Bu sonucu olduğu gibi raporluyoruz. Havuzlanmış kaza yakalama: model %26.05 vs hotspot %29.13 (fark -3.09 puan); KSI yakalama: model %24.36 vs hotspot %27.07 (fark -2.71 puan).

Her iki yaklaşım da rastgele seçimden çok daha iyi: lift model 485.9×, hotspot 543.4× (Top-20 / 37309 segment).

Kök neden analizi: eğitim tablosunun negatif örnekleme tasarımı (bkz. `build_table` docstring) negatifleri pozitiflerle AYNI segment ve saat dağılımından örnekler; böylece her segmentin pozitif oranı yaklaşık 1/(1+neg_pos_ratio) olur ve 'hangi segment' sinyali eğitimden BİLİNÇLİ olarak çıkarılır (tabloda yalnızca geçmişte kaza görmüş segmentler bulunur). Bu tasarım 'ne zaman / hangi koşulda' sorusu için doğrudur; ancak TÜM şehir segmentlerini sıralamak eğitim dağılımının dışına düşer ve model, geçmiş kaza yoğunluğu en yüksek segmentleri öne koymaz — hatta düşük kazalı segmentlerde ilk kazanın `hist=0` satırında gerçekleşmesi nedeniyle tarihsel sayım sinyali hafifçe ters öğrenilebilir. Ham sayımı doğrudan ölçen reaktif hotspot listesi bu kıyasta yapısal olarak avantajlıdır; nitekim iki listenin ortalama örtüşmesi yalnızca 13.2/20 segmenttir.

Öneri: belediyeye 'en riskli N segment' listesi satılacaksa, segmentler-arası sıralamayı hedefleyen ayrı bir eğitim tasarımı (örn. tüm segment-saat uzayından rastgele negatif örnekleme veya segment-düzeyi beklenen kaza sayısı modeli) gerekir; mevcut model koşullu ('bu segmentte hangi saat/hava riskli?') soruda değerlidir. Bu bulgu metrik uydurularak gizlenmemiş, olduğu gibi raporlanmıştır.

Model Top-N listeleri tamamen yakın geçmişte kazası olan segmentlerden oluştu (emerging segment yok): model bu yapılandırmada büyük ölçüde tarihsel sayımı yeniden üretiyor. Proaktiflik iddiası bu backtest'te kanıtlanamadı.

Sınırlılıklar: 12 aylık pencere ve Top-20 küçük örneklemdir; tek şehir (SF), tek kaza kaynağı (CCRS). Sonuçlar aralık/parametre seçimine duyarlı olabilir; bu rapor seçici metrik sunmaz, tüm aylar tabloda ham haliyle verilmiştir.

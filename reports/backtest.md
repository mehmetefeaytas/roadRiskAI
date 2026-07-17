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
| 2022-07 | 131 | 0.80 | 0.80 | 45.04 | 48.09 | 49.14 | 51.89 | 622.3× | 664.5× | 15/20 | 0/0 |
| 2022-08 | 145 | 0.80 | 0.90 | 39.31 | 42.76 | 39.52 | 41.91 | 543.1× | 590.8× | 15/20 | 0/0 |
| 2022-09 | 156 | 0.75 | 0.90 | 42.31 | 49.36 | 44.93 | 52.75 | 584.5× | 682.0× | 16/20 | 0/0 |
| 2022-10 | 179 | 0.85 | 0.90 | 40.22 | 44.13 | 37.23 | 44.63 | 555.7× | 609.8× | 16/20 | 0/0 |
| 2022-11 | 161 | 0.95 | 1.00 | 44.10 | 47.83 | 47.29 | 51.72 | 609.3× | 660.8× | 16/20 | 0/0 |
| 2022-12 | 182 | 0.80 | 0.95 | 48.35 | 52.75 | 46.45 | 54.03 | 668.1× | 728.8× | 15/20 | 0/0 |
| 2023-01 | 135 | 0.70 | 0.75 | 39.26 | 40.74 | 36.59 | 37.28 | 542.4× | 562.9× | 16/20 | 0/0 |
| 2023-02 | 145 | 0.90 | 0.95 | 53.79 | 55.86 | 55.29 | 56.31 | 743.2× | 771.8× | 15/20 | 0/0 |
| 2023-03 | 147 | 0.75 | 0.85 | 44.90 | 46.26 | 42.54 | 44.44 | 620.3× | 639.1× | 17/20 | 0/0 |
| 2023-04 | 151 | 0.85 | 1.00 | 38.41 | 45.03 | 41.36 | 43.39 | 530.7× | 622.2× | 13/20 | 0/0 |
| 2023-05 | 125 | 0.70 | 0.80 | 45.60 | 50.40 | 46.76 | 56.12 | 630.0× | 696.4× | 15/20 | 0/0 |
| 2023-06 | 142 | 0.85 | 0.90 | 49.30 | 54.23 | 47.98 | 48.84 | 681.1× | 749.2× | 13/20 | 0/0 |

## Agregat kıyas (havuzlanmış)

| Metrik | Model | Hotspot |
|---|---|---|
| hit_rate (ay ortalaması) | 0.808 | 0.892 |
| crash_capture_pct | 44.19 | 48.14 |
| ksi_capture_pct | 44.43 | 48.63 |
| lift_vs_random | 610.6× | 665.1× |
| yakalanan kaza (toplam 1799) | 795 | 866 |
| yakalanan KSI puanı (toplam 4074) | 1810 | 1981 |

## Emerging-risk analizi (proaktif vs reaktif)

- Model Top-N'e giren, son 365 günde kazasız segment (12 ay toplamı): **0**
- Bunlardan ay içinde gerçekten kaza alan (**emerging_hits**): **0** (rastgele seçim beklentisi: ~0.0)
- Karşılaştırma için hotspot listelerindeki emerging segment/hit: 0/0 (hotspot 3 yıllık sayıma dayandığından son 365 günü kazasız segmentler listeye ancak eski kazalarla girebilir).

## Dürüst sonuç

Model, hem ham kaza yakalamada hem KSI-ağırlıklı yakalamada klasik hotspot analizinin GERİSİNDE kaldı. Bu sonucu olduğu gibi raporluyoruz. Havuzlanmış kaza yakalama: model %44.19 vs hotspot %48.14 (fark -3.95 puan); KSI yakalama: model %44.43 vs hotspot %48.63 (fark -4.20 puan).

Her iki yaklaşım da rastgele seçimden çok daha iyi: lift model 610.6×, hotspot 665.1× (Top-20 / 27633 segment).

Kök neden analizi: eğitim tablosunun negatif örnekleme tasarımı (bkz. `build_table` docstring) negatifleri pozitiflerle AYNI segment ve saat dağılımından örnekler; böylece her segmentin pozitif oranı yaklaşık 1/(1+neg_pos_ratio) olur ve 'hangi segment' sinyali eğitimden BİLİNÇLİ olarak çıkarılır (tabloda yalnızca geçmişte kaza görmüş segmentler bulunur). Bu tasarım 'ne zaman / hangi koşulda' sorusu için doğrudur; ancak TÜM şehir segmentlerini sıralamak eğitim dağılımının dışına düşer ve model, geçmiş kaza yoğunluğu en yüksek segmentleri öne koymaz — hatta düşük kazalı segmentlerde ilk kazanın `hist=0` satırında gerçekleşmesi nedeniyle tarihsel sayım sinyali hafifçe ters öğrenilebilir. Ham sayımı doğrudan ölçen reaktif hotspot listesi bu kıyasta yapısal olarak avantajlıdır; nitekim iki listenin ortalama örtüşmesi yalnızca 15.2/20 segmenttir.

Öneri: belediyeye 'en riskli N segment' listesi satılacaksa, segmentler-arası sıralamayı hedefleyen ayrı bir eğitim tasarımı (örn. tüm segment-saat uzayından rastgele negatif örnekleme veya segment-düzeyi beklenen kaza sayısı modeli) gerekir; mevcut model koşullu ('bu segmentte hangi saat/hava riskli?') soruda değerlidir. Bu bulgu metrik uydurularak gizlenmemiş, olduğu gibi raporlanmıştır.

Model Top-N listeleri tamamen yakın geçmişte kazası olan segmentlerden oluştu (emerging segment yok): model bu yapılandırmada büyük ölçüde tarihsel sayımı yeniden üretiyor. Proaktiflik iddiası bu backtest'te kanıtlanamadı.

Sınırlılıklar: 12 aylık pencere ve Top-20 küçük örneklemdir; tek şehir (SF), tek kaza kaynağı (CCRS). Sonuçlar aralık/parametre seçimine duyarlı olabilir; bu rapor seçici metrik sunmaz, tüm aylar tabloda ham haliyle verilmiştir.

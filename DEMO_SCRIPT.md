# RoadRisk AI — Demo Anlatımı (3–4 dakika)

> Hazırlık: `make serve` (API, :8000) ve `make web` (arayüz, :5500) çalışıyor olsun.
> Tarayıcıda `http://127.0.0.1:5500` açık. Model eğitilmiş olmalı (`make train`).

## 0. Açılış (20 sn)
> "Geleneksel yol güvenliği **reaktiftir** — bir noktada kazaların yıllarca
> birikmesini bekler. RoadRisk AI **proaktif** alternatif: her ~100 m yol segmenti
> için, dört sinyali (yol geometrisi, canlı hava, geçmiş kazalar, zaman) tek modelde
> birleştirip gerçek zamanlı risk skoru üretir, **nedenini açıklar** ve **en güvenli
> rotayı** önerir."

- Ekranı göster: San Francisco yol ağı, yeşil→kırmızı **risk ısı haritası** olarak.
- Sağ üstteki **"Simüle gerçek zamanlı · geçmiş replay"** rozetini işaret et:
  > "Dürüst olalım: akış altyapısını (Kafka/Spark) kurmadık. Gerçek geçmiş veriyi
  > aynı analitik pipeline'dan zaman kaydırıcısıyla yeniden oynatıyoruz. Model ve
  > metrikler tümüyle gerçek."

## 1. Zaman replay (40 sn)
- Alt şeritteki **▶ Oynat**'a bas. Harita farklı zaman dilimlerinde yeniden renkleniyor.
- Hız düğmesiyle (6s/adım → 1g/adım) ilerlemeyi değiştir.
> "Kaydırıcı 2021–2023 dönemini tarıyor. Her adımda o saatin hava + zaman koşullarıyla
> risk yeniden hesaplanıyor — sanki canlıymış gibi."

## 2. Segment → NEDEN (Açıklanabilir YZ) (50 sn)
- Kırmızıya yakın bir segmente **tıkla**. Sağ panelde risk göstergesi + **SHAP faktör
  çubukları** açılır.
> "Model %78 dedi — ama asıl değer **neden**: %70 geçmiş kaza yoğunluğu, %16 segment
> uzunluğu, %13 son 30 gündeki olaylar. Kırmızı çubuk riski artıran, yeşil azaltan
> faktör. Bu, kara-kutu değil; şehir mühendisinin aksiyon alabileceği bir açıklama."

## 3. Güvenli rota (60 sn)
- Üstte **Rota** sekmesine geç. Haritada **başlangıç** ve **varış** için iki nokta tıkla.
- **Rota bul**'a bas. İki çizgi çıkar: indigo (en hızlı) ve yeşil (en güvenli).
> "Google Maps sadece en hızlıyı verir. Biz kenar ağırlığına riski katıyoruz:
> `w = süre × (1 + λ × risk)`. Sonuç: en güvenli rota, X% daha az risk maruziyeti
> için sadece birkaç saniye/dakika fazladan. Karar vericinin görebileceği bir denge."

## 4. Kapanış — modeller (30 sn)
> "Altta iki gerçek model var: **CatBoost** baseline (segment-saat, PR-AUC ~0,21,
> taban orana göre ~1,3× kaldıraç — nadir olay için dürüst bir sonuç) ve **STGNN**
> (Colab A100'de eğitildi) riskin komşu segmentlere **yayılmasını** modelliyor. Tümü
> gerçek CCRS + OpenStreetMap + Open-Meteo verisiyle."
- Bölge değiştirilebilir: `config.yaml`'da bbox + tarih → başka bir ABD şehri.

## Vurgulanacak dürüstlük noktaları
- Simüle olan: sadece "gerçek zamanlı" akış (replay ile taklit). Etiketli.
- Gerçek olan: veri, modeller, SHAP açıklamaları, rota — hepsi.
- Bilinen kısıt: kaza verisi 2023-06'ya kadar tam (CCRS raporlama gecikmesi);
  `visibility` ERA5 arşivinde yok, modelden çıkarıldı.

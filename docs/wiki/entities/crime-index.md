---
title: CrimeIndex
category: entity
tags: [suc, indeks, kernel-yogunluk, yuzdelik, goreli]
date: 2026-07-18
status: active
---

# CrimeIndex

## Nedir
`features/crime_index.py` içindeki `CrimeIndex`, suç katmanının VARSAYILAN uygulamasıdır. Geçmiş polis olaylarının kategori-ağırlıklı, zaman-bantlı (6 saat dilimi × hafta içi/sonu = 12 bant) Gauss kernel yoğunluğunu hesaplar ve bant içi yüzdelik sıraya (0–100) çevirir. Bir tahmin modeli DEĞİLDİR — geçmiş yoğunluğun GÖRELİ beyanıdır.

## Neden önemli
Suç verisi raporlama yanlılığı taşır; "tahmin" olarak sunmak yanlılığı otorite kazandırarak büyütebilir. İndeks bilinçli olarak sınırlı bir iddia yapar ("burada bu saatte yoğun olay kaydedildi"), deterministiktir ve rota maliyetinde bant bazlı O(1) sorgulanır.

## Anahtar noktalar
- `risk`, `risk_by_segment`, `meta` arayüzünü sunar; `/crime/meta` yöntem beyanı buradan gelir.
- Yetki alanı dışı segmentlerde skor 0 görünür — bu "güvenli" değil "veri yok" demektir (coverage_note ile beyan).
- `crime_density` değeri backtest karşılaştırmasında model skoruyla aynı test satırları üzerinde ölçülür.

## Geçtiği kaynaklar
- [[sources/code/models-crime_model]]
- [[sources/code/api-main]]

## İlgili
- [[entities/crime-model-service]]
- [[concepts/suc-indeksi]]
- [[decisions/suc-katmani-indeks-varsayilan]]

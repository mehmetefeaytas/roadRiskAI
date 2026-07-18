---
title: Suç indeksi
category: concept
tags: [suc, indeks, kernel, GÖRELİ, dürüstlük]
date: 2026-07-18
status: active
---

# Suç indeksi

## Tanım
Suç indeksi bir TAHMİN modeli değildir: geçmiş suç olaylarının kategori-ağırlıklı Gauss kernel yoğunluğunun, zaman bantları içindeki yüzdelik sırasıdır (0–100, GÖRELİ). "Geçmişte burada, bu saat bandında yoğun olay kaydedildi" der; bir olasılık iddia etmez.

## RoadRisk'te nasıl kullanılıyor
İndeks 12 bant (6 saat dilimi × hafta içi/sonu) üzerinde `crime_density` taşır; rota maliyetinde bant bazlı O(1) sorgulanır. `crime_model.py` bu indeksi gerçek bir CatBoost tahmin modeliyle AYNI test satırlarında kıyaslar (dürüstlük). Servis varsayılanı `crime.serve_model: false`, yani API/rota indeksi kullanır. Kernel parametreleri config'ten (`kernel_sigma_m=150`, `cutoff_m=450`). DÜRÜSTLÜK: suç verisi çoğu şehirde yalnız polis yetki alanını kapsar; bbox yetki alanından genişse kapsam dışı segmentlerde indeks 0 görünür — bu "güvenli" değil "veri yok" demektir (KURAL/kapsam beyanı, `/crime/meta` ve `coverage_note` ile duyurulur).

## Anahtar noktalar
- Skor GÖRELİdir (yüzdelik sıra), mutlak olasılık değil.
- Kapsam dışı = "veri yok", "güvenli" değil.
- Etik temkin: "tahmin" olarak sunmak raporlama yanlılığını büyütebilir.

## Kaynaklar
- [[sources/code/models-crime_model]]
- [[sources/code/config]]

## İlgili
- [[entities/crime-index]]
- [[decisions/suc-katmani-indeks-varsayilan]]

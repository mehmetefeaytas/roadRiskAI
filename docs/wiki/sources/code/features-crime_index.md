---
title: features/crime_index.py — zaman-bantlı suç yoğunluk indeksi
category: source
tags: [feature-engineering, faz2, suc-indeksi, kernel-density, gorece-percentile, durustluk]
source: raw/code/features-crime_index.py
date: 2026-07-18
status: active
---

# features/crime_index.py — zaman-bantlı suç yoğunluk indeksi

## TL;DR

Segment başına **0-100 göreli** suç riski indeksi üretir. **DÜRÜSTLÜK: bu bir tahmin modeli
DEĞİLDİR** — geçmiş SFPD olay kayıtlarının kategori-ağırlıklı, zaman-bantlı **Gauss kernel
yoğunluğunun bant içi YÜZDELİK SIRASIDIR** ([[concepts/suc-indeksi]], GÖRELİ). Zaman ekseni
**6 saat-dilimi × hafta içi/sonu = 12 bant** ile modellenir (gece/gündüz ve hafta sonu
farkları indekse taşınır). `CrimeIndex` servisi bellekte bant→(segment→risk) sözlüğü tutup
O(1) sorgu verir; `meta()` yöntemi API'nin `/crime/meta` üzerinden yöntemi açıkça beyan
etmesini sağlar. Bu katman varsayılan olarak indeks modunda çalışır — ayrı bir olasılık
modeli değil ([[decisions/suc-katmani-indeks-varsayilan]]).

## Ana sorumluluklar

- **Bant tanımı:** `HOUR_BANDS` altı saat-dilimi (`00-06, 06-10, 10-16, 16-19, 19-22, 22-24`)
  × hafta içi (`wd`) / hafta sonu (`we`); `band_of` / `_band_keys` / `all_bands` ile 12 bant.
- **İndeks üretimi (`build_crime_index`):** segment merkezlerini ve suç noktalarını metrik CRS'e
  (`EPSG:32610`, UTM 10N) taşır, olayları banda böler, bant başına kernel yoğunluğu + yüzdelik
  hesaplar, `processed/crime_index.parquet` yazar (kolonlar: `segment_id, band, crime_density,
  crime_risk`).
- **Saf çekirdek (`kernel_density_by_band`):** bant başına, cutoff içindeki olayların
  `w · exp(-d²/2σ²)` katkı toplamı (`cKDTree.query_ball_point`) → yoğunluk; ardından bant içi
  `rankdata` ile 0-100 yüzdelik. Ağ/dosya olmadan test edilebilir saf fonksiyon.
- **Servis (`CrimeIndex`):** parquet'ten yükler (`load`, dosya yoksa `None`), yerel zamana göre
  banttan segment riskini verir (`risk`, `risk_by_segment`), yöntem beyanı üretir (`meta`).

## Tasarım ve kararlar

- **Tahmin modeli değil, tarihsel indeks:** yöntem `historical_density_index`; `meta()`
  açıkça "olasılık ifade etmez" der, UI etiketi "Suç yoğunluğu (tarihsel indeks)". Suç modeli
  risk modeline ortogonal tutulur (bkz. [[decisions/suc-katmani-indeks-varsayilan]]).
- **Yalnız yoğunluğu >0 olanlar sıralanır:** yüzdelik yalnız `density > 0` segmentlere
  uygulanır; olay olmayan segmentler taban yüzdelik yerine **0** alır. Böylece "hiç olay yok"
  segmentleri yapay bir orta değere yükselmez.
- **`coverage_note` dürüstlük notu:** veri sağlayıcının yetki alanı bölge bbox'ından darsa
  kapsam dışı segmentlerde `0 = "veri yok"` demektir, "güvenli" değil; not `meta()` çıktısına
  eklenir.
- **Gauss kernel parametreleri config'ten:** `sigma_m = cfg.crime.kernel_sigma_m`,
  `cutoff_m = cfg.crime.cutoff_m`; kategori ağırlığı olay tablosundaki `weight` kolonundan.
- **Zaman bandı sinyali:** 12 bant, gece hayatı bölgelerinin gece bandında yükselmesi gibi
  zaman-bağımlı farkları indekse taşır.

## Öne çıkan entity'ler

- `build_crime_index(cfg=None)` — segment × bant indeksini üretir, `crime_index.parquet` yazar.
- `kernel_density_by_band(...)` — saf Gauss kernel yoğunluğu + bant içi yüzdelik hesabı.
- `CrimeIndex` (dataclass) — `by_band` sözlüğü + `coverage_note`; `load`, `risk`,
  `risk_by_segment`, `meta`, `_band_map`.
- `band_of(ts_local)` / `_band_keys(...)` / `all_bands()` — bant anahtarı üretimi.
- Sabitler: `HOUR_BANDS`, `_METRIC_CRS = "EPSG:32610"`, `CRIME_INDEX_PARQUET`.

## Gotcha / dikkat

- **`crime_risk` mutlak değil, GÖRELİ:** 0-100 bant içi persentildir; iki bölge veya iki bant
  arasında doğrudan karşılaştırılamaz.
- **Bilinmeyen segment → 0:** `risk(...)` haritada olmayan segment veya kapsam dışı için `0`
  döndürür; bu "risk yok" değil "veri yok" olabilir — `coverage_note` bunu beyan eder.
- **`cfg.crime` zorunlu:** `build_crime_index` içinde `cfg.crime is None` ise `ValueError`
  ("suç katmanı kapalı"); `CrimeIndex.load` parquet yoksa `None` (katman graceful kapalı).
- **Yerel zaman dönüşümü:** `_band_map` zaman damgasını `America/Los_Angeles`'a çevirir;
  bant seçimi yerel saate göredir, UTC'ye göre değil.

## Kaynaklar

- [[sources/code/features-crime_index]] — bu sayfanın kaynağı (`raw/code/features-crime_index.py`).

## İlgili

- [[entities/crime-index]]
- [[sources/code/data-crime]] · [[sources/code/models-crime_model]]
- [[concepts/suc-indeksi]]
- [[decisions/suc-katmani-indeks-varsayilan]]

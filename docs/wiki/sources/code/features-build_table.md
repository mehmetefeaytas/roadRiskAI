---
title: features/build_table.py — Faz 2 öznitelik mühendisliği
category: source
tags: [feature-engineering, faz2, model-table, negatif-ornekleme, sizinti-guvenligi, parite]
source: raw/code/features-build_table.py
date: 2026-07-18
status: active
---

# features/build_table.py — Faz 2 öznitelik mühendisliği

## TL;DR

Faz 2'nin çekirdeği: `(segment_id, saat)` anahtarlı **`model_table.parquet`** modelleme
tablosunu uçtan uca üretir. Eşleşen kazalardan **pozitif** segment-saatler, kazasız
segment-saatlerden **negatif** örnekleme yapılır; ardından zamansal, hava, yol,
tarihsel-kaza, komşu-kaza, etkileşim ve bağlam (POI + exposure) özellikleri eklenir.
İki tasarım kararı sayfanın omurgasıdır: **sızıntı güvenliği** (tarihsel sayımlar
`crash_dt_utc < t` ile hesaplanır, gelecek/aynı-saat asla dahil değil) ve
**eğitim/serving paritesi** (aynı fonksiyonlar hem eğitim tablosunda hem
`RiskService` skorlamasında koşar).

## Ana sorumluluklar

- **Etiket üretimi:** `_positives` eşleşen kazaları `(segment_id, timestamp_utc)`
  gruplarına indirger; iki hedef üretir — ikili `crash_occurred` ve şiddet-ağırlıklı
  `ksi_weighted` (`severity_weights` toplamı: fatal=10, injury=5, pdo=1).
- **Negatif örnekleme:** `_sample_negatives` iki tasarımda çalışır (`cfg.neg_sampling`);
  oran `neg_pos_ratio` (varsayılan 5.0). Pozitif veya mevcut negatif anahtarla çakışma
  yeniden örneklenir.
- **Öznitelik ekleme boru hattı:** `_add_temporal` → `_add_weather` → `_add_road`
  → `_add_historical` → `_add_neighbor_history` → `_add_interactions` → `_add_context`.
- **Ana akış:** `build_model_table` segmentleri ve eşleşen kazaları `map_match`'ten
  alır, tabloyu kurar, deterministik karıştırır (`random_seed`) ve `processed/`
  altına yazar.

## Tasarım ve kararlar

- **Random negatif varsayılan:** `random` modu negatifleri TÜM ağ segmentlerinden ve
  rastgele saatlerden çeker (klasik case-control); model segmentler-ARASI risk
  sıralamasını öğrenir — harita/hotspot/öncelik/backtest bunun üzerine kurulu. v0.2'deki
  `segment_matched` tasarımın tüm-şehir sıralamasında klasik hotspot'a kaybettiği
  backtest ile gösterildi. `segment_matched` yalnız koşullu ("bu segment ne zaman
  riskli?") analiz için tutulur. Bkz. [[decisions/negatif-ornekleme-random-varsayilan]].
- **`visibility` düşürüldü:** Open-Meteo arşivi (ERA5) bu değişkeni %100 null döndürür;
  `_DROP_WEATHER` ile çıkarılır, sahte değer üretilmez. Bkz. [[decisions/visibility-dusuruldu]].
- **Sızıntı güvenliği:** `_hist_counts` `np.searchsorted(..., side="left")` ile t'den
  KESİNLİKLE önceki kazaları sayar; çoklu pencere `hist_crash_{7,30,90,365}d` +
  `hist_crash_count` (all-time).
- **Tek-t seyrek matvec:** `_add_neighbor_history` tek zaman damgalı serving çağrısında
  komşu toplamını `A @ hist_vektörü` seyrek çarpımıyla hesaplar (O(N) Python döngüsü
  yerine; yorumda ~135 ms → ~10 ms). Eğitim tablosundaki karışık zaman damgaları için
  satır-genişletme yolu kullanılır; iki yol çıktısı BİREBİR aynı olmalı (test).
- **Performans mikro-optimizasyonları:** güneş doğuş/batış ve tatil kontrolü satır
  başına değil benzersiz **tarih başına bir kez** hesaplanır (`_add_temporal`).
- **Parite:** `_add_context` (POI + exposure) eğitim ve serving'de aynı fonksiyonu
  kullanır; exposure parquet'i yoksa hacim kolonu HİÇ eklenmez (etiketli config-off).

## Öne çıkan entity'ler

- `build_model_table(cfg)` — uçtan uca üretici; `processed/model_table.parquet` yazar.
- `_positives(matched, cfg)` — pozitif segment-saatler + `crash_occurred`/`ksi_weighted`.
- `_sample_negatives(positives, cfg, rng, all_segment_ids)` — `random` | `segment_matched`;
  `random` için `all_segment_ids` zorunludur (yoksa `ValueError`).
- `_add_temporal` — hour/day_of_week/is_weekend, `is_dark` (astral güneş), `is_holiday`,
  saat/gün/ay için sin-cos döngüsel kodlama, day_of_year.
- `_add_weather` — saatlik hava (visibility düşürülür); `wx` verilirse arşiv+forecast
  birleşimi kullanılır.
- `_add_road` — highway, length_m, lanes, maxspeed_kph, sinuosity, junction_degree,
  oneway + segment centroid (seg_lat/seg_lon).
- `_add_historical` / `_hist_counts` / `_crash_arrays` — sızıntı-güvenli çoklu-pencere
  tarihsel kaza sayıları.
- `_add_neighbor_history` — komşu segmentlerin sızıntı-güvenli kaza sinyali
  (`neigh_crash_count`, `neigh_crash_30d`); seyrek matvec + satır-genişletme yolları.
- `_add_interactions` — `precip_x_dark`, `precip_x_speed`.
- `_add_context` — POI (okul/gece hayatı/sinyal/lit) + exposure (PeMS hacim).

## Gotcha / dikkat

- **`random` için `all_segment_ids` zorunlu:** verilmezse `raise ValueError`.
- **Negatif uzay dolarsa eksik doldurma:** hedef negatif sayısına ulaşılamazsa
  (`max_attempts = n_neg * 50`) yalnız bir **warning** loglanır, tablo eksik negatifle
  devam eder — sessiz eksiklik riski. Bkz. [[sorunlar/negatif-ornekleme-eksik-doldurma]].
- **İki komşu-yolu birebir aynı çıktı vermeli:** seyrek matvec ve satır-genişletme
  yollarının eşitliği bir teste bağlıdır; birindeki değişiklik sessizce sapma yaratabilir.
- **Tek-t hızlı yol koşulu:** yalnızca `len(uniq_ts) == 1 and len(df) > 100` iken devreye
  girer; aksi halde genel yol.

## Kaynaklar

- [[sources/code/features-build_table]] — bu sayfanın kaynağı (`raw/code/features-build_table.py`).

## İlgili

- [[entities/map-match]] · [[entities/adjacency]]
- [[concepts/ozellik-muhendisligi-boru-hatti]] · [[concepts/negatif-ornekleme]] · [[concepts/sizinti-guvenligi]] · [[concepts/serving-egitim-paritesi]]
- [[decisions/negatif-ornekleme-random-varsayilan]] · [[decisions/visibility-dusuruldu]]
- [[sorunlar/negatif-ornekleme-eksik-doldurma]]
- [[sources/code/models-baseline]] · [[sources/code/models-predict]] · [[sources/code/config]]

---
title: features/poi.py — statik yol bağlamı öznitelikleri
category: source
tags: [feature-engineering, faz2, poi, osm, serving-egitim-paritesi, durustluk]
source: raw/code/features-poi.py
date: 2026-07-18
status: active
---

# features/poi.py — statik yol bağlamı öznitelikleri

## TL;DR

Segment başına **statik** (zamana bağlı olmayan) yol bağlamı özniteliklerini OSM'den üretir:
`dist_school_m` (en yakın okula mesafe, 2000 m'de kırpılı), `n_nightlife_250m` (250 m içindeki
bar/pub/gece kulübü sayısı), `has_signal` (uç düğümlerden biri sinyalizasyonlu mu), `lit`
(yol aydınlatma etiketi: `yes | no | unknown`). Hepsi **gerçek OSM verisinden**; hiçbiri
uydurulmaz. Aydınlatması etiketsiz yollar DÜRÜSTÇE `unknown` bırakılır. `_add_poi` hem eğitim
tablosuna hem serving'e AYNI fonksiyonla eklenir → eğitim/serving paritesi
([[concepts/serving-egitim-paritesi]]).

## Ana sorumluluklar

- **Öznitelik üretimi (`build_poi_features`):** segment tablosunu yükler, dört özniteliği
  hesaplar ve `processed/poi_features.parquet`'e yazar.
- **Okul mesafesi:** OSM okul/kreş/kolej/üniversite noktalarına `cKDTree` en yakın mesafe;
  `_SCHOOL_CAP_M = 2000.0` ile kırpılır.
- **Gece hayatı yoğunluğu:** bar/pub/nightclub/biergarten noktaları için
  `cKDTree.query_ball_point(seg_xy, r=250)` sayımı (`_NIGHTLIFE_RADIUS_M`).
- **Sinyalizasyon:** grafta `highway=traffic_signals` düğümleri toplanır; segmentin `u` veya
  `v` düğümü bu kümedeyse `has_signal = 1`.
- **Aydınlatma (`_lit_labels`):** OSM `lit=yes/no` etiketli yollara `_LIT_MATCH_M = 20 m`
  yakınlık eşlemesi; eşleşmeyen segment `unknown`.
- **Ekleme + yükleme:** `_add_poi` özellikleri `segment_id` üzerinden birleştirir (parite);
  `load_poi` parquet varsa yükler, yoksa üretir.

## Tasarım ve kararlar

- **Uydurma yok, `unknown` dürüst:** OSM `lit` kapsamı eksiktir; etiketsiz veya 20 m içinde
  lit-yolu olmayan segmentler sahte bir değer yerine `unknown` alır. Overpass hatasında da
  (`_lit_labels` içinde `except`) tüm segmentler `unknown` — hata sessizce bir varsayılana
  düşmez. Bkz. [[concepts/serving-egitim-paritesi]].
- **Eğitim=serving paritesi:** aynı `_add_poi` hem eğitim tablosunda hem serving'de koşar;
  eksik değerler DEterministik doldurulur — `dist_school_m→2000`, `n_nightlife_250m→0`,
  `has_signal→0`, `lit→"unknown"`. Böylece serving'de gördüğü öznitelik eğitimdekiyle aynı
  dağılımda olur.
- **OSM önbelleği:** `_fetch_features` çektiği OSM feature'larını `raw/poi/<name>.parquet`
  altına önbellekler; yalnız geometri + `amenity`/`lit` kolonları saklanır.
- **Statik öznitelik:** bu değerler zamana bağlı değildir; segment başına bir kez hesaplanıp
  saklanır (suç indeksinin zaman-bantlı yapısının aksine).
- **Temsilî nokta + metrik CRS:** `_xy` geometriyi `EPSG:32610`'a taşıyıp
  `representative_point()` alır; mesafeler metre cinsindendir.

## Öne çıkan entity'ler

- `build_poi_features(cfg=None)` — dört POI özniteliğini üretir, `poi_features.parquet` yazar.
- `_add_poi(df, poi)` — POI'yi `segment_id` üzerinden merge eder, eksikleri dürüst varsayılanla
  doldurur (eğitim=serving paritesi).
- `load_poi(cfg=None)` — parquet varsa yükler, yoksa üretir.
- `_lit_labels(cfg, segments, seg_xy)` — OSM `lit` etiketli yollara yakınlık eşlemesi.
- `_fetch_features(cfg, tags, name)` — OSM feature çekimi + `raw/poi` önbelleği.
- Sabitler: `_SCHOOL_TAGS`, `_NIGHTLIFE_TAGS`, `_SCHOOL_CAP_M`, `_NIGHTLIFE_RADIUS_M`,
  `_LIT_MATCH_M`, `POI_PARQUET`.

## Gotcha / dikkat

- **`lit=unknown` bir sinyaldir, eksik değil:** "aydınlatma yok" ile "aydınlatma bilinmiyor"
  ayrımı korunur; model `unknown`'ı kategori olarak görür.
- **20 m eşleşme eşiği katı:** `_LIT_MATCH_M` çok küçükse çoğu segment `unknown` düşer; lit
  kapsamı düşük şehirlerde bu özniteliğin sinyali zayıflar.
- **Overpass/veri hatası → hep `unknown`:** `_lit_labels` genel `except` ile hata durumunda
  tüm segmentleri `unknown` yapar ve loglar — sessiz varsayılana kaçış yok.
- **Serving'de eksik segment:** `_add_poi` left-join yaptığından POI tablosunda olmayan segment
  varsayılan değerlerle doldurulur; parite bozulmaz ama gerçek OSM sinyali kaybolur.

## Kaynaklar

- [[sources/code/features-poi]] — bu sayfanın kaynağı (`raw/code/features-poi.py`).

## İlgili

- [[sources/code/features-build_table]] · [[sources/code/models-predict]] · [[sources/code/features-map_match]]
- [[concepts/ozellik-muhendisligi-boru-hatti]] · [[concepts/serving-egitim-paritesi]]

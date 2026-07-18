---
title: data/crime.py — çok-sağlayıcı suç olayı ingestion (GERÇEK VERİ)
category: source
tags: [data-ingestion, suc, socrata, arcgis, field-map, kategori-agirlik, gercek-veri]
source: raw/code/data-crime.py
date: 2026-07-18
status: active
---

# data/crime.py — çok-sağlayıcı suç olayı ingestion (GERÇEK VERİ)

## TL;DR

**GERÇEK** suç olayı verisini çok-sağlayıcılı olarak indirir: SFPD (DataSF **Socrata**
API, loginsiz) ve **ArcGIS** FeatureServer (Sacramento vb.) sayfalı çekilir. Ham
satırlar `cfg.crime.field_map` ile sağlayıcıdan bağımsız normalize edilir
(SFPD/LAPD/Oakland varyantları), bbox + tarih filtresi uygulanır ve config'teki
**kategori ağırlıkları** atanır. Sonuç `interim/crime.parquet`. DÜRÜSTLÜK: hiçbir olay
üretilmez; yalnız gerçek kayıtlar taşınır ve listede olmayan kategoriler indekse GİRMEZ.

## Ana sorumluluklar

- **Sağlayıcı seçimi:** `download_crime(cfg)` `crime.arcgis_urls` doluysa
  `_download_arcgis`, aksi halde Socrata yolunu kullanır. Her ikisinde de sayfa
  dosyası varsa yeniden indirilmez (cache).
- **Socrata sayfalama:** `$select`/`$where`/`$order`/`$limit`/`$offset` ile
  `PAGE_SIZE=50_000`'lik sayfalar; bir sayfa `PAGE_SIZE`'dan az dönerse durur.
  `$select` alanları `field_map.values()`'ten, `$where` tarih aralığından kurulur.
  İndirme `_fetch_page` ile tenacity (3 deneme, backoff).
- **ArcGIS sayfalama:** `_download_arcgis` her katmanı `resultOffset` ile
  `ARCGIS_PAGE_SIZE=2000`'lik gezer, GeoJSON feature'larını `properties +
  _arcgis_lat/_arcgis_lon` düz satırlara açar — böylece `clean_crime` aynı
  `field_map` mekanizmasıyla çalışır.
- **Temizlik + ağırlıklandırma:** `clean_crime(df, cfg)` (saf fonksiyon) zaman +
  koordinat + kategori alanlarını çözer, filtreler ve `weight` atar; `load_crime`
  bu çıktıyı GeoDataFrame yapıp parquet'e yazar.

## Tasarım ve kararlar

- **`field_map` ile çok-sağlayıcı normalize:** Zaman ya tek `datetime` alanı ya da
  ayrı `date` + `time_hhmm` ('HHMM', LAPD) alanıyla kurulur; koordinat ya düz
  `lat`/`lon` ya da GeoJSON `point` alanından (Oakland) çözülür. Bu esneklik yeni
  şehir eklemeyi config değişikliğine indirger.
- **Kategori-ağırlıklı temizlik (VARSAYIM/KURAL):** `weight = category → category_weights`
  eşlemesi; eşleşmeyen kategori `0.0` alır ve `weight > 0` filtresiyle **düşülür** —
  yani suç indeksine yalnız config'te açıkça listelenen kategoriler girer.
- **`clean_crime` ağdan ayrık:** `load_crime`'dan bilinçli olarak ayrılmıştır ki birim
  testleri ağ erişimi olmadan koşabilsin.
- **Yerel tz + bbox + aralık:** olay zamanı `America/Los_Angeles` tz-aware yapılıp UTC
  türetilir; geçersiz koordinat/zaman, bbox dışı ve aralık dışı satırlar elenir.

## Öne çıkan entity'ler

- `download_crime(cfg)` — Socrata veya ArcGIS sayfalı indirici (yol listesi döndürür).
- `load_crime(cfg, *, use_cache=True)` — temiz, ağırlıklı GeoDataFrame; `crime.parquet`.
- `clean_crime(df, cfg)` — saf temizlik + `field_map` çözümü + ağırlık atama.
- `_download_arcgis`, `_fetch_page`, `_time_field`, `_select_fields` — yardımcılar.
- Sabitler: `PAGE_SIZE=50_000`, `ARCGIS_PAGE_SIZE=2000`, `CRIME_PARQUET="crime.parquet"`,
  `CRIME_RAW_SUBDIR="crime"`.

## Gotcha / dikkat

- **`cfg.crime is None` iki farklı davranış:** `download_crime` uyarı verip boş liste
  döner (nazik), `load_crime` ise `ValueError` fırlatır (suç katmanı kapalı).
- **ArcGIS tarih filtresi istemci tarafında:** ArcGIS `where="1=1"` ile TÜM katmanı
  çeker; tarih budaması yalnız `clean_crime` içinde olur (katmanlar zaten yıllık).
- **Sayfa glob'u iki deseni de yakalar:** `load_crime` `*page_*.json` ile hem
  `page_*.json` (Socrata) hem `arcgis_NN_page_*.json`'u okur; adlandırma bozulursa
  sessizce eksik veri.
- **Ağırlık 0 → satır kaybı:** kategori config listesinde yoksa satır tamamen düşer;
  yeni kategori eklenmezse gerçek olaylar sessizce indekse girmez.

## Kaynaklar

- [[sources/code/data-crime]] — bu sayfanın kaynağı (`raw/code/data-crime.py`).

## İlgili

- [[sources/code/features-crime_index]] · [[sources/code/config]] · [[sources/code/data-update]]
- [[concepts/suc-indeksi]] · [[decisions/suc-modeli-ortogonal]]

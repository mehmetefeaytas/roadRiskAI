---
title: data/crashes.py — California CCRS kaza ingestion
category: source
tags: [data-ingestion, kaza, ccrs, california, parquet-cache, bbox-filtre, severity]
source: raw/code/data-crashes.py
date: 2026-07-18
status: active
---

# data/crashes.py — California CCRS kaza ingestion

## TL;DR

data.ca.gov üzerindeki eyalet genelindeki (statewide) yıllık **CCRS "Crashes"** CSV
dosyalarını indirir, `config.yaml`'daki bbox + tarih aralığına göre filtreler ve
şiddet (severity) sınıfı türetip tekil bir GeoDataFrame üretir. Sonuç
`interim/crashes.parquet` olarak önbelleğe alınır; ham CSV'ler `raw/crashes/` altında
yıl bazında cache'lenir.

## Ana sorumluluklar

- **İndirme:** `download_crashes(cfg)` `date_start.year..date_end.year` aralığındaki
  yılların CSV'lerini indirir. Yıl→kaynak (resource) kimliği eşlemesi modül içinde
  sabit (`_CRASHES_RESOURCE_IDS`, 2019–2025); URL `_build_url` ile kurulur. Dosya
  zaten varsa yeniden indirilmez (önbellek).
- **İndirme sağlamlığı:** `_download_one` tenacity ile 3 denemeli (exponential
  backoff), `stream=True` ile parça parça yazar; yarım dosya bırakmamak için önce
  `.part` uzantılı geçici dosyaya yazıp sonra hedefe `replace` eder.
- **Normalize + birleştirme:** `_read_and_normalize` her CSV'yi `dtype=str` okur,
  kolon adlarındaki gömülü TAB/öndeki boşluğu `strip()` ile temizler, yalnız
  `_USED_COLUMNS` alt kümesini tutar ve yılları birleştirir.
- **Dönüştürme + filtreleme:** `load_crashes(cfg, use_cache)` tarih/saati yerel
  (`America/Los_Angeles`) tz-aware yapar ve UTC'ye çevirir, koordinatları sayısala
  çevirir, geçersiz koordinat/zamanı düşer, bbox ve (yerel tarih) aralık filtresi
  uygular, `_derive_severity` ile şiddet sınıfı türetir, WGS84 GeoDataFrame kurup
  parquet'e yazar.

## Tasarım ve kararlar

- **Yıl-CSV → aralık budaması:** CCRS yıl-CSV'leri tam yılı içerdiğinden, config
  aralığı yıl sınırlarından farklıysa satırlar `load_crashes` içinde yerel tarihe
  göre `date_start..date_end` (date_end dahil) ile budanır.
- **Şiddet türetimi (KURAL):** `_derive_severity` sıralı atama yapar —
  varsayılan `pdo`, `NumberInjured > 0` ise `injury`, `NumberKilled > 0` ise `fatal`
  (fatal önceliği injury'yi ezer).
- **User-Agent zorunlu:** data.ca.gov 302 redirect'e User-Agent olmadan 403
  dönebildiğinden istekler `Mozilla/5.0` header'ı ile atılır.
- **Zaman formatı sabit:** ham `Crash Date Time` `%m/%d/%Y %I:%M:%S %p` ile parse
  edilir; belirsiz/olmayan yerel saatler `ambiguous="NaT"`/`nonexistent="NaT"`.

## Öne çıkan entity'ler

- `download_crashes(cfg)` — yıl aralığı CSV'lerini indirir/cache'ler, yol listesi döndürür.
- `load_crashes(cfg, *, use_cache=True)` — temizlenmiş, bbox+tarih filtreli WGS84
  GeoDataFrame; `interim/crashes.parquet` yazar/okur.
- `_derive_severity(injured, killed)` — fatal/injury/pdo şiddet sınıfı (saf).
- `_read_and_normalize`, `_download_one` — yükleme ve indirme yardımcıları.
- Sabitler: `_CRASHES_RESOURCE_IDS` (yıl→RID), `CRASHES_CSV_URLS`,
  `CRASHES_RAW_SUBDIR="crashes"`, `CRASHES_PARQUET="crashes.parquet"`,
  `_USED_COLUMNS`.

## Gotcha / dikkat

- **Kaynak kimliği olmayan yıl atlanır:** `_CRASHES_RESOURCE_IDS`'te bulunmayan yıl
  için yalnız warning loglanır, veri gelmez — pencere o yılı isterse sessizce eksik kalır.
- **Koordinat filtresi 0'ı da düşer:** boş VE tam `0` lat/lon geçersiz sayılır
  (`(lat != 0) & (lon != 0)`), yani ekvator/başlangıç meridyeni gibi 0 değerleri elenir
  (pratikte California için sorun değil).
- **`use_cache=True` varsayılan:** parquet mevcutsa ham CSV'ler yok sayılıp doğrudan
  önbellek okunur; yeniden hesaplama için `use_cache=False` gerekir (orkestratör
  `data-ingest` bunu kullanır).

## Kaynaklar

- [[sources/code/data-crashes]] — bu sayfanın kaynağı (`raw/code/data-crashes.py`).

## İlgili

- [[sources/code/features-map_match]] · [[sources/code/config]] · [[sources/code/data-ingest]]
- [[concepts/coklu-bolge-mimari]]

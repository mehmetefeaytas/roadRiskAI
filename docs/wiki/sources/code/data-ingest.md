---
title: data/ingest.py — Faz 1 veri ingestion orkestratörü
category: source
tags: [data-ingestion, orkestrator, faz1, make-data, fail-fast, kapsam-ozeti]
source: raw/code/data-ingest.py
date: 2026-07-18
status: active
---

# data/ingest.py — Faz 1 veri ingestion orkestratörü

## TL;DR

Faz 1'in orkestratörü (`make data`): kaza (CCRS), yol (osmnx) ve hava (Open-Meteo arşiv)
verisini **sırayla** indirip hazırlar ve bir kapsam (coverage) özeti loglar. Herhangi
bir kaynak erişimi başarısız olursa hata net biçimde yükseltilir — **sahte veriyle DEVAM
EDİLMEZ** (brief §5).

## Ana sorumluluklar

- **Sıralı çalıştırma:** `run(cfg)` üç adımı sırayla koşar — [1/3] `crashes` (indir +
  `load_crashes(use_cache=False)`), [2/3] `roads.build_graph`, [3/3]
  `weather.fetch_weather(use_cache=False)`.
- **Kapsam özeti:** bölge, tarih aralığı, bbox ve her kaynağın satır/düğüm/kenar
  sayısını; kazalar için şiddet dağılımını; hava için zaman aralığını loglar. Çıktı
  dosyalarını (`crashes.parquet`, `road_graph.graphml`, `weather.parquet`) listeler.
- **CLI + hata kabuğu:** `main()` logging kurar, `run()`'ı try/except ile sarar;
  istisnada tam traceback loglayıp `return 1`, aksi halde `0`.

## Tasarım ve kararlar

- **Fail-fast, sahte veri yok:** herhangi bir kaynak (VPN/ağ) erişimi başarısız olursa
  istisna yukarı taşınır ve process `1` ile çıkar; sentetik veriyle devam edilmez
  (dürüstlük sözleşmesi + brief §5).
- **`use_cache=False` bilinçli:** kaza ve hava adımlarında önbellek atlanır — orkestratör
  taze indirme/yeniden hesaplama yapar (parquet'i tazeler). Yol grafı `build_graph` ile
  her seferinde yeniden kurulur.
- **Yalnız Faz 1 üç kaynağı:** suç ve exposure bu orkestratörün dışındadır (ayrı
  modüller/fazlar); ingest sadece kaza+yol+hava zincirini garanti eder.

## Öne çıkan entity'ler

- `run(cfg=None)` — üç kaynağı sırayla hazırlar, kapsam özeti loglar.
- `main()` — CLI giriş noktası; hata kabuğu (0/1 çıkış kodu).
- İçe aktarımlar: `crashes as crashes_mod`, `roads as roads_mod`,
  `weather as weather_mod`.

## Gotcha / dikkat

- **Zincir sıralı, kısmi başarı yok:** ilk başarısız adım tüm süreci düşürür; önceki
  adımlar parquet yazmış olabilir ama çalıştırma başarısız sayılır.
- **`use_cache=False` maliyeti:** her `make data` kaza/hava için yeniden hesaplama
  yapar (ham CSV/JSON cache'i kalsa da parquet baştan üretilir); yol grafı da yeniden
  indirilir — çalıştırma uzun sürebilir.
- **Suç/exposure kapsam dışı:** bu orkestratör suç ve exposure katmanlarını
  hazırlamaz; onlar ayrı modüllerden koşulur.

## Kaynaklar

- [[sources/code/data-ingest]] — bu sayfanın kaynağı (`raw/code/data-ingest.py`).

## İlgili

- [[sources/code/data-crashes]] · [[sources/code/data-roads]] · [[sources/code/data-weather]]
- [[sources/code/config]]

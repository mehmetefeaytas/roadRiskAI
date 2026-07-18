---
title: data/roads.py — OSM yol ağı ingestion ve kenar zenginleştirme
category: source
tags: [data-ingestion, yol-agi, osmnx, graphml, kenar-zenginlestirme, sinuosity, speed]
source: raw/code/data-roads.py
date: 2026-07-18
status: active
---

# data/roads.py — OSM yol ağı ingestion ve kenar zenginleştirme

## TL;DR

`osmnx` (2.0.x) ile **sürülebilir** yol ağını indirir (`network_type`), kenar (edge)
özniteliklerini risk/rota modeli için zenginleştirir (hız, seyahat süresi, virajlılık)
ve grafı `interim/road_graph.graphml` içine kaydeder. Önce `cfg.place` ile
`graph_from_place`, olmazsa `cfg.bbox` ile `graph_from_bbox`'a düşer.

## Ana sorumluluklar

- **İndirme + fallback:** `build_graph(cfg)` önce `graph_from_place(cfg.place)` dener;
  yer yoksa/çözülemezse geniş `except` ile yakalayıp `graph_from_bbox`'a düşer
  (osmnx 2.0: bbox = `(west, south, east, north)`).
- **Kenar zenginleştirme:** `_enrich_edges` yerinde çalışır — `ox.add_edge_speeds`
  (maxspeed yoksa `HWY_SPEEDS_KMH`, o da yoksa `DEFAULT_SPEED_KMH=40`) ve
  `ox.add_edge_travel_times` (`travel_time = length / speed`, saniye) ile hız/süre;
  ham OSM etiketleri (`highway`, `lanes`, `maxspeed`, `oneway`) `_first` ile liste→ilk
  değere indirgenir; `sinuosity` hesaplanır.
- **Kalıcılık + yükleme:** graf `save_graphml` ile yazılır; `load_graph` kayıtlıyı
  okur, yoksa `build_graph`'a düşer.
- **Kenar GDF:** `edges_gdf(cfg)` grafı yükleyip `(u, v, key)` indeksli, `geometry`
  içeren EPSG:4326 kenar GeoDataFrame'i döndürür.

## Tasarım ve kararlar

- **osmnx 2.0 API:** 1.x'ten farklı — `graph_from_bbox(bbox, *, network_type=...)`
  imzası ve `bbox = (left, bottom, right, top) = (west, south, east, north)` sırası
  modül docstring'inde açıkça not edilir.
- **Sinuosity proxy'si (KURAL):** kenar geometrik uzunluğu / (u,v) düğümleri arası
  büyük-daire (great_circle) düz-çizgi mesafe oranı; düz-çizgi ≤0 ise `1.0`, her zaman
  `>= 1.0` (`max(oran, 1.0)`) — virajlılık kabaca yol eğriliğini yakalar.
- **Hız fallback zinciri:** maxspeed etiketi → `HWY_SPEEDS_KMH[highway]` → `DEFAULT_SPEED_KMH`.
- **Yerinde mutasyon:** `_enrich_edges` grafı yerinde değiştirir (dönüş yok); etiket
  normalizasyonu ve sinuosity aynı kenar döngüsünde yapılır.

## Öne çıkan entity'ler

- `build_graph(cfg)` — indir + zenginleştir + kaydet; `MultiDiGraph` döndürür.
- `load_graph(cfg)` — kayıtlı graphml'i okur, yoksa `build_graph`.
- `edges_gdf(cfg)` — kenar GeoDataFrame (EPSG:4326, `(u,v,key)` indeks).
- `_enrich_edges(graph)` — hız/süre/etiket/sinuosity zenginleştirme (yerinde).
- `_first(value)` — liste/demet → ilk eleman normalizasyonu.
- Sabitler: `ROAD_GRAPH_FILE="road_graph.graphml"`, `HWY_SPEEDS_KMH`,
  `DEFAULT_SPEED_KMH=40.0`, `_RAW_EDGE_TAGS`.

## Gotcha / dikkat

- **Geniş `except` place fallback'i:** `graph_from_place` başarısızlığı `noqa: BLE001`
  ile geniş yakalanır ve yalnız warning'le bbox'a düşülür — place yanlışsa sessizce
  bbox grafına geçilir (kapsam beklenenden farklı olabilir).
- **Etiketler liste gelebilir:** OSM `highway`/`maxspeed`/`lanes`/`oneway` çoklu değer
  döndürebilir; `_first` yalnız ilkini alır (bilgi kaybı olası).
- **Yönlü graf (MultiDiGraph):** kenarlar yönlüdür; `oneway` ve çift yönlü modelleme
  downstream'de dikkate alınmalı.
- **graphml cache bayatlaması:** `load_graph` var olan dosyayı sorgusuz okur; OSM
  güncellendiyse elle yeniden `build_graph` gerekir.

## Kaynaklar

- [[sources/code/data-roads]] — bu sayfanın kaynağı (`raw/code/data-roads.py`).

## İlgili

- [[sources/code/features-map_match]] · [[sources/code/routing-safe_route]] · [[sources/code/data-ingest]]
- [[entities/map-match]]

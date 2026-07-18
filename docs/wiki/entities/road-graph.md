---
title: Yol Grafı
category: entity
tags: [osm, osmnx, networkx, graf, road-graph]
date: 2026-07-18
status: active
---

# Yol Grafı (road_graph)

## Nedir
`data/roads.py` tarafından osmnx (2.0.x) ile OpenStreetMap'ten indirilen, kenar
öznitelikleri risk/rota için zenginleştirilmiş `networkx.MultiDiGraph`. Kalıcı hâli
`data/interim/road_graph.graphml`'dir; kenarlar aynı zamanda segmentlerin kaynağıdır.

## Neden önemli
Sistemin uzamsal omurgasıdır: her OSM kenarı bir segment olur ([[entities/map-match]]
`segment_id` üretir), rota motoru bu graf üzerinde Dijkstra çalıştırır ve POI
sinyalizasyon düğümleri buradan okunur. Böylece özellik, skorlama ve yönlendirme
aynı grafı paylaşır (ek eşleme katmanı gerekmez).

## Anahtar noktalar
- `build_graph` / `load_graph` — `place` varsa ondan, yoksa `bbox`'tan kurar;
  kayıtlı graphml varsa yeniden indirmez.
- `_enrich_edges` — `speed_kph` + `travel_time` (maxspeed yoksa `HWY_SPEEDS_KMH`,
  o da yoksa `DEFAULT_SPEED_KMH`) ve `sinuosity` (uzunluk / düz-çizgi, ≥1.0) ekler.
- `edges_gdf` — kenarları `(u, v, key)` indeksli GeoDataFrame olarak verir.

## Geçtiği kaynaklar
- [[sources/code/data-roads]] — modülün kendisi
- [[sources/code/features-map_match]] — kenarları segmente çevirir
- [[sources/code/routing-safe_route]] — üzerinde en kısa/güvenli yol
- [[sources/code/features-poi]] — sinyalizasyon düğümleri

## İlgili
- [[entities/map-match]] · [[entities/batch-plan]] · [[concepts/risk-agirlikli-kenar-maliyeti]] ·
  [[sources/code/data-ingest]]

---
title: Koordinat Sırası Tuzağı — [lat,lng] vs [lng,lat]
category: issue
tags: [geo, routing, koordinat, geojson, osmnx]
date: 2026-07-18
status: active
---

# Koordinat Sırası Tuzağı — [lat,lng] vs [lng,lat]

## Belirti / risk
Koordinat çifti ters geçirilirse yanlış düğüm seçilir veya geometri hatalı çizilir; rota tamamen bozulabilir.

## Kök neden
`safe_route.py` üç farklı konvansiyonu bir arada tutar: (1) dönüş `coordinates` alanı `[lat, lng]` (Leaflet `L.polyline` için, `_edge_coords` bunu üretir); (2) GeoJSON standardı `[lng, lat]` — TAM TERSİ, dönüştürürken her çift çevrilmeli; (3) osmnx `nearest_nodes` `X=lng, Y=lat` bekler — kod bunu `X=origin[1], Y=origin[0]` ile doğru geçirir (`origin=(lat, lng)`). Herhangi bir katmanda sıra karışırsa sessiz coğrafi hata oluşur.

## Etkilenen yerler
- `routing/safe_route.py` → `_edge_coords`, `compute_routes` (`ox.distance.nearest_nodes` çağrıları)

## Öneri / durum
Dokümante edilmiş ama kırılgan konvansiyon. Sınırlarda tip/sıra doğrulaması yardımcı olur. Açık.

## Kaynaklar
- [[sources/code/routing-safe_route]]

## İlgili
- [[sorunlar/annotate-risk-yerinde-degistirme]]

---
title: _nearest_segment — Lineer O(n) Centroid Taraması
category: issue
tags: [performans, geo, api, nearest-neighbor]
date: 2026-07-18
status: active
---

# _nearest_segment — Lineer O(n) Centroid Taraması

## Belirti / risk
Rota uçlarında koordinat → segment eşlemesi büyük ağlarda yavaşlar; her çağrı tüm segment sayısı kadar iterasyon yapar.

## Kök neden
`_nearest_segment` (api/main.py) `r.centroids` sözlüğündeki her centroid'i tek tek dolaşır ve düz öklit karesi `(clat-lat)**2 + (clng-lng)**2` ile en küçüğü tutar. İki sorun: (1) O(n) doğrusal tarama, mekânsal indeks yok; (2) mesafe lat/lng derece uzayında öklit — coğrafi olarak yalnızca yaklaşık (enlemle ölçek bozulur).

## Etkilenen yerler
- `api/main.py` → `_nearest_segment(r, lat, lng)`
- Bu fonksiyonu çağıran koordinat tabanlı uçlar (segment çözümleme).

## Öneri / durum
Mekânsal indeks (scipy `KDTree` veya shapely `STRtree`) ile sorgu O(log n)'e iner; kesinlik için projekte (metre) CRS'de mesafe hesaplanmalı. Şu an açık.

## Kaynaklar
- [[sources/code/api-main]]

## İlgili
- [[entities/map-match]]

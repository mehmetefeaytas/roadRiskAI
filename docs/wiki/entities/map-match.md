---
title: map_match
category: entity
tags: [map-matching, segment, snap, ozellik, serving-parite]
date: 2026-07-18
status: active
---

# map_match

## Nedir
`features/map_match.py`, kazaları (ve suç olaylarını) en yakın yol segmentine eşleyen (snap) ve tutarlı `segment_id` üreten modüldür. Segment tablosu `SEGMENTS_PARQUET`, eşleşmiş kazalar `MATCHED_CRASHES_PARQUET` olarak kaydedilir; `segment_id(u, v, key)` fonksiyonu graf kenarlarını segment kimliğine çevirir.

## Neden önemli
Rota grafı, öznitelik üretimi ve skorlama HEP aynı `segment_id` uzayını kullanır. Bu ortak kimlik, serving-eğitim paritesinin temelidir: bir kenarın risk skoru ek eşleme gerektirmeden doğrudan segment kimliğiyle çözülür.

## Anahtar noktalar
- En-yakın-kenar snap'i mesafe üst sınırıyla (`max_snap_distance_m`) sınırlanır.
- `segment_id` graf kenar anahtarı (`u_v_key`) ile birebir aynı biçimdedir.
- Suç pipeline'ı GeoPandas `sjoin_nearest` ile aynı snap desenini kullanır.

## Geçtiği kaynaklar
- [[sources/code/features-build_table]]
- [[sources/code/routing-safe_route]]

## İlgili
- [[concepts/serving-egitim-paritesi]]
- [[entities/adjacency]]

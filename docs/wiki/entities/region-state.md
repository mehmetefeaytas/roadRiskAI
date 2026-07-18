---
title: RegionState
category: entity
tags: [dataclass, bolge, coklu-bolge, durum, onbellek]
date: 2026-07-18
status: active
---

# RegionState

## Nedir
`api-main.py` içindeki `RegionState` dataclass'ı, bir bölgenin tüm servis durumunu tek nesnede taşır: yapılandırma (`cfg`), risk servisi (`svc`), yol grafı, segmentler, merkezler, hava tablosu, geometri önbelleği, opsiyonel STGNN/suç/KSI servisleri ve saat-başına skor/öncelik LRU önbellekleri.

## Neden önemli
`ROADRISK_REGIONS` ile birden çok bölge (San Francisco, Los Angeles, ...) tek FastAPI sürecinde yüklenir; her bölge kendi `RegionState`'ini taşır. İlk eleman birincil bölgedir ve `region` verilmeyen istekler ona gider (geri uyumluluk). Bu yapı çoklu-bölge mimarisini tek süreçte mümkün kılar.

## Anahtar noktalar
- `_regions: dict[str, RegionState]` küresel sözlüğünde tutulur; `_r(region)` bunu çözer.
- `score_cache` ve `priority_cache` bölge başına LRU (`OrderedDict`) önbelleklerdir.
- Lifespan içinde `_load_region` ile kurulur; yüklenemeyen bölge atlanır, birincil şarttır.

## Geçtiği kaynaklar
- [[sources/code/api-main]]

## İlgili
- [[concepts/coklu-bolge-mimari]]
- [[decisions/coklu-bolge-tek-surec]]

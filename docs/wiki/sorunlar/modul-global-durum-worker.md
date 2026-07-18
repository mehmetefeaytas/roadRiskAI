---
title: Modül-Global Durum — Çoklu Worker'da Tekrar Yükleme
category: issue
tags: [api, coklu-bolge, global-state, bellek, worker]
date: 2026-07-18
status: active
---

# Modül-Global Durum — Çoklu Worker'da Tekrar Yükleme

## Belirti / risk
Birden çok worker/process ile çalıştırıldığında her worker tüm bölgeleri belleğe ayrı ayrı yükler; bellek maliyeti worker sayısıyla çarpılır.

## Kök neden
`api/main.py` bölge durumunu modül düzeyinde global tutar: `_regions: dict[str, RegionState] = {}` ve `_primary: str`. `lifespan` içinde her bölge `_load_region` ile bu global'e yüklenir. Global'ler process'ler arası paylaşılmadığından, gunicorn/uvicorn çoklu-worker senaryosunda her process kendi kopyasını tutar. Bu, "çoklu-bölge tek-süreç" tasarım kararının bir sonucudur.

## Etkilenen yerler
- `api/main.py` → `_regions`, `_primary`, `lifespan`, `_load_region`, `_r`

## Öneri / durum
Tek-süreç tasarımıyla tutarlı; yatay ölçekleme için ayrı süreç yerine tek süreç + async tercih edilir. Çoklu worker gerekiyorsa bellek bütçesi worker başına planlanmalı. Açık.

## Kaynaklar
- [[sources/code/api-main]]

## İlgili
- [[decisions/coklu-bolge-tek-surec]]
- [[entities/region-state]]

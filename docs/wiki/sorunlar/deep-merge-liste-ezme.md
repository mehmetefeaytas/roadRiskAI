---
title: _deep_merge — Listeleri Birleştirmez, Tamamen Ezer
category: issue
tags: [config, coklu-bolge, yaml, merge]
date: 2026-07-18
status: active
---

# _deep_merge — Listeleri Birleştirmez, Tamamen Ezer

## Belirti / risk
Bölge YAML'ı taban config'teki bir listeyi tanımladığında, taban listedeki öğeler kaybolur; beklenen "ekleme" değil, tam değiştirme olur.

## Kök neden
`config.py` → `_deep_merge` yalnız `dict` değerlerini özyinelemeli birleştirir. Değer `dict` değilse (liste dahil) `out[k] = v` ile override doğrudan üzerine yazar. Docstring bunu açıkça belirtir: "listeler değiştirilir". Bölge yaml'ı taban config'in üzerine derin-birleştirildiği için, listeyi kısmen değil bütünüyle yeniden vermek gerekir.

## Etkilenen yerler
- `config.py` → `_deep_merge`, `load_config` (bölge yaml uygulaması)

## Öneri / durum
Beklenen davranış; tuzak, bölge yaml'ında bir listenin dokümante-taban öğelerini de içermesi gerektiğidir. Liste birleştirme istenirse `_deep_merge`'e liste-uzatma dalı eklenebilir.

## Kaynaklar
- [[sources/code/config]]

## İlgili
- [[concepts/coklu-bolge-mimari]]
- [[decisions/config-settings-gizli-ayrimi]]

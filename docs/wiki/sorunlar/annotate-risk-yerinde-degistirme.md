---
title: annotate_risk — Grafı Yerinde Değiştirir
category: issue
tags: [routing, graf, yan-etki, state]
date: 2026-07-18
status: active
---

# annotate_risk — Grafı Yerinde Değiştirir

## Belirti / risk
Aynı graf nesnesi birden çok senaryoda (farklı zaman/persona/lambda) kullanılırsa önceki `w_safe`/`w_cost`/`risk_score` ağırlıkları üzerine yazılır; senaryolar birbirinin sonucunu bozabilir.

## Kök neden
`safe_route.py` → `annotate_risk` grafı KOPYALAMAZ; `graph.edges(...)` üzerinde dolaşıp her kenarın `data` sözlüğüne `risk_score`, `crime_risk`, `w_fast`, `w_safe` (ve persona varsa `w_cost`) alanlarını doğrudan yazar. Docstring bunu belirtir: "verilen grafı doğrudan değiştirir... tekrar kullanacaksanız kopyalayın". Çağıran taraf kopyalamayı unutursa paylaşılan durum kirlenir.

## Etkilenen yerler
- `routing/safe_route.py` → `annotate_risk` (ve `_set_safe_weight` ile lambda yeniden hesabı)

## Öneri / durum
Bilinçli performans ödünleşimi (kopya maliyeti yok). Sorumluluk çağırana bırakılmış; risk-agirlikli-kenar-maliyeti hesabı yerinde yürür. Açık.

## Kaynaklar
- [[sources/code/routing-safe_route]]

## İlgili
- [[concepts/risk-agirlikli-kenar-maliyeti]]
- [[sorunlar/koordinat-lat-lng-tuzagi]]

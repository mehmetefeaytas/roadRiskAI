---
title: Risk-ağırlıklı kenar maliyeti
category: concept
tags: [routing, graf, risk, kenar-agirligi]
date: 2026-07-18
status: active
---

# Risk-ağırlıklı kenar maliyeti

## Tanım
Risk-ağırlıklı kenar maliyeti, yol grafındaki her kenarın "maliyetini" yalnız süreye değil, süre ile riskin birlikte cezalandırıldığı bir harmana bağlayan yaklaşımdır. En kısa yol algoritması bu ağırlıkla çalıştığında "en güvenli rota" doğal olarak riskli kenarlardan kaçınır.

## RoadRisk'te nasıl kullanılıyor
`_blend_weight` formülü: `w_safe = travel_time * (1 + lambda * risk_score/100)`. `lambda = 0` iken `w_safe == w_fast` (en güvenli = en hızlı); lambda büyüdükçe riskli kenarlar orantılı pahalanır. `annotate_risk` her kenara `segment_id` üzerinden `risk_by_segment(t)` skorunu ve iki ağırlığı (`w_fast`, `w_safe`) yerinde işler; `compute_routes` ikisiyle de `networkx.shortest_path` koşar ve karşılaştırmalı özet (`extra_min`, `risk_reduction_pct`) döner. Varsayılan `lambda_risk = 3.0`.

## Anahtar noktalar
- Ağırlık `risk_score` arttıkça monoton artar (lambda>0).
- `risk_exposure = Σ(risk × uzunluk)`; `mean_risk` uzunluk-ağırlıklı ortalama.
- Grafı KOPYALAMAZ, yerinde değiştirir (bkz. ilgili sorun).

## Kaynaklar
- [[sources/code/routing-safe_route]]

## İlgili
- [[concepts/usd-rota-maliyeti]]
- [[concepts/pareto-cephesi]]
- [[entities/risk-service]]

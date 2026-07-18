---
title: cost_model
category: entity
tags: [rota, maliyet, usd, persona, kenar-maliyeti]
date: 2026-07-18
status: active
---

# cost_model

## Nedir
`routing/cost_model.py`, rota kenarları için genelleştirilmiş USD maliyeti hesaplar. Bir kenarın maliyeti zaman + yakıt + kaza + suç bileşenlerinden oluşur. `PersonaParams` (kargo profili: `lambda_crash_usd_per_km`, `mu_crime_usd_per_km`, yakıt/zaman değeri), `edge_cost`, `cost_breakdown`, `resolve_persona` ve `MIN_EDGE_COST` sabitini sunar.

## Neden önemli
Rota seçimini dakika yerine tek bir ortak para birimine (USD) indirger; böylece operasyon maliyeti ile güvenlik maliyeti aynı ölçekte kıyaslanabilir. Persona parametreleri, farklı filo profillerinin risk/suç cezasını iş kararına göre ayarlamasını sağlar.

## Anahtar noktalar
- `edge_cost` → `w_cost` kenar ağırlığı; `safe_route.compute_routes` bununla `recommended` rotayı bulur.
- Pareto taramasında maliyet iki bileşene ayrılır: `_ops` (zaman+yakıt) ve `_safety` (kaza+suç).
- Boş persona alanları `route_cost` genel varsayılanlarından doldurulur.

## Geçtiği kaynaklar
- [[sources/code/routing-safe_route]]

## İlgili
- [[concepts/usd-rota-maliyeti]]
- [[concepts/pareto-cephesi]]

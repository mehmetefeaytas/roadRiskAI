---
title: Persona (Kargo Profili)
category: entity
tags: [persona, kargo, maliyet, rota, usd]
date: 2026-07-18
status: active
---

# Persona (Kargo Profili)

## Nedir
Filo rotalamada USD maliyet fonksiyonunun ağırlıklarını belirleyen kargo profili.
Koddaki karşılığı `routing/cost_model.py` içindeki `PersonaParams` (frozen dataclass)
ve `resolve_persona`'dır; tanımlar [[entities/config-nesnesi|config]] `personas`
bölümünden gelir (standard, high_value, hazmat).

## Neden önemli
"Hangi maliyeti minimize ediyoruz?" sorusunun cevabıdır: yüksek değerli taşımalar
suç riskine (yüksek `μ`), tehlikeli madde kaza sonuçlarına (yüksek `λ`) duyarlıdır.
Aynı rota isteği farklı persona ile farklı "önerilen" rota üretir — ürünün ayırt
edici özelliği budur.

## Anahtar noktalar
- Alanlar: `lambda_crash_usd_per_km` (λ), `mu_crime_usd_per_km` (μ),
  `fuel_l_per_100km`, `value_of_time_usd_per_min`, `fuel_price_usd_per_l`.
- `__post_init__` λ, μ ≥ 0 kısıtını zorlar → maliyet risk skorunda monoton artar.
- `resolve_persona` config profilini çözer; boş alanlar `route_cost` varsayılanıyla
  dolar (bilinmeyen profil → `KeyError`).
- Birim fiyatlar modelden gelmez; açık, kullanıcı-ayarlı **VARSAYIM**'dır.

## Geçtiği kaynaklar
- [[sources/code/routing-cost_model]] — `PersonaParams` / `resolve_persona`
- [[sources/code/routing-safe_route]] — önerilen rota + Pareto
- [[sources/code/routing-batch_plan]] — toplu plan maliyeti
- [[sources/code/config]] — persona tanımları

## İlgili
- [[entities/cost-model]] · [[entities/batch-plan]] · [[concepts/usd-rota-maliyeti]] ·
  [[concepts/pareto-cephesi]]

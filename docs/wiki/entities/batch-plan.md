---
title: batch_plan
category: entity
tags: [rota, toplu-teslimat, nn-2opt, sezgisel, filo]
date: 2026-07-18
status: active
---

# batch_plan

## Nedir
`routing/batch_plan.py`, çok-duraklı toplu teslimat planı üretir: bir depo + N durak (≤500) için durakları risk-maliyet dengesiyle sıralayan bir tur kurar. `plan_batch` fonksiyonu en-yakın-komşu + 2-opt (`nn_2opt`) sezgiseliyle çalışır ve `api-main` `/route/batch` endpoint'ini besler.

## Neden önemli
Filo operasyonlarında tek bir güvenli rota yetmez; birçok durağı verimli VE düşük riskli bir sırayla ziyaret etmek gerekir. Toplu plan, USD maliyet fonksiyonunu (persona zorunlu) kullanarak bu sıralamayı yapar.

## Anahtar noktalar
- Sıralama sezgiseldir; `method: "nn_2opt"` ile beyan edilir — optimal tur GARANTİ edilmez (dürüstlük).
- `persona` zorunludur (USD maliyet sıralaması); segment risk haritası API saat önbelleğinden gelir.
- Ulaşılamaz durak varsa 422 ile reddedilir.

## Geçtiği kaynaklar
- [[sources/code/api-main]]
- [[sources/code/routing-safe_route]]

## İlgili
- [[concepts/usd-rota-maliyeti]]
- [[entities/cost-model]]

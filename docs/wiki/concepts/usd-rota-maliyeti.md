---
title: USD rota maliyeti
category: concept
tags: [routing, maliyet, persona, VARSAYIM, usd]
date: 2026-07-18
status: active
---

# USD rota maliyeti

## Tanım
USD rota maliyeti, bir rotanın zaman + yakıt + kaza + suç maruziyetini tek bir para birimine (USD) indirgeyen genelleştirilmiş maliyet fonksiyonudur. Farklı boyutları karşılaştırılabilir kılar ve persona ağırlıklarıyla iş kararına bağlar. Katsayılar aktüeryal/iş VARSAYIMlarıdır (model çıktısı değil) ve öyle beyan edilir.

## RoadRisk'te nasıl kullanılıyor
Kenar başına `cost_model.edge_cost`/`cost_breakdown` dört bileşen üretir: `time_usd` (value_of_time_usd_per_min), `fuel_usd` (fuel_price × tüketim), `crash_usd` (λ·kaza maruziyeti), `crime_usd` (μ·suç maruziyeti). `compute_routes` persona verildiğinde `w_cost` ağırlığıyla "önerilen" rotayı bulur ve en hızlıya karşı $ kıyası (`cost_comparison`) döner. Persona boş alanları `route_cost` genel varsayılanlarından doldurulur (value_of_time=0.75, fuel=1.35, 12 L/100km). [VARSAYIM: tüm katsayılar config'te açık, kullanıcı-ayarlı.]

## Anahtar noktalar
- Tek para birimi → çok-boyutlu kıyas mümkün.
- Persona `lambda_crash`/`mu_crime` ağırlıklarıyla risk toleransını ayarlar.
- Katsayılar VARSAYIMdır; yanıtta öyle işaretlenir.

## Kaynaklar
- [[sources/code/routing-safe_route]]
- [[sources/code/config]]

## İlgili
- [[entities/cost-model]]
- [[concepts/pareto-cephesi]]

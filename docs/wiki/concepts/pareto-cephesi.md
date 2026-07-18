---
title: Pareto cephesi
category: concept
tags: [routing, cok-amacli, pareto, maliyet]
date: 2026-07-18
status: active
---

# Pareto cephesi

## Tanım
İki çelişen amaç (burada operasyon maliyeti $ vs güvenlik maliyeti $) arasında, birini iyileştirmenin diğerini kötüleştirdiği "domine edilmeyen" çözümler kümesine Pareto cephesi denir. Karar vericiye tek bir "doğru" yol yerine dengelenmiş alternatifler sunar.

## RoadRisk'te nasıl kullanılıyor
`pareto_routes` iki bileşeni kenar başına bir kez hesaplar: `ops_usd` (zaman + yakıt) ve `safety_usd` (λ·kaza + μ·suç maruziyeti). Bir dizi α (0.25…4.0) için `w = ops + α·safety` ağırlığıyla Dijkstra koşar, üretilen yolları toplar ve domine edilenleri eler. Yanıt `method: "weighted_sum_scan"` ile açıkça beyan eder ki ağırlıklı-toplam taraması cephenin yalnız DIŞBÜKEY kısmını bulur — tam cephe hesabı demo bütçesi dışıdır. `recommended_index` α=1 (persona'nın kendi dengesi) yolunun cephedeki konumudur.

## Anahtar noktalar
- Dışbükeylik sınırı bilinçli ve API yanıtında beyan edilir (dürüstlük).
- Domine eleme: (ops, safety) ikilisinde kesin kötüler atılır.
- `/route/alternatives` endpoint'i persona zorunlu kılar.

## Kaynaklar
- [[sources/code/routing-safe_route]]

## İlgili
- [[concepts/usd-rota-maliyeti]]
- [[entities/cost-model]]

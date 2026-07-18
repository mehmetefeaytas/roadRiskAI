---
title: KsiService
category: entity
tags: [servis, ksi, oncelik, siddet-agirlik, belediye]
date: 2026-07-18
status: active
---

# KsiService

## Nedir
`KsiService`, KSI (ölüm/ağır yaralanma — Killed or Seriously Injured) ağırlıklandırma servisidir. `RiskService` üzerine kurulur ve `api-main` tarafından bölge yüklenirken (`KsiService.load`) örneklenir; bir segmentin ham risk skorunu şiddet ağırlıklarıyla harmanlayarak belediye önceliklendirmesi için bir KSI skoru üretir.

## Neden önemli
Ham kaza olasılığı, ölümlü/yaralanmalı kazaları maddi-hasarlı kazalardan ayırmaz. KSI servisi öncelik/priority sıralamasını ölüm-ağır yaralanma ağırlıklı hale getirir; böylece belediyenin Top-N öncelik listesi "en çok can kaybı riski taşıyan" segmentleri öne çıkarır.

## Anahtar noktalar
- `api-main` içinde `RegionState.ksi` olarak taşınır; `/priority` ve `/simulate` endpoint'lerinde kullanılır.
- Simülasyonda ÖNCE/SONRA `ksi_score` farkı raporlanır (yol tasarımı what-if).
- KSI çıktısı GÖRELİ yüzdeliktir; "önlenen can" gibi mutlak sayı üretilmez (dürüstlük kuralı).

## Geçtiği kaynaklar
- [[sources/code/api-main]]

## İlgili
- [[entities/risk-service]]
- [[concepts/top-n-yakalama]]

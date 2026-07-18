---
title: adjacency
category: entity
tags: [komsuluk, graf, csr, propagasyon, ozellik]
date: 2026-07-18
status: active
---

# adjacency

## Nedir
`features/adjacency.py`, kavşak grafındaki segment komşuluğunu üreten modüldür. İki temel çıktı sunar: `adjacency_csr` (seyrek CSR matrisi + indeks) ve `neighbor_map` (segment → komşu segment listesi). Bu yapılar komşu-kaza ve komşu-suç sinyalinin propagasyonunda kullanılır.

## Neden önemli
Bir segmentin riski yalnız kendi geçmişine değil, kavşak komşularının yakın geçmişteki olay temposuna da bağlıdır. Komşuluk yapıları bu mekânsal yayılımı sızıntı-güvenli şekilde (yalnız `t`'den önceki olaylar) öznitelik olarak taşır.

## Anahtar noktalar
- `RiskService`, `adjacency_csr`'ı bir kez kurar (her skorlamada değil) — matvec önbelleği.
- `build_table._add_neighbor_history` ve suç modelinin `_add_neighbor_crime`'ı bu haritayı kullanır.
- Propagasyon 30 günlük pencere gibi zaman-sınırlı sayımlarla vektörize edilir.

## Geçtiği kaynaklar
- [[sources/code/features-build_table]]
- [[sources/code/models-predict]]

## İlgili
- [[entities/map-match]]
- [[concepts/ozellik-muhendisligi-boru-hatti]]

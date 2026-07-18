---
title: UncertaintyBands
category: entity
tags: [belirsizlik, band, kapsam, holdout]
date: 2026-07-18
status: active
---

# UncertaintyBands

## Nedir
`models/uncertainty.py` içindeki `UncertaintyBands`, bir risk skoru etrafında alt/üst belirsizlik bandı (`risk_lo`/`risk_hi`) üreten yapıdır. `interval` metodu bir risk dizisi için bant döndürür; `to_json`/`from_json` ile `uncertainty.json` artefaktı olarak taşınır.

## Neden önemli
Tek bir risk skoru, modelin ne kadar emin olduğunu göstermez. Belirsizlik bantları, skorun güven aralığını sunarak API ve raporların dürüst bir belirsizlik ifadesi göstermesini sağlar.

## Anahtar noktalar
- Bantlar EĞİTİME GİRMEMİŞ zamansal test dilimi üzerinde fit edilir; ampirik kapsam DOKUNULMAMIŞ ikinci yarıda ölçülür (hedef ~0.90).
- `RiskService` yüklüyse `score` çıktısına `risk_lo`/`risk_hi` ekler.
- `baseline.refit_uncertainty` ile tam retrain olmadan yeniden fit edilebilir.

## Geçtiği kaynaklar
- [[sources/code/models-baseline]]
- [[sources/code/models-predict]]

## İlgili
- [[concepts/belirsizlik-bandi]]

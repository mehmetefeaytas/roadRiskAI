---
title: Emerging-risk (yükselen risk)
category: concept
tags: [emerging, backtest, proaktif, dürüstlük]
date: 2026-07-18
status: active
---

# Emerging-risk (yükselen risk)

## Tanım
Emerging-risk, yakın geçmişte kazasız olduğu için reaktif hotspot analizinin TANIM GEREĞİ göremediği ama gelecekte kaza alan segmentleri yakalama kabiliyetidir. Proaktif katma değerin çekirdek kanıtıdır: model, geçmiş sayıma bakmadan riskli koşulları önceden görebiliyor mu?

## RoadRisk'te nasıl kullanılıyor
`_emerging_analysis` Top-N'de olup son 365 günde SIFIR kazası olan segmentleri bulur, bunlardan ay içinde gerçekten kaza alanları sayar. İddia yalnızca isabet, ŞANS taban çizgisinin belirgin üzerindeyse yapılır: `emerging_hits >= 3 VE > 2 × beklenen_rastgele_isabet`. Aksi halde "sonuç şans seviyesinden ayrışmıyor, proaktif öngörü iddiası DESTEKLENMEDİ" diye açıkça yazılır. Reaktif hotspot bu segmentleri yakın geçmişte kayıt olmadığı için listeleyemez.

## Anahtar noktalar
- Pencere `_EMERGING_WINDOW_DAYS` = 365 gün.
- Şans taban çizgisi: aday sayısı × ay-içi kazalı segment / toplam segment.
- İddia eşiği yüksek tutulur; abartma yok.

## Kaynaklar
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/proaktif-vs-reaktif]]

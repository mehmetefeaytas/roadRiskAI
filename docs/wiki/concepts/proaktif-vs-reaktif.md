---
title: Proaktif vs reaktif
category: concept
tags: [backtest, hotspot, model, dürüstlük]
date: 2026-07-18
status: active
---

# Proaktif vs reaktif

## Tanım
Reaktif yaklaşım (klasik hotspot) yalnız geçmiş kaza sayımına bakar: "nerede çok kaza oldu?" Proaktif yaklaşım (model) koşulları öğrenir: hava, yol tasarımı, zaman, komşuluk. Belediye satış sorusu şudur: "proaktif model reaktif hotspot'u geçer mi?" Yanıt tasarıma bağlıdır ve dürüstçe raporlanır.

## RoadRisk'te nasıl kullanılıyor
`backtest` her ay model Top-N ile hotspot Top-N'i (son ~3 yıl kaza sayımı en yüksek N segment) aynı ay-içi gerçek kazalara karşı kıyaslar. `_conclusion_lines` kazananı uydurmadan yazar: model her iki metrikte de öndeyse "önde", gerideyse "geride, olduğu gibi raporluyoruz", karışıksa "tek kazanan ilan etmek dürüst olmaz". Kök neden analizi negatif örnekleme tasarımına bağlanır: `segment_matched` tasarım tüm-şehir sıralamada hotspot'a yapısal avantaj verir; `random` tasarım sıralamayı hedefler.

## Anahtar noktalar
- İki liste ortalama örtüşmesi raporlanır (düşük örtüşme = farklı segmentler).
- Model koşullu ("bu segmentte hangi saat/hava riskli?") soruda değerli.
- Dürüstlük: model kaybederse gizlenmez, nedeni tartışılır.

## Kaynaklar
- [[sources/code/models-backtest]]

## İlgili
- [[concepts/emerging-risk]]
- [[concepts/negatif-ornekleme]]
- [[decisions/backtest-ground-truth-matched-crashes]]

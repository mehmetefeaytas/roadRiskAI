---
title: "visibility özniteliği düşürüldü"
category: decision
tags: [ozellik-muhendisligi, hava, veri-kalitesi]
date: 2026-07-18
status: active
---

# visibility özniteliği düşürüldü

## Karar
`visibility` (görüş mesafesi) hava özniteliği modelden düşürüldü.

## Gerekçe (neden)
Kullanılan ERA5 / Open-Meteo arşivi bu değişkeni pratikte %100 null döndürür. Boş bir sütun için varsayılan/interpolasyon ile sahte değer üretmek, dürüstlük ilkesine aykırıdır ve modele gürültü sokar. Sinyal taşımayan özniteliği tamamen çıkarmak en temiz çözümdür.

## Sonuç / ödünleşim
Özellik seti sadeleşir ve veri bütünlüğü korunur; görüş mesafesinin taşıyabileceği olası kaza sinyalinden feragat edilir. İleride bu değişkeni güvenilir dolduran bir kaynak bulunursa yeniden değerlendirilebilir.

## Kaynaklar
- [[sources/code/features-build_table]]
- [[sources/code/config]]

## İlgili
- [[concepts/ozellik-muhendisligi-boru-hatti]]

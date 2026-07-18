---
title: "Narration sayı üretmez"
category: decision
tags: [llm, anlati, dogruluk]
date: 2026-07-18
status: active
---

# Narration sayı üretmez

## Karar
LLM anlatısı hiçbir sayı hesaplamaz veya üretmez; anlatıda geçen ve sunucu tarafından türetilemeyen bir sayı varsa çıktının tamamı reddedilir.

## Gerekçe (neden)
Tek bir uydurma sayı bile tüm dürüstlük garantisini bozar. LLM'in metni akıcılaştırma rolü ile sayısal doğruluk sorumluluğu ayrıştırılır: sayılar yalnızca sunucudaki deterministik hesaptan gelir, anlatı bunları yalnızca aktarır. Doğrulama filtresi, metindeki sayıların hepsinin kaynak değerlerden türetilebilir olmasını zorunlu kılar.

## Sonuç / ödünleşim
Anlatı katmanı güvenli hale gelir; buna karşılık meşru bir çıktı bile filtre tetiklendiğinde tümüyle reddedilebilir (yanlış pozitif riski). Determinizm ve güven, kapsama kaybına tercih edilir.

## Kaynaklar
- [[sources/code/product-narrate]]
- [[sources/code/product-reports]]

## İlgili
- [[concepts/sayi-dogrulama-filtresi]]
- [[concepts/sunucu-tarafi-yeniden-hesaplama]]

---
title: "lat/lon CV grubu, özellik değil"
category: decision
tags: [capraz-dogrulama, sizinti, mekansal]
date: 2026-07-18
status: active
---

# lat/lon CV grubu, özellik değil

## Karar
Enlem/boylam (lat/lon) modele öznitelik olarak verilmez; yalnızca çapraz doğrulama bölmelerinde gruplama anahtarı olarak kullanılır.

## Gerekçe (neden)
Koordinatlar özellik olursa model belirli segmentleri konumlarından ezberler ve mekânsal genelleme yeteneği şişirilmiş görünür. Koordinatı yalnızca CV grubu yapmak, aynı bölgenin eğitim ve doğrulama bölmelerine dağılmasını engeller; böylece modelin görmediği konumlarda ne kadar genellediği dürüstçe ölçülür.

## Sonuç / ödünleşim
Doğrulama skorları daha düşük ama daha gerçekçi olur. Konumun taşıdığı gerçek sinyalden (örn. kavşak yoğunluğu) doğrudan yararlanılmaz; bu sinyaller ancak açık, üretilmiş özniteliklerle modele girmelidir.

## Kaynaklar
- [[sources/code/models-baseline]]

## İlgili
- [[concepts/mekansal-capraz-dogrulama]]

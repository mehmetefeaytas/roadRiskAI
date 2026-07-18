---
title: "Override yalnız yol özniteliğini etkiler"
category: decision
tags: [what-if, karsi-olgu, dogruluk]
date: 2026-07-18
status: active
---

# Override yalnız yol özniteliğini etkiler

## Karar
What-if (senaryo) override yalnızca `_add_road` adımını, yani yol özniteliklerini etkiler; komşuluk ve tarihsel kaza sayımları override'dan etkilenmez.

## Gerekçe (neden)
Komşu ve tarihsel kaza sayımları gerçekleşmiş kaza geçmişine bağlıdır, yol tasarımına değil. Bir kullanıcı yolun tasarımını (örn. şerit, hız sınıfı) değiştirdiğinde geçmişte olmuş kazaları geriye dönük değiştirmek dürüstlük dışıdır. Bu nedenle override yalnızca tasarımla doğrudan ilişkili öznitelikleri değiştirir.

## Sonuç / ödünleşim
Karşı-olgu simülasyonu gerçekçi ve savunulabilir kalır; ancak yol değişiminin uzun vadede kaza geçmişine yansıyacak dolaylı etkileri modellenmez (bilinçli sınırlama).

## Kaynaklar
- [[sources/code/models-predict]]

## İlgili
- [[concepts/karsi-olgu-simulasyon]]
- [[entities/risk-service]]

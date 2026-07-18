---
title: "Sınıf ağırlığı vs ADASYN"
category: decision
tags: [dengesiz-veri, catboost, ornekleme]
date: 2026-07-18
status: active
---

# Sınıf ağırlığı vs ADASYN

## Karar
Sınıf dengesizliği sınıf-ağırlığı ile ele alınır (`auto_class_weights=Balanced`); ADASYN gibi sentetik aşırı-örnekleme varsayılan değildir.

## Gerekçe (neden)
ADASYN sürekli özellik uzayında komşuluk üzerinden sentetik örnek üretir ve kategorik `highway` gibi öznitelikleri doğrudan desteklemez; bu tür değişkenler için anlamsız ara değerler doğurur. Sınıf-ağırlığı ise ham veriyi bozmadan kayıp fonksiyonunda nadir sınıfı yükseltir ve CatBoost'un kategorik desteğiyle uyumludur.

## Sonuç / ödünleşim
Veri dağılımı korunur, boru hattı basitleşir ve sızıntı riski azalır. Aşırı-örnekleme ile elde edilebilecek olası duyarlılık artışından feragat edilir; gerekirse ADASYN opsiyonel bir yol olarak kalır.

## Kaynaklar
- [[sources/code/models-baseline]]

## İlgili
- [[entities/catboost]]

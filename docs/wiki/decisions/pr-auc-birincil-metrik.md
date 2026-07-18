---
title: "PR-AUC birincil metrik"
category: decision
tags: [metrik, degerlendirme, dengesiz-veri]
date: 2026-07-18
status: active
---

# PR-AUC birincil metrik

## Karar
Model değerlendirmesinde birincil metrik PR-AUC'tir; ROC-AUC yalnızca ikincil (referans) metrik olarak raporlanır.

## Gerekçe (neden)
Kaza nadir bir olaydır; taban oran (pozitif sınıf payı) çok düşüktür. Bu koşulda ROC-AUC yanıltıcıdır: bol miktardaki doğru negatifler skoru şişirir ve zayıf bir modeli bile yüksek gösterebilir. PR-AUC ise pozitif sınıfın kesinlik/duyarlılık dengesine odaklanır; taban orana göre elde edilen lift anlamlı biçimde ölçülür.

## Sonuç / ödünleşim
PR-AUC daha muhafazakâr ve gerçekçi bir başarı sinyali verir; farklı taban oranlı bölgeler/dönemler arasında doğrudan karşılaştırma yapmak zorlaşır (PR-AUC taban orana duyarlıdır). ROC-AUC yine de raporda tutularak literatürle kıyas kolaylığı korunur.

## Kaynaklar
- [[sources/code/models-baseline]]

## İlgili
- [[concepts/mekansal-capraz-dogrulama]]

---
title: "Suç modeli ortogonal"
category: decision
tags: [suc-indeksi, model-tasarimi, katmanlar]
date: 2026-07-18
status: active
---

# Suç modeli ortogonal

## Karar
Suç modeline kaza ve hava durumu verisi girdi olarak verilmez; suç katmanı diğer risk katmanlarından bağımsız (ortogonal) tutulur.

## Gerekçe (neden)
Katmanların ortogonal kalması, suç sinyalinin kaza/hava etkilerinden arındırılmış olarak izole ölçülmesini sağlar. Aksi halde katmanlar arası bilgi sızması sinyalleri birbirine karıştırır ve her katmanın kendi başına ne söylediği anlaşılamaz.

## Sonuç / ödünleşim
Her katman yorumlanabilir ve bağımsız doğrulanabilir kalır; katmanlar arası olası etkileşimlerden gelebilecek tahmin gücü tek modelde toplanmaz. Birleştirme, aşağı akışta ayrı bir adımda yapılır.

## Kaynaklar
- [[sources/code/models-crime_model]]

## İlgili
- [[concepts/suc-indeksi]]

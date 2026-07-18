---
title: "Config / Settings gizli ayrımı"
category: decision
tags: [config, gizlilik, sir-yonetimi]
date: 2026-07-18
status: active
---

# Config / Settings gizli ayrımı

## Karar
İş ayarları Config'te tutulur (YAML, commit'lenir); gizli ve ortama özgü değerler Settings'te tutulur (.env, commit edilmez) — örn. PeMS kimlik bilgileri, Mapbox anahtarı.

## Gerekçe (neden)
Sırların sürüm kontrolüne sızmaması gerekir. İş mantığını belirleyen ayarları (model parametreleri, eşikler) sürümlenebilir YAML'da tutmak izlenebilirliği sağlar; kimlik bilgisi ve API anahtarı gibi hassas değerleri .env'de ayırmak sızıntıyı önler.

## Sonuç / ödünleşim
Ayar kaynağı ikiye bölünür (net sınır, iki dosya); iş ayarları denetlenebilir ve tekrarlanabilir kalırken sırlar güvende olur. Geliştiricinin bir değerin hangi tarafa ait olduğunu bilmesi gerekir.

## Kaynaklar
- [[sources/code/config]]

## İlgili
- [[entities/config-nesnesi]]
- [[entities/settings-env]]

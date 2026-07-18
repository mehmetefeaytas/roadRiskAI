---
title: "ORJSON + GZip performans"
category: decision
tags: [api, performans, serializasyon]
date: 2026-07-18
status: active
---

# ORJSON + GZip performans

## Karar
API varsayılan yanıt sınıfı `ORJSONResponse`'tur ve yanıtlar `GZipMiddleware` ile sıkıştırılır.

## Gerekçe (neden)
Büyük ölçekli (yaklaşık 27 bin feature'lık) GeoJSON yanıtlarının serileştirilmesi ve aktarımı darboğaz oluşturur. ORJSON standart JSON kodlayıcıya göre çok daha hızlı serileştirir; GZip ise ağ üzerinden gönderilen yükü küçülterek aktarım süresini düşürür.

## Sonuç / ödünleşim
Serileştirme ve aktarım hızlanır, bant genişliği tasarrufu sağlanır; GZip sıkıştırması sunucuda bir miktar CPU maliyeti getirir ve çok küçük yanıtlarda kazanç ihmal edilebilir olur.

## Kaynaklar
- [[sources/code/api-main]]

## İlgili
- [[entities/region-state]]

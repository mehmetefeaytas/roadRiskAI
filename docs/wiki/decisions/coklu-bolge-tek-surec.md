---
title: "Çoklu bölge tek süreç"
category: decision
tags: [mimari, bolge, api]
date: 2026-07-18
status: active
---

# Çoklu bölge tek süreç

## Karar
Beş bölge tek süreçte belleğe yüklenir; listedeki ilk slug birincil bölgedir ve istekte `region=` verilmezse istek birincil bölgeye gider.

## Gerekçe (neden)
Bölgeleri tek süreçte tutmak kaynak paylaşımını (bellek, model artefaktları) mümkün kılar ve tek deploy ile yönetilir. Birincil bölge varsayılanı, `region` parametresi göndermeyen eski istemcilerle geri uyumluluğu korur.

## Sonuç / ödünleşim
Tek süreç deploy'u basitleştirir ancak tüm bölgeleri birlikte yükler; bellek ayak izi tek bölgeye göre büyüktür ve bir bölgenin sorunları süreci etkileyebilir. Global durum, worker başına yüklenmenin doğru yönetilmesini gerektirir.

## Kaynaklar
- [[sources/code/api-main]]

## İlgili
- [[concepts/coklu-bolge-mimari]]
- [[entities/region-state]]
- [[sorunlar/modul-global-durum-worker]]

---
title: Deterministik fallback
category: concept
tags: [narration, fallback, dürüstlük, graceful]
date: 2026-07-18
status: active
---

# Deterministik fallback

## Tanım
Deterministik fallback, LLM kapalı, erişilemez, hatalı ya da çıktısı doğrulamadan geçemediğinde devreye giren, sabit şablonlu ve HİÇBİR sayı hesaplamayan güvenli metindir. LLM bir "iyileştirme" katmanıdır; olmasa da rapor tam ve dürüst çıkar.

## RoadRisk'te nasıl kullanılıyor
`narrate()` başarısızlıkta `None` döner; çağıran taraf (`/narrate`, `/report/render`) `deterministic_summary(facts)`'a düşer. Bu fonksiyon yalnızca verilen etiketli gerçek sayıları listeler; `detail=True` iken bölümlü rapor yapısıyla aynı üç sabit başlığı kullanır, böylece LLM kapalıyken de rapor anlamlı bölümlerle çıkar. Narration varsayılan KAPALIDIR (`narration.enabled=False`), yani commit'lenen artefaktlar deterministik kalır.

## Anahtar noktalar
- `narrate()` hiçbir koşulda exception sızdırmaz; en kötü `None`.
- Fallback metni sayı üretmez, yalnız gerçek değerleri sıralar.
- Rapor tamlığı LLM'e bağlı değildir.

## Kaynaklar
- [[sources/code/product-narrate]]
- [[sources/code/product-reports]]

## İlgili
- [[concepts/sayi-dogrulama-filtresi]]
- [[decisions/narration-varsayilan-kapali]]

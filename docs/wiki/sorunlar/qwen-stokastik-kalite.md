---
title: qwen2.5 Stokastik Kalite — İstenmeyen Sayı Sızıntısı
category: issue
tags: [llm, narration, ollama, dogrulama, fallback]
date: 2026-07-18
status: active
---

# qwen2.5 Stokastik Kalite — İstenmeyen Sayı Sızıntısı

## Belirti / risk
Yerel LLM (qwen2.5) istenmediği halde sıra numarası, yıl veya veride olmayan sayılar ekler. Üç deneme de reddedilirse `narrate()` sessizce `None` döner ve kullanıcı, LLM açık olsa bile deterministik şablon metni görür.

## Kök neden
`narrate.py` → `narrate()` her denemede `_request_narration` çıktısını `_strip_enumeration` ile temizler, sonra `_validate_numbers` ile doğrular. Stokastiklik nedeniyle sızan bir sayı denemeyi düşürür; döngü `_VALIDATION_ATTEMPTS = 3` kez yeniden örnekler. Üçü de geçemezse `return None` → çağıran `deterministic_summary`'ye düşer. Ağ/servis hatası da anında `None` verir. Dürüstlük korunur, ama kalite/kullanılabilirlik sessizce düşer.

## Etkilenen yerler
- `product/narrate.py` → `narrate`, `_strip_enumeration`, `_validate_numbers`, `_request_narration`

## Öneri / durum
Tasarım gereği güvenli-varsayılan (uydurma yerine fallback). İzleme için reddedilme oranı metriklenebilir. Açık.

## Kaynaklar
- [[sources/code/product-narrate]]

## İlgili
- [[concepts/sayi-dogrulama-filtresi]]
- [[concepts/deterministik-fallback]]
- [[sorunlar/num-ok-yanlis-pozitif]]

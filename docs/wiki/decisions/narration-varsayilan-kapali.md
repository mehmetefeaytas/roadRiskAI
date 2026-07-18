---
title: "Narration varsayılan kapalı"
category: decision
tags: [llm, anlati, determinizm, config]
date: 2026-07-18
status: active
---

# Narration varsayılan kapalı

## Karar
Anlatı üretimi (narration) varsayılan olarak KAPALIdır (config `enabled=false`); ortam değişkeni (env) ile açılabilir.

## Gerekçe (neden)
Commit'lenen artefaktların (rapor, çıktı) deterministik ve yeniden üretilebilir kalması gerekir. LLM anlatısı stokastik olduğundan varsayılan olarak açık olması, aynı girdiden farklı çıktılar doğurur ve sürüm kontrolünü kirletir. Kapalı varsayılan güvenli temeldir; ihtiyaç duyulan ortamda env override ile etkinleştirilir.

## Sonuç / ödünleşim
Varsayılan davranış tekrarlanabilir; anlatının katkısı yalnızca bilinçli olarak açıldığında devreye girer. Kullanıcı zenginleştirilmiş metin için ek bir yapılandırma adımı yapmak zorundadır.

## Kaynaklar
- [[sources/code/config]]
- [[sources/code/product-narrate]]

## İlgili
- [[concepts/deterministik-fallback]]
- [[entities/ollama-qwen]]

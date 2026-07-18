---
title: ollama + qwen2.5
category: entity
tags: [llm, ollama, qwen, narration, yerel]
date: 2026-07-18
status: active
---

# ollama + qwen2.5

## Nedir
ollama, yerel bir LLM servis çalıştırıcısıdır; RoadRisk AI narration katmanı bunun üzerinden `qwen2.5:7b-instruct` modelini kullanır. `product-narrate`, gerçek model sayılarını Türkçe düzyazıya çevirmek için `{base_url}/api/generate` uç noktasını düşük sıcaklıkta (varsayılan 0.2) çağırır.

## Neden önemli
Anlatı katmanı YENİ sayı üretmemelidir. Yerel LLM, düşük sıcaklık + kısıtlı prompt + sayısal doğrulama filtresi ile yalnız verilen gerçek değerleri yeniden ifade eder. Yerel çalışması, verinin dış servise gönderilmemesini sağlar.

## Anahtar noktalar
- Varsayılan KAPALI: commit'lenen artefaktlar deterministik kalır; `narration.enabled` veya `ROADRISK_LLM_ENABLED` ile açılır.
- `base_url` varsayılanı `http://localhost:11434`, model `qwen2.5:7b-instruct`.
- Ağ/servis hatası veya doğrulama başarısızlığında `narrate` `None` döner → deterministik metne düşülür.

## Geçtiği kaynaklar
- [[sources/code/product-narrate]]

## İlgili
- [[concepts/sayi-dogrulama-filtresi]]
- [[decisions/narration-varsayilan-kapali]]

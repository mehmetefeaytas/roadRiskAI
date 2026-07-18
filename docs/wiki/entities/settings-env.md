---
title: Settings (.env)
category: entity
tags: [config, pydantic-settings, gizli, env, kimlik]
date: 2026-07-18
status: active
---

# Settings (.env)

## Nedir
`config.py` içindeki `Settings`, pydantic-settings tabanlı bir sınıftır ve `.env` dosyasındaki opsiyonel gizli/ortam değerlerini okur: `mapbox_token`, `api_host`/`api_port`, PeMS trafik kimlik bilgileri (`pems_username`/`pems_password`) ve narration LLM bayrağı (`llm_enabled`, `ROADRISK_LLM_ENABLED`/`LLM_ENABLED` alias'larıyla).

## Neden önemli
Gizli değerler `Config`'ten (config.yaml) bilinçli olarak ayrılır: `config.yaml` versiyonlanır ama `.env` asla commit edilmez. Bu ayrım kimlik bilgilerinin ve token'ların depoya sızmasını önler.

## Anahtar noktalar
- `get_settings` `lru_cache` ile tek sefer yüklenir.
- `extra="ignore"` — tanımsız env değişkenleri sessizce yok sayılır.
- `llm_enabled` env değeri `NarrationConfig.enabled`'ı geçersiz kılar (çift-kademeli açma).

## Geçtiği kaynaklar
- [[sources/code/config]]

## İlgili
- [[entities/config-nesnesi]]
- [[decisions/config-settings-gizli-ayrimi]]

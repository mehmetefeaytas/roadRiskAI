---
title: Config nesnesi
category: entity
tags: [config, pydantic, yapilandirma, kok-nesne]
date: 2026-07-18
status: active
---

# Config nesnesi

## Nedir
`config.py` içindeki `Config`, `config.yaml`'ın tipli (Pydantic v2) karşılığıdır. Bölge adı, bbox, tarih aralığı, hedef, negatif örnekleme, KSI şiddet ağırlıkları ve tüm alt-config'leri (`ModelConfig`, `CrimeConfig`, `RouteCostConfig`, `PricingConfig`, `WeatherAlertsConfig`, `NarrationConfig`, `Paths`) barındıran kök nesnedir.

## Neden önemli
Tüm modüller ayarları buradan alır; sabit değerler koda gömülmez. `load_config` bir bölge yaml'ını taban config'in üzerine derin-birleştirir (`_deep_merge`) — böylece bölge değişimi yalnız farklılaşan anahtarları tanımlar. Bu, çoklu-bölge mimarisinin yapılandırma temelidir.

## Anahtar noktalar
- `get_config` `lru_cache` ile süreç boyunca tek sefer yüklenir.
- Doğrulayıcılar: geçerli enlem/boylam, `date_end >= date_start`.
- `crime` alanı `None` olabilir (suç katmanı opsiyonel); gizli değerler `Config`'te DEĞİL `Settings`'te tutulur.

## Geçtiği kaynaklar
- [[sources/code/config]]

## İlgili
- [[entities/settings-env]]
- [[concepts/coklu-bolge-mimari]]
- [[decisions/config-settings-gizli-ayrimi]]

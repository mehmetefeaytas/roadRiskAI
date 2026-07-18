---
title: config.py — Pydantic v2 tipli yapılandırma yükleyici
category: source
tags: [config, pydantic, settings, coklu-bolge, deep-merge, env, durustluk]
source: raw/code/config.py
date: 2026-07-18
status: active
---

# config.py — Pydantic v2 tipli yapılandırma yükleyici

## TL;DR

Pydantic v2 ile tipli yapılandırma yükleyici. `config/config.yaml`'ı (varsa opsiyonel
`config/regions/<region>.yaml` ile derin-birleştirerek) okur, doğrular ve tüm modüllere
tek merkezden ayar sağlar — sabit değerler koda gömülmez. Gizli/ortam değerleri (Mapbox,
PeMS kimliği, LLM bayrağı) ayrı bir `Settings` sınıfıyla `.env`'den okunur ve commit
edilmez. Çok-bölgeli mimari (bölge swap), taban config'in üzerine yalnız farklılaşan
anahtarları tanımlayan bölge YAML'ının derin-birleştirilmesiyle çalışır.

## Ana sorumluluklar

- **Yükleme + doğrulama:** `load_config(path, region)` YAML okur, bölge override'ını
  `_deep_merge` ile uygular ve `Config.model_validate` ile tipler.
- **Tek yükleme:** `get_config` / `get_settings` `@lru_cache(maxsize=1)` ile süreç
  boyunca tek sefer yükler.
- **Bölge model dizini:** `resolve_models_dir(slug, cfg)` API çoklu-bölge yüklemesi için
  artifact dizinini çözer.
- **Tipli şema:** iç içe Pydantic modelleriyle her ayar grubunu doğrular.

## Tasarım ve kararlar

- **Pydantic v2 (sabitleri koddan ayır):** tüm eşikler/katsayılar YAML + tipli modelde;
  koda gömülmez.
- **Derin-birleştirme bölge override:** `_deep_merge` iç içe sözlükleri birleştirir
  (override kazanır), böylece bölge YAML'ı yalnız delta tanımlar.
- **lru_cache tek yükleme:** süreç boyunca paylaşımlı tek Config/Settings örneği.
- **Config vs Settings ayrımı:** `Config` iş/model ayarları (commit edilir); `Settings`
  gizli `.env` değerleri (Mapbox token, PeMS kimliği — asla commit edilmez). Bkz.
  [[decisions/config-settings-gizli-ayrimi]].
- **Narration varsayılan kapalı:** `NarrationConfig.enabled=False`; commit'lenen
  artifact'lar deterministik kalır, çalışan instance `narration.enabled` veya
  `ROADRISK_LLM_ENABLED` ile açar. Bkz. [[decisions/narration-varsayilan-kapali]].
- **`visibility` düşürüldü:** hava değişkenleri config'ten gelir; ERA5 null döndürdüğü
  için visibility modelden çıkarılır. Bkz. [[decisions/visibility-dusuruldu]].
- **models_dir kural + override:** `cfg.models_dir` açık beyan → aksi halde kural
  (`san_francisco` → `models/`, diğerleri → `models/<slug>`).
- **Dürüstlük etiketleri şemada:** `PricingConfig` aktüeryal **VARSAYIM** (base_rate,
  risk_load), `WeatherAlertsConfig` **KURAL** eşikleri, `CrimeConfig` indeks (tahmin
  modeli değil) olarak belgelenmiştir.

## Öne çıkan entity'ler

- `Config` — kök model (region_name, bbox, date aralığı, neg_pos_ratio, neg_sampling,
  lambda_risk, severity_weights, paths...).
- `Settings` — `.env`: mapbox_token, api_host/port, pems_username/password,
  `llm_enabled` (`ROADRISK_LLM_ENABLED`/`LLM_ENABLED` alias).
- `BBox` (WGS84 + lat/lon doğrulama + `centroid`), `ModelConfig` (CatBoost
  hiperparametreleri, temporal_holdout_date), `CrimeConfig` (Socrata/ArcGIS, kernel,
  field_map, category_weights, coverage_note), `RouteCostConfig`, `PersonaConfig`,
  `PricingProfile`/`PricingConfig` (aktüeryal VARSAYIM), `WeatherAlertsConfig` (KURAL
  eşik), `NarrationConfig` (varsayılan kapalı), `Paths`.
- `load_config`, `get_config`, `get_settings`, `resolve_models_dir`, `_deep_merge`.
- Modül sabitleri: `REPO_ROOT`, `DEFAULT_CONFIG_PATH`, `REGIONS_DIR`.

## Gotcha / dikkat

- **`_deep_merge` listeleri EZER, birleştirmez:** bölge YAML'ındaki bir liste taban
  listeyi tamamen değiştirir (ekleme yapmaz). Bkz. [[sorunlar/deep-merge-liste-ezme]].
- **İki farklı model-dizin mekanizması:** `ROADRISK_MODELS_DIR` ortam değişkeni EĞİTİM
  süreçleri içindir (`baseline.MODELS_DIR` modül sabiti); API bölge başına
  `resolve_models_dir` kullanır — ikisini karıştırma.
- **`REPO_ROOT` dosya konumuna bağlı:** `Path(__file__).resolve().parents[2]`; modül
  taşınırsa yol kırılır.
- **`Paths.resolved()` yan etkili:** çağrıldığında dizini `mkdir(parents=True,
  exist_ok=True)` ile oluşturur.

## Kaynaklar

- [[sources/code/config]] — bu sayfanın kaynağı (`raw/code/config.py`).

## İlgili

- [[entities/config-nesnesi]] · [[entities/settings-env]]
- [[concepts/coklu-bolge-mimari]] · [[concepts/usd-rota-maliyeti]]
- [[decisions/config-settings-gizli-ayrimi]] · [[decisions/narration-varsayilan-kapali]] · [[decisions/visibility-dusuruldu]]
- [[sorunlar/deep-merge-liste-ezme]]
- [[sources/code/api-main]] · [[sources/code/models-baseline]]

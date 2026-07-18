---
title: data/weather.py — Open-Meteo arşiv + forecast ingestion
category: source
tags: [data-ingestion, hava-durumu, open-meteo, arsiv, forecast, grid, tenacity]
source: raw/code/data-weather.py
date: 2026-07-18
status: active
---

# data/weather.py — Open-Meteo arşiv + forecast ingestion

## TL;DR

Open-Meteo'nun **ücretsiz, anahtarsız** API'lerinden saatlik hava değişkenlerini
indirir: geçmiş için arşiv API (`fetch_weather`), gelecek 48s için forecast API
(`fetch_forecast`). `weather_grid_step_deg` 0 ise tek nokta (bbox merkezi), >0 ise
bbox içi grid noktaları çekilir. Ham JSON'lar `raw/weather/` altında cache'lenir; arşiv
sonucu uzun formatta `interim/weather.parquet`'e yazılır. Kritik nokta: arşiv ve
forecast **aynı kolon şemasını** üretir, böylece downstream kaynaktan bağımsız kalır.

## Ana sorumluluklar

- **Grid üretimi:** `_grid_points(cfg)` `_frange` ile güney→kuzey ve batı→doğu adımlı
  (lat, lon) kartezyen çarpımı; `step <= 0` ise `[bbox.centroid]`.
- **Arşiv indirme:** `_request_range` verilen `[start, end]` aralığı için arşiv JSON'u
  çeker; `_request_point` config aralığı için buna delege eder. `_fetch_point_json` her
  noktayı `point_{lat}_{lon}.json` olarak cache'ler.
- **Birleştirme:** `_point_frame` tek noktanın JSON'unu uzun DataFrame'e çevirir
  (`time_utc`, `lat`, `lon` + her `weather_variables` kolonu); `fetch_weather` tüm
  noktaları birleştirir, sıralar ve parquet'e yazar.
- **Forecast:** `_request_forecast` `forecast_days=3` ile 48s penceresini güvenle
  kapsar; `fetch_forecast` bbox merkezi için TTL'li cache (`forecast.json`) kullanır.

## Tasarım ve kararlar

- **Replay/forecast kaynak-bağımsızlığı (parite):** forecast, arşivle AYNI
  `weather_variables` listesini ister ve `_point_frame` ile AYNI kolonları üretir;
  şema eşitliği testle doğrulanır. Böylece `_add_weather` her iki kaynağı da aynı
  şekilde işler. Bkz. [[concepts/replay-vs-forecast]].
- **DÜRÜSTLÜK etiketi:** forecast satırları TAHMİN'dir; API katmanında
  `mode="forecast"` ile geçmiş replay'den ayrık sunulur.
- **Tenacity ile dayanıklılık:** her iki istek de 5 denemeli exponential backoff;
  HTTP 429 (rate limit) ve 5xx yeniden denenebilir hata olarak fırlatılır.
- **Sabit kolon şeması:** yanıt bir değişkeni içermezse `_point_frame` o kolonu
  `[None]*len(times)` ile doldurur — kolon şeması sabit kalır, sahte değer değil NaN.
- **`timezone="GMT"`:** tüm zaman damgaları UTC tabanlı çekilir.

## Öne çıkan entity'ler

- `fetch_weather(cfg, *, use_cache=True)` — grid arşiv verisi; `interim/weather.parquet`.
- `fetch_forecast(cfg, *, use_cache=True)` — 48s tahmin, arşivle kolon-eş; TTL'li cache.
- `_grid_points`, `_frange` — grid nokta üretimi.
- `_request_range` / `_request_point` / `_request_forecast` — tenacity'li HTTP.
- `_point_frame`, `_fetch_point_json` — JSON→DataFrame ve cache.
- Sabitler: `ARCHIVE_URL`, `FORECAST_URL`, `_FORECAST_TTL_S=3600`,
  `WEATHER_PARQUET`, `FORECAST_JSON`.

## Gotcha / dikkat

- **`visibility` arşivde null:** Open-Meteo arşivi (ERA5) bu değişkeni %100 null
  döndürdüğünden öznitelik boru hattında düşürülür (sahte değer üretilmez). Bkz.
  [[decisions/visibility-dusuruldu]].
- **Forecast TTL 1 saat:** `forecast.json` cache'i `fetched_at`'ten 3600 s sonra bayat
  sayılır ve yeniden çekilir; tahmin sık değişir.
- **Arşiv ~5 gün gecikmeli:** son günler arşivde henüz olmayabilir — artımlı güncelleme
  (`data-update`) bu gecikmeyi (`min(date_end, bugün-5gün)`) hesaba katar.
- **Grid patlaması:** küçük `weather_grid_step_deg` çok sayıda nokta → çok istek üretir;
  tek nokta için 0 kullanılır.

## Kaynaklar

- [[sources/code/data-weather]] — bu sayfanın kaynağı (`raw/code/data-weather.py`).

## İlgili

- [[sources/code/features-build_table]] · [[sources/code/data-ingest]] · [[sources/code/data-update]]
- [[concepts/replay-vs-forecast]] · [[decisions/visibility-dusuruldu]]

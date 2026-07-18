---
title: api/main.py — FastAPI Çoklu-Bölge Servis Katmanı
category: source
tags: [api, fastapi, serving, coklu-bolge, http]
source: raw/code/api-main.py
date: 2026-07-18
status: active
---

# api/main.py — FastAPI Çoklu-Bölge HTTP Servis Katmanı

## TL;DR
RoadRisk AI'nin dış dünyaya açılan HTTP yüzü. `ROADRISK_REGIONS` ile birden çok şehri tek süreçte belleğe yükler ve gelen her isteği `region=` parametresine göre ilgili bölge durumuna yönlendirir. Risk, hava, rota, sigorta, simülasyon, anlatı ve rapor uçlarını tek bir FastAPI uygulamasında toplar.

## Ana sorumluluklar
- **Bölge yönetimi:** Birden çok bölgeyi başlangıçta yükler, her isteği doğru bölgeye çözer.
- **Endpoint grupları:**
  - *meta*: `/health`, `/regions`, `/models`
  - *risk*: `/risk/{id}`, `/hotspots`, `/priority`, `/segments` (GeoJSON)
  - *hava*: `/weather`, `/weather/alerts` (saf KURAL fonksiyonu)
  - *rota*: `/route`, `/route/alternatives` (Pareto), `/route/departure_scan`, `/route/batch`
  - *sigorta*: `/pricing/exposure`, `/pricing/claim`
  - *simülasyon*: `/simulate`
  - *anlatı + rapor*: `/narrate`, `/report/render`, `/report/list`, `/report/open/{name}`, `/report/weekly`, `/backtest/summary`
- **Zaman çözümü:** İstekleri replay (geçmiş) ve forecast (gelecek) modları arasında ayırır.
- **Sunucu-tarafı yeniden hesaplama:** Rapor bağlamını istemciden gelen sayılara güvenmeden yeniden üretir.

## Tasarım ve kararlar
- **`ORJSONResponse` (orjson):** ~27k öğeli GeoJSON çıktısının serileştirme hızı için tercih edilir. Bkz. [[decisions/orjson-gzip-performans]].
- **`GZipMiddleware`:** Büyük yanıtları sıkıştırır.
- **Tek süreç, çoklu bölge:** Her bölge için ayrı süreç yerine tek süreçte tüm bölgeler. Bkz. [[decisions/coklu-bolge-tek-surec]], [[concepts/coklu-bolge-mimari]].
- **`_resolve_time()`:** Replay/forecast ayrımını merkezîleştirir. Bkz. [[concepts/replay-vs-forecast]].
- **`_scored()` LRU saat önbelleği:** Skorlanmış sonuçları saat bazında önbelleğe alır.
- **`_build_report_ctx()`:** Rapor içeriğini sunucuda yeniden hesaplar. Bkz. [[concepts/sunucu-tarafi-yeniden-hesaplama]].
- **`_eval_weather_alerts()`:** Model içermeyen, saf kural tabanlı hava uyarısı fonksiyonu.
- **Geniş `except` kullanımı:** Bir alt bileşen çökse bile servisin ayakta kalması için graceful degradation. Bkz. [[concepts/graceful-degradation]].

## Öne çıkan entity'ler
- [[entities/region-state]] — `RegionState` dataclass'ı; bir bölgenin tüm servis durumunu (risk, ksi, suç, stgnn) tutar. `_regions` sözlüğü ve `_primary` global; `_r()` istekten bölgeyi çözer.
- [[entities/risk-service]] — segment/zaman risk skorlaması.
- [[entities/ksi-service]] — KSI (ölümlü/yaralanmalı) katmanı.
- [[entities/crime-index]] — suç indeksi katmanı.
- [[entities/stgnn-service]] — mekânsal-zamansal graf sinir ağı servisi.

## Gotcha / dikkat
- **`report_open` path-traversal koruması:** İstenen dosya adı `/`, `\`, `..` içeremez; `.html` uzantısı zorunlu; çözülen yolun ebeveyni (`parent.resolve()`) beklenen rapor dizinine eşit olmalı.
- **`_nearest_segment` O(n) düz Öklit taraması:** En yakın segment lineer tarama ile bulunur; ölçek büyüdükçe maliyetli. Bkz. [[sorunlar/nearest-segment-lineer-tarama]].
- **Modül-global durum:** `_regions`/`_primary` modül seviyesinde tutulur; çoklu worker senaryosunda dikkat gerektirir. Bkz. [[sorunlar/modul-global-durum-worker]].
- **`report_render` diğer handler'ları çağırır:** Raporu üretmek için diğer endpoint handler'larını doğrudan Python çağrısıyla, sahte bir `Response()` nesnesi geçirerek çalıştırır.
- **Geniş `except` blokları** hataları yutabilir; graceful degradation kasıtlı ama sessiz başarısızlık riski taşır.

## Kaynaklar
- Kaynak kod: `raw/code/api-main.py` → `src/roadrisk/api/main.py`

## İlgili
- [[sources/code/models-predict]]
- [[sources/code/product-reports]]
- [[sources/code/product-narrate]]
- [[sources/code/routing-safe_route]]
- [[sources/code/config]]
- [[concepts/coklu-bolge-mimari]]
- [[concepts/replay-vs-forecast]]
- [[concepts/sunucu-tarafi-yeniden-hesaplama]]
- [[concepts/graceful-degradation]]

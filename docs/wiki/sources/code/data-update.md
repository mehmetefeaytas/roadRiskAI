---
title: data/update.py — canlı artımlı veri güncelleme
category: source
tags: [data-ingestion, artimli-guncelleme, idempotent, pencere-sinirli, suc, hava, ccrs, insan-karari]
source: raw/code/data-update.py
date: 2026-07-18
status: active
---

# data/update.py — canlı artımlı veri güncelleme

## TL;DR

Üç kaynağı **pencere-sınırlı** (`cfg.date_end`) olarak artımlı günceller; pencere DIŞINA
asla veri çekilmez. Suç ve hava son kayıttan sonrasını `>` (kesin büyük) filtresiyle
**idempotent** ekler; CCRS yalnız pencere içi eksik yıl CSV'lerini indirir ve pencere
dışı yeni yılları **yalnız raporlar**. DÜRÜSTLÜK: veri uydurulmaz ve model/skorlar
OTOMATİK yeniden eğitilmez — retrain kararı insana aittir.

## Ana sorumluluklar

- **`update_crime(cfg)`:** mevcut `crime.parquet`'teki son yerel zaman damgasından
  sonrasını Socrata `$where` (`tfield > last_local and tfield <= date_end`) ile çeker,
  `clean_crime` ile temizler, `incident_dt_utc > last_utc` ile mükerrer eler, parquet'e
  ekler; **yeni kayıt geldiyse** `build_crime_index(cfg)` ile suç indeksini yeniden kurar.
- **`update_weather(cfg)`:** son saatten `min(date_end, bugün-5gün)` hedefine kadar her
  grid noktası için ek aralık indirir (`_request_range`), `time_utc > last_utc` ile
  mükerrer eler, sıralı parquet'e ekler; retrain'in otomatik olmadığını uyarır.
- **`update_crashes(cfg)`:** `_CRASHES_RESOURCE_IDS`'teki tüm yıllar için dosya varlığı
  kontrol edilir; pencere içi eksikler cache'li `download_crashes` ile tamamlanır;
  pencere dışı eksik yıllar YALNIZ raporlanır (`pencere_disi_eksik`).
- **`run_update(cfg)`:** üçünü sırayla koşup birleşik özet sözlük döndürür.

## Tasarım ve kararlar

- **Idempotentlik (`>` filtresi):** her kaynak son kayıttan KESİN sonrasını çeker;
  aynı çağrı iki kez koşsa da mükerrer eklenmez. Ek olarak temizlik sonrası tekrar
  `> last_utc` güvenlik filtresi uygulanır.
- **Pencere hiç genişletilmez:** bitiş her zaman `cfg.date_end` ile sınırlıdır; yeni
  CCRS yılı bulunsa bile pencere DEĞİŞTİRİLMEZ — genişletme kararı insana aittir
  (raporlama gecikmesi analizi gerekir).
- **Arşiv gecikmesi payı (KURAL):** hava hedef bitişi `bugün - _ARCHIVE_LAG_DAYS(=5)`
  ile de sınırlanır; arşiv ~5 gün gecikmeli yayımlanır.
- **Retrain insan kararı (DÜRÜSTLÜK):** veri güncellense de model tablosu ve skorlar
  otomatik yeniden eğitilmez; hava güncellemesinde bu açıkça `warning` ile loglanır.
- **Suç indeksi koşullu yeniden kurulur:** yalnız gerçekten yeni suç kaydı eklendiğinde
  `build_crime_index` çağrılır (boşuna yeniden hesaplama yok).

## Öne çıkan entity'ler

- `update_crime(cfg)` → `{"yeni_kayit", "son_tarih", "durum"}`.
- `update_weather(cfg)` → `{"yeni_satir", "son_zaman", "durum"}`.
- `update_crashes(cfg)` → `{"indirilen", "pencere_disi_eksik", "durum"}`.
- `run_update(cfg=None)` → `{"crime", "weather", "crashes"}` birleşik özet.
- Sabit: `_ARCHIVE_LAG_DAYS=5`. Yeniden kullanılan crime yardımcıları:
  `_time_field`, `_select_fields`, `_fetch_page`, `clean_crime`, `PAGE_SIZE`.

## Gotcha / dikkat

- **ArcGIS artımlı desteklenmiyor:** `update_crime` `arcgis_urls` doluysa (Sacramento)
  `durum="desteklenmiyor"` döner ve atlar — yalnız Socrata artımlıdır (B1 iş kolu
  ekleyecek). `getattr` ile alan yokluğuna dayanıklı.
- **Çok sayıda "durum" erken çıkışı:** `kapali`/`parquet_yok`/`parquet_bos`/`guncel`
  gibi durumlarda iş yapılmadan dönülür; çağıran özeti kontrol etmeli (sessiz no-op
  görünümü).
- **Suç güncellemesi tam indirmeye bağımlı:** parquet yoksa/boşsa artımlı çalışmaz;
  önce `python -m roadrisk.data.crime` ile tam indirme gerekir.
- **Hava başlangıcı son saatten +1:** `start = (last_utc + 1h).date()`; `start > end`
  ise güncel sayılır ve istek atılmaz.

## Kaynaklar

- [[sources/code/data-update]] — bu sayfanın kaynağı (`raw/code/data-update.py`).

## İlgili

- [[sources/code/data-crime]] · [[sources/code/data-weather]] · [[sources/code/features-crime_index]]
- [[sources/code/data-crashes]]

---
title: data/exposure.py — Caltrans PeMS trafik hacmi (exposure)
category: source
tags: [data-ingestion, exposure, trafik-hacmi, pems, caltrans, gercek-veri, kaba-tahmin, parite]
source: raw/code/data-exposure.py
date: 2026-07-18
status: active
---

# data/exposure.py — Caltrans PeMS trafik hacmi (exposure)

## TL;DR

Segment × saat × haftaiçi/sonu **tahmini saatlik trafik hacmi** tablosu üretir. Otoyol
segmentleri, ≤500 m içindeki en yakın **PeMS istasyonunun** gerçek saat-of-day ×
haftaiçi/sonu ortalama akış profilini alır (`source="pems_station"`, GERÇEK ölçüm
ortalaması). Diğer şehir içi segmentler, ağ ortalama profil ŞEKLİ × yol-sınıfı ölçek
katsayısı ile tahmin edilir (`source="class_profile"`, KABA TAHMİN — etiketli VARSAYIM).
Çıktı `processed/exposure.parquet`; her satır hangi yöntemin kullanıldığını `source`
kolonuyla söyler.

## Ana sorumluluklar

- **İstasyon metadata:** `_station_meta` `d04_text_meta_*.txt`'yi okur, `Type == "ML"`
  (mainline) ve bbox filtreler.
- **İstasyon profilleri:** `_station_profiles` aylık `d04_text_station_hour_*.txt.gz`
  dosyalarından istasyon × saat × haftaiçi/sonu **ortalama** `total_flow` hesaplar.
- **Eşleştirme:** `build_exposure` segment centroidlerini metrik CRS'e (EPSG:32610)
  projekte edip `cKDTree` ile en yakın istasyonu bulur; otoyol sınıfı VE `dist <= 500 m`
  koşulunu sağlayan segmentler istasyona eşlenir.
- **Tahmin birleştirme:** eşleşenler gerçek istasyon profilini, kalanlar ağ-ortalama
  profil × `_CLASS_SCALE[highway]` (yoksa `_DEFAULT_SCALE=0.05`) tahminini alır;
  `est_hourly_volume` ve `source` üretilir.
- **Serving eki:** `_add_exposure(df, exposure)` `est_hourly_volume`'ü
  `(segment_id, hour, is_weekend)` ile merge eder — eğitim ve serving aynı fonksiyon.

## Tasarım ve kararlar

- **İki-yöntem + etiket (DÜRÜSTLÜK):** PeMS istasyonları neredeyse yalnız
  otoyollardadır; şehir içi ölçüm yoktur. Ölçüm UYDURULMAZ — sınıf-profili KABA
  TAHMİN olarak `source="class_profile"` ile işaretlenir. Katsayılar (`_CLASS_SCALE`)
  tipik göreli hiyerarşi VARSAYIMLARIDIR, ölçüm değildir. Bkz.
  [[concepts/usd-rota-maliyeti]].
- **Eğitim/serving paritesi:** `_add_exposure` her iki tarafta aynı çalışır; `exposure`
  None ise hacim kolonu HİÇ eklenmez (etiketli config-off, sahte hacim yok). Bkz.
  [[concepts/serving-egitim-paritesi]].
- **Metrik CRS ile mesafe:** eşleşme yarıçapı (500 m) doğru ölçülsün diye koordinatlar
  EPSG:32610'a projekte edilir; `cKDTree` ile hızlı en-yakın-komşu.
- **Otoyol sınıfları:** `_FREEWAY_CLASSES = motorway/trunk + link'leri` istasyon
  eşleşmesine aday sayılır.

## Öne çıkan entity'ler

- `build_exposure(cfg=None)` — tabloyu üretir; `processed/exposure.parquet` yazar.
- `load_exposure(cfg=None)` — parquet'i yükler; yoksa `None` (katman kapalı).
- `_add_exposure(df, exposure)` — hacim özniteliği ekleyen parite fonksiyonu.
- `_station_meta`, `_station_profiles` — PeMS metadata + profil.
- Sabitler: `_MATCH_RADIUS_M=500.0`, `_METRIC_CRS="EPSG:32610"`, `_CLASS_SCALE`,
  `_DEFAULT_SCALE=0.05`, `_FREEWAY_CLASSES`, `EXPOSURE_PARQUET`.

## Gotcha / dikkat

- **Ham PeMS dosyaları elle indirilir:** PeMS Data Clearinghouse ücretsiz hesap ister;
  `d04_text_meta_*.txt` ve `d04_text_station_hour_*.txt.gz` `raw/pems/` altında BEKLENİR,
  yoksa `FileNotFoundError`.
- **station_hour kolonları başlıksız:** sabit indekslerle okunur (0=ts, 1=station,
  9=total_flow); dosya şeması değişirse sessizce yanlış kolon.
- **`class_profile` mutlak sayı değil:** şehir içi hacimler göreli/kaba; API/UI/README
  bunu "kaba tahmin" olarak etiketler — mutlak trafik olarak yorumlanmamalı.
- **`exposure=None` → kolon yok:** parquet üretilmemişse hacim özniteliği tabloya hiç
  girmez; model o sinyalsiz eğitilir/servis edilir (parite korunur ama sinyal kaybolur).

## Kaynaklar

- [[sources/code/data-exposure]] — bu sayfanın kaynağı (`raw/code/data-exposure.py`).

## İlgili

- [[sources/code/features-build_table]] · [[sources/code/models-predict]] · [[sources/code/features-map_match]]
- [[concepts/usd-rota-maliyeti]] · [[concepts/serving-egitim-paritesi]]

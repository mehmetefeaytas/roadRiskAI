---
title: models/pricing.py — Sigorta Fiyatlama + Hasar Bağlamı
category: source
tags: [sigorta, fiyatlama, maruziyet, prim, aktueryal, persentil, faz-s1]
source: raw/code/models-pricing.py
date: 2026-07-18
status: active
---

# models/pricing.py — Sigorta Poliçe Fiyatlama + Hasar Doğrulama Bağlamı

## TL;DR
İki sigorta ürünü sunar. (1) **Yıllık maruziyet skoru** — bir adres/rotanın segment risklerinin zaman-ağırlıklı toplamı; temsili bir yıllık ızgara (4 mevsim × hafta içi/sonu × 24 saat = 192 nokta) üzerinden GERÇEK modelle (`RiskService.score_timeline`) skorlanır → poliçe primi tabanı. (2) **Hasar bağlamı** — bildirilen bir yer-zamanın o andaki risk skoru + ağ persentili ("bu nokta o saatte 95. persentildeydi") + belirsizlik bandı. DÜRÜSTLÜK: prim rakamı modelden GELMEZ; maruziyet gerçek modelden türetilir, prim = `base_rate + risk_load · maruziyet · profil_çarpanı` formülüyle hesaplanır ve katsayılar config'teki açık AKTÜERYAL VARSAYIMLARDIR. Persentil GERÇEK skor dağılımındandır.

## Ana sorumluluklar
- **Temsili ızgara (`_grid_timestamps`):** Veri penceresi içinde 4 mevsim × (hafta içi + hafta sonu) × 24 saat = 192 temsili zaman damgası üretir; maruziyet gün/saat/mevsim dağılımını dengeli örnekler (replay skorlanabilir).
- **Yıllık maruziyet (`annual_exposure`):** Her segment için `score_timeline` ile zaman-ağırlıklı ortalama risk hesaplar; maruziyet = `(mean_risk/100) · uzunluk_km` (mesafe-ağırlıklı, `cost_model` deseni); toplam maruziyet-km + segment kırılımı döner.
- **Prim (`price_policy`):** `prim = base_rate_usd + risk_load_usd_per_exposure_km · profil_çarpanı · maruziyet_km`; bilinmeyen profil → çarpan 1.0; kırılımlı sözlük + AKTÜERYAL VARSAYIM notu döner.
- **Hasar bağlamı (`claim_context`):** t anında tüm ağı skorlar; bildirilen segmentin skoru + ağ persentil sırası (`(all_scores < seg_score).mean()·100`) + belirsizlik bandı döner.

## Tasarım ve kararlar
- **Prim modelden gelmez, config VARSAYIMIdır:** `base_rate` ve `risk_load` config'te açık aktüeryal varsayımlardır; yalnız maruziyet skoru GERÇEK kalibre modelden gelir. Bkz. [[sources/code/config]], [[concepts/usd-rota-maliyeti]].
- **Zaman-ağırlıklı ızgara maruziyeti:** Tek anlık skor yerine 192-noktalı temsili ızgara mevsim/gün/saat dengesini yakalar (karanlık/yoğun saat, kış/yaz).
- **Mesafe-ağırlıklı maruziyet:** Maruziyet `cost_model` USD deseniyle uzunluk-km ile ağırlıklandırılır — uzun segment daha çok maruziyet üretir.
- **Persentil GERÇEK dağılımdan:** `claim_context` persentili o andaki tüm-ağ skor dağılımının gerçek sırasıdır (uydurulmaz); GÖRELİ etiketlenir. Bkz. [[concepts/sunucu-tarafi-yeniden-hesaplama]].
- **Aktüeryal/hukuki karar değil:** Notlar açıkça belirtir — çıktı hasar inceleme desteğidir, bağlayıcı karar değil.

## Öne çıkan entity'ler
- [[entities/risk-service]] — `score_timeline` (maruziyet), `score_all` (hasar bağlamı), `segments`, `bands`.
- [[entities/config-nesnesi]] — `cfg.pricing`: `base_rate_usd`, `risk_load_usd_per_exposure_km`, `profiles` (`load_multiplier`); `date_start`/`date_end`.
- [[entities/cost-model]] — USD/mesafe-ağırlıklı maruziyet deseninin kaynağı.
- [[entities/uncertainty-bands]] — `claim_context` belirsizlik bandı için `risk_svc.bands.interval`.

## Gotcha / dikkat
- `annual_exposure` her segment için `score_timeline` çağırır (192 damga × N segment) — büyük rota/bölgede maliyetli olabilir.
- `mean_risk` ağırlıklı ortalama (`weighted_risk_sum/total_km`) döner; toplam km 0 ise 0.0'a düşer.
- `price_policy` çıktısındaki tüm USD değerleri VARSAYIM katsayılarına bağlıdır; UI bunu "model tahmini prim" diye sunmamalı.
- `claim_context` bilinmeyen segment_id için `KeyError` fırlatır.
- Persentil `< seg_score` (kesin küçük) ile hesaplanır; aynı skorlu segmentler persentile katılmaz.

## Kaynaklar
- Kaynak kod: `raw/code/models-pricing.py` → `src/roadrisk/models/pricing.py`

## İlgili
- [[sources/code/models-predict]]
- [[sources/code/config]]
- [[sources/code/api-main]]
- [[concepts/sunucu-tarafi-yeniden-hesaplama]]
- [[concepts/usd-rota-maliyeti]]

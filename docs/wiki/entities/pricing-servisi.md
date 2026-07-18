---
title: Fiyatlama Servisi
category: entity
tags: [sigorta, pricing, maruziyet, prim]
date: 2026-07-18
status: active
---

# Fiyatlama Servisi (pricing)

## Nedir
`models/pricing.py` içindeki sigorta ürün çekirdeği: bir adres/rota/segment kümesi
için yıllık risk maruziyetini hesaplar ve bunun üzerine USD prim tahmini üretir;
ayrıca hasar dosyaları için yer-zaman risk bağlamı (ağ persentili) sağlar.

## Neden önemli
Sigorta modunun (API `/pricing/exposure`, `/pricing/claim`) çekirdeğidir ve
dürüstlük sözleşmesinin somut bir örneğidir: **maruziyet GERÇEK modelden**
([[entities/risk-service]], zaman-ağırlıklı ızgara), **prim katsayıları ise
VARSAYIM**'dır (config aktüeryal değerleri, modelden gelmez).

## Anahtar noktalar
- `annual_exposure` — temsilî zaman ızgarasında (mevsim×gün×saat) segmentleri
  skorlar; `method="time_weighted_grid"`; deterministik (aynı girdi → aynı çıktı).
- `price_policy` — prim = `base_rate + risk_load · maruziyet_km · profil_çarpanı`;
  katsayılar [[entities/config-nesnesi|config]] `pricing` bölümünden (VARSAYIM);
  notunda aktüeryal varsayım açıkça beyan edilir.
- `claim_context` — bir nokta-zamanın ağ içindeki risk persentili (GÖRELİ);
  hasar doğrulama bağlamı sağlar, mutlak iddia üretmez.

## Geçtiği kaynaklar
- [[sources/code/models-pricing]] — modülün kendisi
- [[sources/code/api-main]] — `/pricing/*` endpoint'leri
- [[sources/code/config]] — aktüeryal varsayım katsayıları
- [[sources/code/api-schemas]] — `PricingResult` / `PricingExposureResponse`

## İlgili
- [[entities/risk-service]] · [[concepts/sunucu-tarafi-yeniden-hesaplama]] ·
  [[concepts/belirsizlik-bandi]] · [[decisions/config-settings-gizli-ayrimi]]

---
title: routing/cost_model.py — genelleştirilmiş USD kenar maliyeti
category: source
tags: [routing, usd-maliyet, persona, dijkstra, cost-model, monotonluk]
source: raw/code/routing-cost_model.py
date: 2026-07-18
status: active
---

# routing/cost_model.py — genelleştirilmiş USD kenar maliyeti

## TL;DR

Yüksek güvenlikli taşımalar (darphane, mücevher, konvoy) için rota kararını tek bir
**dolar-cinsinden** maliyette birleştiren modül. Her kenar maliyeti dört terimin
toplamıdır: zaman + yakıt + λ·kaza·km + μ·suç·km. Risk terimleri **mesafe-ağırlıklı**
(maruziyet = yoğunluk × uzunluk); bu additivity sayesinde kenar maliyetleri toplamı
rota maliyetine eşittir ve Dijkstra doğru çalışır. λ, μ ≥ 0 kısıtı maliyeti risk
skorlarında monoton artan yapar. Birim fiyatlar (zaman değeri, yakıt) config'teki
açık **VARSAYIM**'lardır; kaza riski **GERÇEK** kalibre modelden, suç riski gerçek
SFPD tarihsel indeksinden gelir.

## Ana sorumluluklar

- **Persona çözümleme:** `resolve_persona(cfg, name)` config'ten bir kargo profilini
  çözer; profilde boş bırakılmış alanları (`fuel_l_per_100km`, `value_of_time_usd_per_min`)
  `cfg.route_cost` genel varsayılanlarıyla doldurur; `fuel_price_usd_per_l` her zaman
  `route_cost`'tan gelir.
- **Maliyet dökümü:** `cost_breakdown(...)` tek kenar (veya kenar kenar çağrılıp toplanınca
  bir rota) için USD bileşenlerini döner: `time_usd`, `fuel_usd`, `crash_usd`, `crime_usd`,
  `total_usd`.
- **Dijkstra ağırlığı:** `edge_cost(...)` toplam USD maliyeti verir; tamamen sıfır kenarları
  `MIN_EDGE_COST`'a kenetleyerek en kısa yol algoritmasının dejenere olmasını engeller.

## Tasarım ve kararlar

- **Additivity → Dijkstra doğru:** Risk terimleri yoğunluk (0-100 skor) × uzunluk (km)
  biçiminde mesafe-ağırlıklı olduğundan, kenar maliyetleri toplamı = rota maliyeti.
  Bu, Dijkstra'nın optimallik varsayımını sağlar. Bkz.
  [[concepts/risk-agirlikli-kenar-maliyeti]] · [[concepts/usd-rota-maliyeti]].
- **Monotonluk garantisi:** `PersonaParams.__post_init__` λ veya μ negatifse
  `ValueError` fırlatır ("λ ve μ negatif olamaz"). λ, μ ≥ 0 olduğundan maliyet risk
  skorlarında monoton artandır (kodda testle doğrulanır beyanı).
- **Pozitiflik alt sınırı:** `MIN_EDGE_COST = 1e-6`. Tüm terimler ≥ 0; sıfır ağırlıklı
  kenar bırakmamak (Dijkstra pozitiflik şartı) için `edge_cost` `max(total, MIN_EDGE_COST)`
  döner.
- **Birim fiyat = VARSAYIM, risk = GERÇEK:** Docstring dürüstlük notu — `c_time` / yakıt
  fiyatı / tüketim değerleri modelden gelmez; config'te açık, kullanıcı-ayarlı
  **VARSAYIM**'dır ve UI'da öyle etiketlenir. Kaza riski gerçek modelden (kalibre
  P(kaza) → 0-100), suç riski gerçek SFPD tarihsel indeksinden. Bkz.
  [[sources/code/config]].
- **Frozen dataclass:** `PersonaParams` `frozen=True`; çözülmüş persona değişmezdir.

## Öne çıkan entity'ler

- `PersonaParams` — çözülmüş kargo profili (`name`, `lambda_crash_usd_per_km`,
  `mu_crime_usd_per_km`, `fuel_l_per_100km`, `value_of_time_usd_per_min`,
  `fuel_price_usd_per_l`); `__post_init__` monotonluk kontrolü yapar.
- `resolve_persona(cfg, name)` — config'ten persona çözer; bilinmeyen isimde `KeyError`.
- `cost_breakdown(time_s, length_m, crash_risk, crime_risk, p)` — USD bileşen sözlüğü.
- `edge_cost(...)` — Dijkstra ağırlığı (toplam USD, `MIN_EDGE_COST`'a kenetli).
- `MIN_EDGE_COST = 1e-6` — kenar maliyeti alt sınırı.

## Formül

```
edge_cost($) = value_of_time_usd_per_min · (time_s/60)
             + (length_m/1000) · (fuel_l_per_100km/100) · fuel_price_usd_per_l
             + lambda_crash_usd_per_km · (crash_risk/100) · (length_m/1000)
             + mu_crime_usd_per_km    · (crime_risk/100) · (length_m/1000)
```

## Gotcha / dikkat

- **Birim tutarlılığı:** `time_s` saniye (→ dakikaya bölünür), `length_m` metre
  (→ km'ye bölünür); risk skorları 0-100 (→ /100 ile orana çevrilir). Yanlış birim
  vermek maliyet dökümünü sessizce bozar.
- **Sıfır kenar kenetlenmesi:** `edge_cost` en az `MIN_EDGE_COST` döner; ancak
  `cost_breakdown["total_usd"]` kenetlenmemiş ham toplamdır — ikisini karıştırma.
- **Persona alan doldurma yalnız `resolve_persona`'da:** `PersonaParams`'ı elle kurarken
  `None` bırakılamaz; tüm alanlar zorunlu float'tır.
- **λ/μ negatif → hard fail:** Monotonluğu kırmamak için negatif ağırlık `ValueError`
  ile reddedilir; "güvenli rotayı cezalandır" gibi ters ağırlık kullanılamaz.

## Kaynaklar

- [[sources/code/routing-cost_model]] — bu sayfanın kaynağı (`raw/code/routing-cost_model.py`).

## İlgili

- [[entities/cost-model]] · [[sources/code/routing-safe_route]] · [[sources/code/config]]
- [[concepts/usd-rota-maliyeti]] · [[concepts/risk-agirlikli-kenar-maliyeti]] · [[concepts/pareto-cephesi]]

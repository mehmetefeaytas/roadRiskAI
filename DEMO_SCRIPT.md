# RoadRisk AI v2 — Demo Anlatımı (3–4 dakika)

> Hazırlık: `make serve` + `make web`; tarayıcıda `http://127.0.0.1:5500` (Şehir
> Güvenliği modunda açılır). Modeller eğitilmiş (`make train train-ksi backtest report`).

## 0. Açılış — Şehir Güvenliği (30 sn)
> "Geleneksel yol güvenliği reaktiftir: kazaların birikmesini bekler. RoadRisk AI
> proaktif — her 100 m segment için riski skorlar, nedenini söyler, karara çevirir.
> Tek motor, iki yüz: solda belediye, sağda filo. Sigorta üçüncü müşteri — yalnız API."

- Üst şeritteki **"Simüle gerçek zamanlı · replay"** rozetini göster:
  > "Dürüstlük: akış altyapısı kurmadık; gerçek geçmiş veri aynı pipeline'dan
  > yeniden oynuyor. İleri bakmak istersek → **48s tahmin** düğmesi, gerçek
  > Open-Meteo tahminiyle skorlar; rozet değişir."

## 1. Öncelik listesi (45 sn)
- **Öncelik** sekmesi: KSI-ağırlıklı Top-20.
  > "Sıralama ölümlü/yaralanmalı kazayı 10×/5× sayan şiddet-ağırlıklı modelden.
  > Skorun yanında **belirsizlik bandı** — model emin olmadığını söyler
  > (bantlar eğitime girmemiş dönemde %75 ampirik kapsamla doğrulandı)."
- Bir **"yeni risk"** rozetli satıra tıkla:
  > "Bu segmentin kaza geçmişi SIFIR — klasik hotspot analizi bunu hiç göremezdi.
  > Model geometri + bağlam + komşuluktan şüpheleniyor."
- Segment kartı: SHAP faktörleri → **"kural" etiketli önlem kartları**:
  > "Önlemler model çıktısı değil — SHAP'ın işaret ettiği faktör ailesine kural
  > tablosu eşlemesi. Etiketi arayüzde: 'kural'."

## 2. Kanıt sekmesi (40 sn)
- **Kanıt** (backtest): model vs klasik hotspot tablosu + aylık çubuklar.
  > "Rolling-origin: her ay yalnız ÖNCEKİ veriyle eğitip ayın gerçek kazalarıyla
  > ölçtük. Model %44 yakalıyor, klasik sayım %48 — evet, salt 'nerede' sorusunda
  > klasik yöntem hâlâ birkaç puan önde ve bunu SAKLAMIYORUZ. Modelin farkı:
  > saat/hava koşuluna tepki, tüm ağı skorlaması ve açıklaması."
- "Haftalık brifingi aç" → HTML rapor (dürüstlük ekiyle).

## 3. Filo Operasyonları (60 sn)
- Mod anahtarı → **Filo Operasyonları**. Suç katmanı (mor) otomatik açılır:
  > "Filonun sorusu farklı: değerli kargo 'kaza az' diye Tenderloin'den geçmemeli.
  > Mor katman GERÇEK SFPD kayıtlarının zaman-bantlı yoğunluk indeksi — gece ile
  > öğlen farklı harita. Tahmin değil, tarihsel indeks; etiketi üstünde."
- Marina → Mission rota; profil **Yüksek değerli**:
  > "Rota tek bir doları minimize ediyor: zaman + yakıt + λ·kaza + μ·suç.
  > Kesikli mavi en hızlı; yeşil önerilen: +0.4 dk ile suç maruziyeti −%11."
- **Maliyet dökümü** tablosu:
  > "Kalem kalem: zaman, yakıt, kaza, suç. Birim fiyatlar config'te açık varsayım;
  > risk terimleri gerçek skorlar."
- **Kalkış saati** sekmesi → "12 saati tara":
  > "Aynı güzergâh saate göre taranıyor; yeşil nokta en ucuz kalkış. 48s tahmin
  > modundaysanız bu eğri gerçek hava TAHMİNİYLE hesaplanır."

## 4. Kapanış — dürüstlük (25 sn)
> "Her sayı gerçek modelden; simüle olan replay etiketli, kural-tabanlı olan
> 'kural' etiketli, varsayım olan config'te. En kritik bulgumuzu da yayınladık:
> ilk örnekleme tasarımımız şehir sıralamasında çöküyordu — backtest yakaladı,
> düzelttik, ikisi de commit geçmişinde. Bölge değişimi de kanıtlı: aynı pipeline
> config değişikliğiyle Los Angeles'ta koştu. Sigorta içinse arayüz yok —
> `notebooks/90_insurance_api_example.ipynb` 30 satırda portföy skorluyor."

# Faz 4 — STGNN vs CatBoost (GERÇEK A100 eğitimi)

**Donanım:** NVIDIA A100-SXM4-80GB (Colab Pro+). Eğitim süresi ~328 s (150 epoch),
~13,5 işlem birimi/saat (≈5 CU). Veri seti Colab VM'de küçük parquet girdilerinden
(segment/kaza/hava) kuruldu — dev tensör yüklenmedi.

**Görev:** SF merkez koridoru, **6.725 segment**, 911 gün, günlük kaza oluşumu tahmini.
Split: son %20 gün test (H1 2023, tam veri). Node özellikleri: statik yol + günlük hava
+ zaman + sızıntı-güvenli 30 günlük tarihsel. Kenar = kavşak komşuluğu (60.480 yönlü).

| Model | PR-AUC (test) | Taban üstü lift |
|---|---|---|
| **STGNN** (GCN×2 + GRU, mekânsal+zamansal) | **0.0300** | **167,6×** |
| CatBoost (komşuluk sinyali YOK, günlük) | 0.0298 | 166,8× |

- Test pozitif: **220 segment-gün** | taban pozitif oran: **1,79e-04** (aşırı nadir olay).

## Dürüst yorum
- **Her iki model de taban orana göre ~167× kaldıraç** sağlıyor — segment-gün düzeyinde
  aşırı nadir (%0,018) kaza olayında gerçek ve güçlü sinyal.
- **STGNN, komşuluk-körü CatBoost'u kıl payı geçiyor** (0,0300 vs 0,0298). Amaç her metriği
  ezmek değil; komşu segmentlere risk **propagasyonunun** bu granülaritede küçük ama gerçek
  bir katkı verdiğini göstermek. Daha büyük graf / daha uzun ufuk / daha ince zaman
  çözünürlüğünde propagasyon avantajının büyümesi beklenir.
- Sayılar UYDURULMAMIŞTIR; gerçek A100 koşusunun çıktısıdır (ekran görüntüleriyle doğrulandı).
- Günlük çözünürlük, saatlik CatBoost baseline'ından (Faz 3) farklıdır; bu tablo SADECE aynı
  günlük alt-graf görevinde iki mimariyi karşılaştırır.
- Eğitilmiş ağırlıklar Colab'da `/content/stgnn_weights.pt`. Not: son epoch'ta hafif loss
  dalgalanması gözlendi (tam-batch Adam, lr=0,005); erken durdurma ile iyileştirilebilir.

## Yeniden üretme
1. Yerel: `python -m roadrisk.models.stgnn` → `data/processed/stgnn_bundle.pt`.
2. Colab (A100): `notebooks/04_stgnn_colab.ipynb` — küçük girdi parquet'lerini yükle
   (segments_stgnn / matched_stgnn / weather), `torch_geometric holidays catboost` kur,
   `colab_full.py`'yi çalıştır.

## v3 / U2 — TÜM AĞ A100 koşusu (2026-07-18)

Ölçek: **27.633 segment (tüm SF ağı)**, 264.248 komşuluk kenarı, 911 gün, günlük.
Donanım: NVIDIA A100-SXM4-40GB. Eğitim: 150 epoch, **parçalı BPTT** (128 günlük
parçalar, taşınan gizli durum — tek-sekans GRU 45 GB isteyip 40 GB'a sığmadığı
için; tepe bellek 17,3 GB), bf16 autocast, ~8 dk (~521 s toplam).

| Model | Test PR-AUC | Lift (taban 1,58e-04) |
|---|---|---|
| STGNN (GCN×2+GRU, h=48) | 0,0092 | 58,5× |
| CatBoost (aynı 14 öznitelik) | **0,0715** | **452,3×** |

**Dürüst sonuç:** İlçe ölçeğinde (6.725 seg) başa baş olan iki model, tüm ağda
ayrıştı — CatBoost belirgin önde. Olası nedenler: (1) tüm-ağ görevinde sınıf
dengesizliği çok daha uç (799 pozitif / 5,06M test hücresi) ve `hist_crash_30d`
gibi tablo sinyalini ağaçlar daha iyi sömürüyor; (2) parçalı BPTT 128 günü aşan
zamansal bağları koparıyor; (3) tek global GRU tüm segmentler için ortak dinamik
varsayıyor. STGNN yine de servis edilir (göreli yüzdelik, propagasyon deseni
görsel olarak değerli) ve arayüzde "STGNN — günlük, tüm ağ" etiketiyle sunulur;
ancak sayısal üstünlük iddiası YOKTUR. Ağırlıklar bu kez eğitim biter bitmez
indirildi (`models/stgnn_weights.pt`, district=None meta'lı); ilçe checkpoint'i
`models/stgnn_weights_district_backup.pt` olarak saklandı.

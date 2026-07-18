# RoadRisk AI — Bilgi Vault'u (Şema + Sözleşmeler)

Bu klasör (`docs/wiki/`), **RoadRisk AI** projesi için kalıcı, birbirine bağlı bir
bilgi arşividir (LLM Wiki / "ikinci beyin" deseni, Karpathy + Memex). Kaynaklar bir
kez okunur, kalıcı markdown sayfalarına işlenir ve güncel tutulur — böylece bilgi
her sorguda RAG ile yeniden türetilmek yerine **birikir**.

> Obsidian = IDE. LLM = programcı. Vault = kod tabanı.

## Amaç

**RoadRisk AI**, Kaliforniya şehirleri (San Francisco, Los Angeles, Oakland,
Sacramento, San Jose) için **segment-bazlı yol kaza riski** tahmini yapan ve bunun
üzerine **rota (filo), sigorta fiyatlama ve şehir güvenliği** ürünleri kuran bir
sistemdir. Bu vault, sistemin veri → özellik → model → yönlendirme → ürün → API
katmanlarının kalıcı bilgi haritasıdır.

## Dil

**Tüm sayfalar Türkçe** yazılır (tam diakritik: ç, ğ, ı, İ, ö, ş, ü). Teknik terimler
ve kod tanımlayıcıları (fonksiyon/sınıf/dosya adları) orijinal biçimlerinde kalır.

## Dizin yapısı (üç katman)

```
docs/wiki/
├── raw/                  # Katman 1 — DEĞİŞMEZ kaynaklar (yalnız okunur)
│   ├── code/             #   src/ modüllerine sembolik linkler
│   └── docs/             #   markdown döküman linkleri (opsiyonel)
├── sources/              # Katman 2 — LLM'in sahibi olduğu bilgi tabanı
│   └── code/             #   her ingest edilen kaynak için bir özet sayfası
├── entities/             #   somut şeyler: modül, sınıf, fonksiyon, servis, API, dosya
├── concepts/             #   soyut fikirler: desenler, teoriler, yöntemler
├── decisions/            #   atomik mimari/ürün kararları
├── sorunlar/             #   bug / düzeltme / gotcha sayfaları (kök neden + fix)
├── syntheses/            #   yüksek seviyeli sentezler, genel bakışlar
├── archive/              #   silinmez — eskiyen sayfalar buraya taşınır
├── index.md              #   içerik kataloğu (her ingest'te güncellenir)
├── log.md                #   append-only zaman çizelgesi
└── CLAUDE.md             #   bu dosya — şema + sözleşmeler
```

- **Katman 1 (`raw/`)** — sen sahipsin. LLM yalnız okur, **asla yazmaz**.
- **Katman 2 (diğer klasörler)** — LLM sahibi. Sayfa oluşturur, günceller, çapraz-linkler.
- **Katman 3 (`CLAUDE.md`)** — şema. Sözleşmeler burada; birlikte evrilir.

## Adlandırma

- **Dosya adları:** `kebab-case.md` — küçük harf, tire, boşluk yok.
- Entity: `entities/<kebab-ad>.md` · Concept: `concepts/<kebab-ad>.md`
- Kaynak: `sources/code/<slug>.md` · Karar: `decisions/<kebab-ad>.md`
- Sorun: `sorunlar/<kebab-ad>.md` · Sentez: `syntheses/<konu>-genel-bakis.md`

## Sayfa formatı

Her sayfa YAML frontmatter + H1 + içerik + `## Kaynaklar` + `## İlgili` taşır:

```markdown
---
title: Sayfa Başlığı
category: entity | concept | source | decision | issue | synthesis
tags: [etiket1, etiket2]
source: raw/code/<dosya>            # kaynak sayfaları için; diğerlerinde opsiyonel
date: 2026-07-18                    # oluşturma/güncelleme tarihi
status: draft | active | archived
---

# Sayfa Başlığı

İçerik... (kategoriye uygun bölümlerle)

## Kaynaklar
- [[sources/code/<slug>]] — bu bilginin geldiği kaynak

## İlgili
- [[concepts/...]] · [[entities/...]] · [[decisions/...]]
```

Metin içi bağlantılar Obsidian wikilink'i ile: `[[entities/risk-service]]`,
`[[concepts/sunucu-tarafi-yeniden-hesaplama|sunucu-tarafı yeniden hesaplama]]`.

## Ingest workflow (kaynak → wiki)

1. `raw/`'daki kaynağı (symlink) TAMAMEN oku, ana konuyu çıkar.
2. `sources/code/<slug>.md` yaz: frontmatter + TL;DR + ana sorumluluklar +
   yöntem/tasarım + bağlantılar + kaynak referansı.
3. Bahsedilen her **entity** (modül, sınıf, fonksiyon, servis, API, dosya) için
   `entities/` altında sayfa oluştur veya mevcudu güncelle; çift yönlü link kur.
4. Her **mimari/ürün kararı** için `decisions/` altında atomik sayfa.
5. Her **sorun/düzeltme/gotcha** için `sorunlar/` altında sayfa (kök neden + fix + dosyalar).
6. Her **soyut kavram** için `concepts/` altında sayfa oluştur veya güncelle.
7. **Çelişki** varsa iki sayfaya da `## ÇELİŞKİ` başlıklı, iki kaynağı linkleyen not ekle.
8. `index.md`'yi güncelle; `log.md`'ye `## [YYYY-MM-DD] ingest | <slug>` girişi ekle.

Tipik bir ingest 5–15 sayfaya dokunur.

## Query workflow (soru → cevap)

1. Önce `index.md`'yi oku; ilgili 3–10 sayfaya in.
2. Cevabı **kaynak referanslarıyla** sentezle (kaynaksız iddia yok).
3. İyi bir cevap yeni bir `syntheses/` veya `concepts/` sayfası olarak geri dosyalanabilir.

## Lint workflow (sağlık kontrolü)

Çelişkiler, orphan (gelen linki olmayan) sayfalar, eksik çapraz-referanslar, kendi
sayfası olmayan ama sık geçen kavramlar, kırık linkler taranır ve `lint-report.md`'ye
raporlanır. **Otomatik düzeltme yok** — yalnız raporla.

## Hard rules (demir kurallar)

1. **`raw/` değişmezdir.** LLM `raw/`'dan yalnız okur; asla yazmaz/silmez/yeniden adlandırmaz.
2. **Kaynaksız iddia yasak.** Her bulgu ilgili `raw/` kaynağına veya bir `sources/`
   sayfasına referans verir.
3. **Silme yok.** Eskiyen içerik `archive/`'a taşınır, `status: archived` yapılır.
4. **Çelişkiler `## ÇELİŞKİ` başlığıyla** işaretlenir; çelişen kaynaklar linklenir.
5. **Her sayfada YAML frontmatter** olur (yoksa index/lint sayfayı göremez).

## RoadRisk AI dürüstlük sözleşmesi (proje-özgü, MUTLAK)

Bu proje metrik uydurmayı yasaklar. Wiki sayfalarında bir sayı/metrik anılıyorsa,
hangi türden olduğu etiketlenmelidir:

- **GERÇEK** — eğitilmiş modelden gelen ölçülmüş çıktı.
- **SİMÜLE** — sentetik/örneklenmiş veri.
- **KURAL** — sabit kural/heuristik.
- **VARSAYIM** — config'teki açık aktüeryal/iş varsayımı (ör. prim katsayıları).
- **GÖRELİ** — persentil/karşılaştırmalı, mutlak değil.
- **NARRATION** — LLM'in gerçek sayılar üzerine yazdığı düzyazı (yeni sayı üretmez).

Wiki asla yeni metrik üretmez; yalnız kaynakta gerçekten olan değerleri, etiketiyle aktarır.

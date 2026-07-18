"""Canlı veri güncelleme otomasyonu — suç/hava artımlı, CCRS yıl kontrolü.

Üç kaynağı pencere-sınırlı (cfg.date_end) olarak günceller; pencere DIŞINA
asla veri çekilmez:

- Suç (Socrata): `interim/crime.parquet` içindeki son kayıttan SONRAKİ olaylar
  (`>` filtresi → idempotent) indirilir, temizlenir ve parquet'e eklenir; yeni
  kayıt geldiyse suç yoğunluk indeksi yeniden kurulur.
- Hava (Open-Meteo arşiv): son saatten `min(date_end, bugün-5 gün)` tarihine
  kadar ek saatlik satırlar indirilir (arşiv ~5 gün gecikmelidir).
- Kazalar (CCRS): pencere içi eksik yıl CSV'leri indirilir (cache'li);
  pencere dışı yeni yıllar YALNIZ raporlanır — pencere otomatik genişletilmez,
  karar insana aittir (raporlama gecikmesi analizi gerekir).

DÜRÜSTLÜK: hiçbir veri uydurulmaz; her adım ne yaptığını loglar. Model tablosu
ve skorlar OTOMATİK yeniden eğitilmez — retrain kararı insana aittir.

Kullanım:
    uv run python -m roadrisk.data.update
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

import geopandas as gpd
import pandas as pd

from roadrisk.config import Config, get_config
from roadrisk.data import crashes as crashes_mod
from roadrisk.data import crime as crime_mod
from roadrisk.data import weather as weather_mod
from roadrisk.features.crime_index import build_crime_index

logger = logging.getLogger(__name__)

#: Open-Meteo arşivinin yaklaşık raporlama gecikmesi (gün) — bitiş bu kadar geriden gelir.
_ARCHIVE_LAG_DAYS = 5


# --------------------------------------------------------------------------- #
# Suç (Socrata) — artımlı
# --------------------------------------------------------------------------- #


def update_crime(cfg: Config) -> dict:
    """Suç parquet'ini son kayıttan sonrasıyla, pencere sonunu aşmadan günceller.

    Socrata sorgusu `download_crime` ile aynı `$where` desenini kullanır ancak
    başlangıç, mevcut parquet'teki son yerel zaman damgasıdır (`>` filtresi —
    aynı çağrı iki kez koşulursa mükerrer kayıt eklenmez). Bitiş her zaman
    `cfg.date_end` ile SINIRLIDIR; pencere dışına veri çekilmez.

    Returns:
        Özet sözlük: ``{"yeni_kayit": n, "son_tarih": ..., "durum": ...}``.
    """
    if cfg.crime is None:
        logger.warning("config.crime tanımlı değil; suç güncellemesi atlandı.")
        return {"yeni_kayit": 0, "son_tarih": None, "durum": "kapali"}

    # ArcGIS (Sacramento) kaynağı henüz desteklenmiyor — B1 iş kolu ekleyecek.
    # `arcgis_urls` alanı config'te olmayabilir; getattr ile yokluğa dayanıklı.
    if getattr(cfg.crime, "arcgis_urls", None):
        logger.warning("ArcGIS suç kaynağı artımlı güncellemede henüz desteklenmiyor; atlandı.")
        return {"yeni_kayit": 0, "son_tarih": None, "durum": "desteklenmiyor"}

    parquet_path = cfg.paths.resolved("interim") / crime_mod.CRIME_PARQUET
    if not parquet_path.exists():
        logger.warning(
            "Suç parquet'i yok (%s); önce tam indirme gerekir: " "`python -m roadrisk.data.crime`.",
            parquet_path,
        )
        return {"yeni_kayit": 0, "son_tarih": None, "durum": "parquet_yok"}

    existing = gpd.read_parquet(parquet_path)
    if existing.empty:
        logger.warning("Suç parquet'i boş; artımlı güncelleme yerine tam indirme gerekir.")
        return {"yeni_kayit": 0, "son_tarih": None, "durum": "parquet_bos"}

    last_utc = existing["incident_dt_utc"].max()
    last_local = last_utc.tz_convert(crime_mod._LOCAL_TZ)
    son_tarih = str(last_utc)

    # Son kayıt zaten pencere son gününde ise güncel say — pencere dışına çıkılmaz.
    if last_local.date() >= cfg.date_end:
        logger.info(
            "Suç verisi güncel: son kayıt %s pencere sonunda (date_end=%s); istek atılmadı.",
            last_local,
            cfg.date_end,
        )
        return {"yeni_kayit": 0, "son_tarih": son_tarih, "durum": "guncel"}

    tfield = crime_mod._time_field(cfg)
    # Socrata zaman alanı yerel naive'dir; `>` (kesin büyük) filtresi idempotentliği
    # sağlar, bitiş cfg.date_end ile sınırlanır (pencere dışına veri ÇEKİLMEZ).
    where = (
        f"{tfield} > '{last_local.strftime('%Y-%m-%dT%H:%M:%S')}'"
        f" and {tfield} <= '{cfg.date_end}T23:59:59'"
    )
    logger.info("Artımlı suç sorgusu: %s", where)

    rows: list[dict] = []
    page = 0
    while True:
        params = {
            "$select": crime_mod._select_fields(cfg),
            "$where": where,
            "$order": tfield,
            "$limit": crime_mod.PAGE_SIZE,
            "$offset": page * crime_mod.PAGE_SIZE,
        }
        batch = crime_mod._fetch_page(cfg.crime.socrata_url, params)
        logger.info("Artımlı sayfa %d: %d ham kayıt.", page, len(batch))
        rows.extend(batch)
        if len(batch) < crime_mod.PAGE_SIZE:
            break
        page += 1

    if not rows:
        logger.info("Yeni suç kaydı yok (%s sonrası); indeks yeniden kurulmadı.", last_local)
        return {"yeni_kayit": 0, "son_tarih": son_tarih, "durum": "guncel"}

    cleaned = crime_mod.clean_crime(pd.DataFrame(rows), cfg)
    # Güvenlik: kaynak aynı kayıtları yeniden döndürse bile mükerrer eklenmez.
    cleaned = cleaned[cleaned["incident_dt_utc"] > last_utc].reset_index(drop=True)
    if cleaned.empty:
        logger.info(
            "%d ham kayıt geldi ancak temizlik/ağırlık/mükerrer filtresi sonrası "
            "eklenecek satır kalmadı; indeks yeniden kurulmadı.",
            len(rows),
        )
        return {"yeni_kayit": 0, "son_tarih": son_tarih, "durum": "guncel"}

    new_gdf = gpd.GeoDataFrame(
        cleaned,
        geometry=gpd.points_from_xy(cleaned["longitude"], cleaned["latitude"]),
        crs="EPSG:4326",
    )
    merged = gpd.GeoDataFrame(pd.concat([existing, new_gdf], ignore_index=True), crs=existing.crs)
    merged.to_parquet(parquet_path)
    son_tarih = str(merged["incident_dt_utc"].max())
    logger.info(
        "Parquet'e %d yeni suç kaydı eklendi: %s (toplam %d, son tarih %s).",
        len(new_gdf),
        parquet_path,
        len(merged),
        son_tarih,
    )

    logger.info("Yeni kayıt eklendiği için suç yoğunluk indeksi yeniden kuruluyor.")
    build_crime_index(cfg)
    return {"yeni_kayit": int(len(new_gdf)), "son_tarih": son_tarih, "durum": "eklendi"}


# --------------------------------------------------------------------------- #
# Hava (Open-Meteo arşiv) — artımlı
# --------------------------------------------------------------------------- #


def update_weather(cfg: Config) -> dict:
    """Hava parquet'ini son saatten pencere-sınırlı bitişe kadar günceller.

    Bitiş hedefi `min(cfg.date_end, bugün - 5 gün)`dür: arşiv ~5 gün gecikmeli
    yayımlanır ve pencere dışına veri çekilmez. Yeni satırlar parquet'e eklenir.

    DÜRÜSTLÜK: model tablosu ve skorlar OTOMATİK yeniden eğitilmez; retrain
    kararı insana aittir (logda ayrıca belirtilir).

    Returns:
        Özet sözlük: ``{"yeni_satir": n, "son_zaman": ..., "durum": ...}``.
    """
    parquet_path = cfg.paths.resolved("interim") / weather_mod.WEATHER_PARQUET
    if not parquet_path.exists():
        logger.warning(
            "Hava parquet'i yok (%s); önce tam indirme gerekir: "
            "`python -m roadrisk.data.weather`.",
            parquet_path,
        )
        return {"yeni_satir": 0, "son_zaman": None, "durum": "parquet_yok"}

    existing = pd.read_parquet(parquet_path)
    if existing.empty:
        logger.warning("Hava parquet'i boş; artımlı güncelleme yerine tam indirme gerekir.")
        return {"yeni_satir": 0, "son_zaman": None, "durum": "parquet_bos"}

    last_utc = existing["time_utc"].max()
    # Arşiv gecikmesi payı: bitiş = pencere sonu ile (bugün - 5 gün)'ün küçüğü.
    end = min(cfg.date_end, date.today() - timedelta(days=_ARCHIVE_LAG_DAYS))
    # Son saat 23:00 ise ertesi günden, gün yarım kaldıysa aynı günden başlanır
    # (aynı günün mükerrer saatleri aşağıda `> last_utc` filtresiyle elenir).
    start = (last_utc + pd.Timedelta(hours=1)).date()

    if start > end:
        logger.info(
            "Hava verisi güncel: son saat %s, pencere-sınırlı hedef bitiş %s; istek atılmadı.",
            last_utc,
            end,
        )
        return {"yeni_satir": 0, "son_zaman": str(last_utc), "durum": "guncel"}

    frames: list[pd.DataFrame] = []
    for lat, lon in weather_mod._grid_points(cfg):
        logger.info("Arşivden ek aralık indiriliyor: lat=%s lon=%s, %s..%s", lat, lon, start, end)
        payload = weather_mod._request_range(lat, lon, cfg, start, end)
        frames.append(weather_mod._point_frame(payload, lat, lon, cfg))

    new_df = pd.concat(frames, ignore_index=True)
    # Güvenlik: yalnız son saatten SONRAKİ satırlar eklenir (mükerrer önlenir).
    new_df = new_df[new_df["time_utc"] > last_utc]
    if new_df.empty:
        logger.info("Arşiv yanıtında son saatten sonrası yok; parquet değişmedi.")
        return {"yeni_satir": 0, "son_zaman": str(last_utc), "durum": "guncel"}

    merged = (
        pd.concat([existing, new_df], ignore_index=True)
        .sort_values(["lat", "lon", "time_utc"])
        .reset_index(drop=True)
    )
    merged.to_parquet(parquet_path, index=False)
    son_zaman = str(merged["time_utc"].max())
    logger.info(
        "Parquet'e %d yeni saatlik hava satırı eklendi: %s (toplam %d, son saat %s).",
        len(new_df),
        parquet_path,
        len(merged),
        son_zaman,
    )
    logger.warning(
        "DÜRÜSTLÜK: hava verisi güncellendi ancak model tablosu ve skorlar OTOMATİK "
        "yeniden eğitilmez; retrain kararı insana aittir."
    )
    return {"yeni_satir": int(len(new_df)), "son_zaman": son_zaman, "durum": "eklendi"}


# --------------------------------------------------------------------------- #
# Kazalar (CCRS) — yıl dosyası kontrolü
# --------------------------------------------------------------------------- #


def update_crashes(cfg: Config) -> dict:
    """CCRS yıl CSV'lerini kontrol eder; pencere içi eksikleri indirir.

    `_CRASHES_RESOURCE_IDS` içindeki TÜM yıllar için dosya varlığı kontrol
    edilir. Pencere içi (cfg.date_start..date_end yılları) eksikler cache'li
    `download_crashes` ile tamamlanır. Pencere DIŞI yıllar YALNIZ raporlanır —
    pencere (cfg.date_end) DEĞİŞTİRİLMEZ ve pencere dışına veri çekilmez;
    pencere genişletme kararı insana aittir (raporlama gecikmesi analizi gerekir).

    Returns:
        Özet sözlük: ``{"indirilen": [...], "pencere_disi_eksik": [...], "durum": ...}``.
    """
    raw_dir = cfg.paths.resolved("raw") / crashes_mod.CRASHES_RAW_SUBDIR
    raw_dir.mkdir(parents=True, exist_ok=True)

    def existing_years() -> set[int]:
        return {
            year
            for year in crashes_mod._CRASHES_RESOURCE_IDS
            if (raw_dir / f"crashes_{year}.csv").exists()
        }

    before = existing_years()
    window_years = set(range(cfg.date_start.year, cfg.date_end.year + 1))

    # Pencere içi eksikler: download_crashes zaten cache'li — mevcutları atlar.
    crashes_mod.download_crashes(cfg)

    after = existing_years()
    downloaded = sorted(after - before)
    if downloaded:
        logger.warning(
            "Yeni CCRS yıl dosyası indirildi: %s. Pencere (date_end=%s) DEĞİŞTİRİLMEDİ; "
            "pencere genişletme kararı insana ait (raporlama gecikmesi analizi gerekir).",
            downloaded,
            cfg.date_end,
        )

    missing_outside = sorted(
        year
        for year in crashes_mod._CRASHES_RESOURCE_IDS
        if year not in after and year not in window_years
    )
    if missing_outside:
        logger.warning(
            "Pencere dışı CCRS yıl kaynakları mevcut ama İNDİRİLMEDİ: %s — pencere "
            "(date_end=%s) dışına veri çekilmez; pencere genişletme kararı insana ait "
            "(raporlama gecikmesi analizi gerekir).",
            missing_outside,
            cfg.date_end,
        )
    else:
        logger.info("CCRS yıl dosyaları pencere ve kaynak listesine göre eksiksiz.")

    durum = "indirildi" if downloaded else "guncel"
    return {
        "indirilen": downloaded,
        "pencere_disi_eksik": missing_outside,
        "durum": durum,
    }


# --------------------------------------------------------------------------- #
# Orkestrasyon + CLI
# --------------------------------------------------------------------------- #


def run_update(cfg: Config | None = None) -> dict:
    """Üç güncellemeyi sırayla koşar ve birleşik özet sözlüğü döndürür."""
    cfg = cfg or get_config()
    logger.info(
        "Canlı veri güncelleme başlıyor — bölge: %s, pencere: %s..%s.",
        cfg.region_name,
        cfg.date_start,
        cfg.date_end,
    )
    return {
        "crime": update_crime(cfg),
        "weather": update_weather(cfg),
        "crashes": update_crashes(cfg),
    }


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    summary = run_update(get_config())
    logger.info("Canlı veri güncelleme tamamlandı. Özet: %s", summary)

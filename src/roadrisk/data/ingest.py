"""Faz 1 orkestratörü: kaza + yol + hava verisini indir/hazırla (`make data`).

Üç veri modülünü sırayla çalıştırır ve bir kapsam (coverage) özeti yazdırır.
Herhangi bir kaynak erişimi başarısız olursa hata net biçimde yükseltilir —
sahte veriyle DEVAM EDİLMEZ (brief §5).
"""

from __future__ import annotations

import logging
import sys

from roadrisk.config import Config, get_config
from roadrisk.data import crashes as crashes_mod
from roadrisk.data import roads as roads_mod
from roadrisk.data import weather as weather_mod

logger = logging.getLogger(__name__)


def run(cfg: Config | None = None) -> None:
    """Kaza, yol ve hava verisini uçtan uca hazırlar ve özet raporlar."""
    cfg = cfg or get_config()
    logger.info("=" * 64)
    logger.info("RoadRisk AI — Faz 1 veri ingestion | bölge: %s", cfg.region_name)
    logger.info("Aralık: %s → %s | bbox: %s", cfg.date_start, cfg.date_end, cfg.bbox.model_dump())
    logger.info("=" * 64)

    # --- 1) Kazalar (CCRS) ---
    logger.info("[1/3] Kazalar indiriliyor (CCRS)...")
    crashes_mod.download_crashes(cfg)
    crashes = crashes_mod.load_crashes(cfg, use_cache=False)
    logger.info("  → %d kaza (bbox içi, %s–%s)", len(crashes), cfg.date_start, cfg.date_end)
    if "severity" in crashes.columns:
        logger.info("  → şiddet dağılımı: %s", crashes["severity"].value_counts().to_dict())

    # --- 2) Yollar (OSM) ---
    logger.info("[2/3] Yol grafı kuruluyor (osmnx)...")
    graph = roads_mod.build_graph(cfg)
    logger.info("  → %d düğüm, %d kenar", graph.number_of_nodes(), graph.number_of_edges())

    # --- 3) Hava (Open-Meteo arşiv) ---
    logger.info("[3/3] Hava durumu çekiliyor (Open-Meteo)...")
    wx = weather_mod.fetch_weather(cfg, use_cache=False)
    logger.info("  → %d saatlik hava kaydı", len(wx))
    if "time_utc" in wx.columns and len(wx):
        logger.info("  → hava aralığı: %s → %s", wx["time_utc"].min(), wx["time_utc"].max())

    # --- Özet ---
    logger.info("=" * 64)
    logger.info("KAPSAM ÖZETİ")
    logger.info("  Kazalar : %d satır", len(crashes))
    logger.info("  Yollar  : %d kenar / %d düğüm", graph.number_of_edges(), graph.number_of_nodes())
    logger.info("  Hava    : %d saatlik kayıt", len(wx))
    logger.info("  Çıktılar: data/interim/{crashes.parquet, road_graph.graphml, weather.parquet}")
    logger.info("=" * 64)


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        run()
    except Exception:  # noqa: BLE001
        logger.exception(
            "Veri ingestion BAŞARISIZ. Kaynak erişimini kontrol edin (VPN/ağ). "
            "Sahte veriyle devam edilmez."
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Tipli konfigürasyon yükleyici (Pydantic v2).

`config/config.yaml` dosyasını okur ve doğrular. Tüm modüller ayarları buradan
alır; sabit değerler koda gömülmez. Ayrıca `.env` içindeki opsiyonel değerler
(örn. MAPBOX_TOKEN) `Settings` üzerinden erişilebilir.
"""

from __future__ import annotations

import logging
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# Repo kökü: bu dosya src/roadrisk/config.py → kök = üç seviye yukarı.
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "config.yaml"


class BBox(BaseModel):
    """WGS84 sınırlayıcı kutu."""

    north: float
    south: float
    east: float
    west: float

    @field_validator("north", "south")
    @classmethod
    def _valid_lat(cls, v: float) -> float:
        if not -90.0 <= v <= 90.0:
            raise ValueError(f"Geçersiz enlem: {v}")
        return v

    @field_validator("east", "west")
    @classmethod
    def _valid_lon(cls, v: float) -> float:
        if not -180.0 <= v <= 180.0:
            raise ValueError(f"Geçersiz boylam: {v}")
        return v

    @property
    def centroid(self) -> tuple[float, float]:
        """(lat, lon) merkez noktası."""
        return ((self.north + self.south) / 2.0, (self.east + self.west) / 2.0)


class ModelConfig(BaseModel):
    """CatBoost baseline hiperparametreleri ve değerlendirme ayarları."""

    imbalance_method: Literal["balanced", "none", "adasyn"] = "balanced"
    iterations: int = 600
    depth: int = 6
    learning_rate: float = 0.05
    cv_folds: int = 5
    temporal_holdout_date: date = date(2023, 7, 1)
    optuna_trials: int = 0  # >0 ise Optuna hiperparametre araması yapılır


class CrimeConfig(BaseModel):
    """SFPD suç verisi + tarihsel yoğunluk indeksi ayarları.

    DÜRÜSTLÜK: indeks bir tahmin modeli DEĞİLDİR — geçmiş olay kayıtlarının
    şiddet-ağırlıklı, zaman-bantlı kernel yoğunluğunun yüzdelik sırasıdır.
    """

    socrata_url: str = "https://data.sfgov.org/resource/wg3w-h783.json"
    kernel_sigma_m: float = 150.0
    cutoff_m: float = 450.0
    # Olay kategorisi → ağırlık; listede olmayan kategoriler indekse girmez.
    category_weights: dict[str, float] = Field(default_factory=dict)
    serve_model: bool = False  # True → rota maliyetinde indeks yerine model skoru


class RouteCostConfig(BaseModel):
    """Genelleştirilmiş rota maliyeti (USD) genel varsayılanları."""

    value_of_time_usd_per_min: float = 0.75
    fuel_price_usd_per_l: float = 1.35
    default_fuel_l_per_100km: float = 12.0


class PersonaConfig(BaseModel):
    """Kargo profili: risk/suç ceza ağırlıkları + opsiyonel araç parametreleri.

    Boş bırakılan alanlar `route_cost` genel varsayılanlarından doldurulur.
    """

    lambda_crash_usd_per_km: float = 0.0
    mu_crime_usd_per_km: float = 0.0
    fuel_l_per_100km: float | None = None
    value_of_time_usd_per_min: float | None = None


class Paths(BaseModel):
    raw: str = "data/raw"
    interim: str = "data/interim"
    processed: str = "data/processed"

    def resolved(self, which: Literal["raw", "interim", "processed"]) -> Path:
        """Repo köküne göre çözülmüş mutlak dizin (oluşturur)."""
        p = REPO_ROOT / getattr(self, which)
        p.mkdir(parents=True, exist_ok=True)
        return p


class Config(BaseModel):
    """config.yaml'ın tipli karşılığı."""

    region_name: str
    place: str | None = None
    bbox: BBox

    date_start: date
    date_end: date
    time_bin: Literal["hour"] = "hour"

    segment_length_m: int = 100
    network_type: str = "drive"

    target: Literal["crash_occurred", "crash_count", "max_severity"] = "crash_occurred"
    neg_pos_ratio: float = 5.0
    max_snap_distance_m: float = 50.0
    random_seed: int = 42

    lambda_risk: float = 3.0

    # KSI ağırlıkları: ölümlü/yaralanmalı kazalar maddi-hasarlıdan çok daha ağır.
    severity_weights: dict[str, float] = Field(
        default_factory=lambda: {"fatal": 10.0, "injury": 5.0, "pdo": 1.0}
    )

    route_cost: RouteCostConfig = Field(default_factory=RouteCostConfig)
    personas: dict[str, PersonaConfig] = Field(default_factory=dict)
    crime: CrimeConfig | None = None

    model: ModelConfig = Field(default_factory=ModelConfig)

    weather_variables: list[str] = Field(default_factory=list)
    weather_grid_step_deg: float = 0.0

    paths: Paths = Field(default_factory=Paths)

    @field_validator("date_end")
    @classmethod
    def _end_after_start(cls, v: date, info) -> date:  # noqa: ANN001
        start = info.data.get("date_start")
        if start is not None and v < start:
            raise ValueError("date_end, date_start'tan önce olamaz")
        return v


def load_config(path: str | Path | None = None) -> Config:
    """config.yaml'ı okuyup doğrulanmış `Config` döndürür."""
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        raise FileNotFoundError(f"Konfigürasyon bulunamadı: {cfg_path}")
    with cfg_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return Config.model_validate(raw)


@lru_cache(maxsize=1)
def get_config() -> Config:
    """Süreç boyunca tek sefer yüklenen paylaşımlı konfigürasyon."""
    return load_config()


class Settings(BaseSettings):
    """.env'den okunan opsiyonel gizli/ortam değerleri."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    mapbox_token: str | None = None
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    # PeMS (trafik hacmi) kimlik bilgileri — yalnız .env'den, asla commit edilmez.
    pems_username: str | None = None
    pems_password: str | None = None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


if __name__ == "__main__":
    # `python -m roadrisk.config` → planlanan config değerlerini yazdır.
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = load_config()
    logger.info("RoadRisk AI konfigürasyonu (%s):", DEFAULT_CONFIG_PATH)
    for line in cfg.model_dump_json(indent=2).splitlines():
        logger.info("  %s", line)

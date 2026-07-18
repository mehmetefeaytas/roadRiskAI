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
from pydantic import AliasChoices, BaseModel, Field, field_validator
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
    # ArcGIS FeatureServer katman URL'leri (Sacramento gibi Socrata-dışı
    # portallar; boş değilse Socrata yerine bu katmanlar sayfalı indirilir).
    arcgis_urls: list[str] = Field(default_factory=list)
    kernel_sigma_m: float = 150.0
    cutoff_m: float = 450.0
    # Sağlayıcı alan eşlemesi — her şehir portalının şeması farklıdır:
    #   datetime            → tek ISO zaman alanı (SFPD, Oakland)
    #   date + time_hhmm    → ayrı tarih + 'HHMM' saat alanı (LAPD)
    #   lat + lon           → düz koordinat alanları (SFPD, LAPD)
    #   point               → GeoJSON Point alanı (Oakland 'location')
    field_map: dict[str, str] = Field(
        default_factory=lambda: {
            "datetime": "incident_datetime",
            "category": "incident_category",
            "lat": "latitude",
            "lon": "longitude",
        }
    )
    # Olay kategorisi → ağırlık; listede olmayan kategoriler indekse girmez.
    category_weights: dict[str, float] = Field(default_factory=dict)
    serve_model: bool = False  # True → rota maliyetinde indeks yerine model skoru
    # DÜRÜSTLÜK: suç verisi çoğu şehirde yalnız o şehrin polis yetki alanını
    # kapsar. Bölge bbox'ı yetki alanından genişse, kapsam dışı segmentlerde
    # indeks 0 görünür — bu "güvenli" değil "veri yok" demektir. Bu not
    # /crime/meta üzerinden UI'a ve API tüketicilerine beyan edilir.
    coverage_note: str | None = None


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


class PricingProfile(BaseModel):
    """Poliçe profili: risk yükü çarpanı (kişisel/ticari)."""

    load_multiplier: float = 1.0


class PricingConfig(BaseModel):
    """Sigorta poliçe fiyatlama VARSAYIMLARI (aktüeryal — modelden gelmez).

    DÜRÜSTLÜK: prim = base_rate + risk_load · maruziyet_km · profil_çarpanı.
    `base_rate_usd` ve `risk_load_usd_per_exposure_km` açık, kullanıcı-ayarlı
    aktüeryal katsayılardır (model çıktısı DEĞİLDİR) ve UI + API yanıtında öyle
    beyan edilir. Maruziyet skoru gerçek modelden (kalibre P(kaza)) türetilir.
    """

    base_rate_usd: float = 250.0
    risk_load_usd_per_exposure_km: float = 45.0
    profiles: dict[str, PricingProfile] = Field(
        default_factory=lambda: {
            "personal": PricingProfile(load_multiplier=1.0),
            "commercial": PricingProfile(load_multiplier=1.6),
        }
    )


class WeatherAlertsConfig(BaseModel):
    """Hava uyarısı eşikleri (KURAL tabanlı — tahmin modeli DEĞİL).

    Uyarılar ham hava değerlerinin sabit eşikleri aşmasıyla üretilir; bir tahmin
    modeli değildir ve UI + API yanıtında öyle etiketlenir.
    """

    precip_mm: float = 2.5           # saatlik yağış eşiği (mm)
    wind_kmh: float = 40.0           # rüzgâr hızı eşiği (km/s)
    storm_weather_code: int = 95     # WMO ≥95 = gök gürültülü fırtına


class NarrationConfig(BaseModel):
    """Doğal dil özet (narration) katmanı — yerel LLM (ollama/qwen2.5).

    Katman YALNIZCA gerçek model sayılarını Türkçe düzyazıya çevirir; YENİ SAYI
    üretmez. Üç savunma hattı: (1) kısıtlı prompt, (2) sayısal doğrulama filtresi
    (`narrate._validate_numbers` — beyaz listede olmayan sayı içeren çıktı
    reddedilir), (3) graceful fallback (LLM kapalı/hatalı → deterministik metin).
    Varsayılan KAPALI: commit'lenen artifact'lar deterministik kalır; çalışan
    instance `narration.enabled` veya `ROADRISK_LLM_ENABLED` ile açılır.
    """

    enabled: bool = False
    base_url: str = "http://localhost:11434"     # ollama varsayılan
    model: str = "qwen2.5:7b-instruct"
    timeout_s: float = 30.0
    temperature: float = 0.2                     # düşük — yeniden ifade, yaratım değil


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
    # Negatif örnekleme tasarımı:
    #   random          → negatifler TÜM ağ segmentlerinden + rastgele saatlerden.
    #                     Segmentler-arası sıralamayı (harita/hotspot/öncelik/backtest)
    #                     destekler — v2 varsayılanı.
    #   segment_matched → negatifler pozitif segment+saat dağılımına eşlenir;
    #                     "hangi segment" sinyalini nötrler, yalnız koşullu
    #                     ("bu segment ne zaman riskli?") soru için uygundur.
    neg_sampling: Literal["random", "segment_matched"] = "random"
    max_snap_distance_m: float = 50.0
    random_seed: int = 42

    lambda_risk: float = 3.0

    # KSI ağırlıkları: ölümlü/yaralanmalı kazalar maddi-hasarlıdan çok daha ağır.
    severity_weights: dict[str, float] = Field(
        default_factory=lambda: {"fatal": 10.0, "injury": 5.0, "pdo": 1.0}
    )

    route_cost: RouteCostConfig = Field(default_factory=RouteCostConfig)
    personas: dict[str, PersonaConfig] = Field(default_factory=dict)
    pricing: PricingConfig = Field(default_factory=PricingConfig)
    crime: CrimeConfig | None = None
    # Bölge model artifact dizini (repo köküne göre). None → kural:
    # san_francisco→models/, diğer bölgeler→models/<slug> (resolve_models_dir).
    models_dir: str | None = None

    model: ModelConfig = Field(default_factory=ModelConfig)

    weather_variables: list[str] = Field(default_factory=list)
    weather_grid_step_deg: float = 0.0
    weather_alerts: WeatherAlertsConfig = Field(default_factory=WeatherAlertsConfig)
    narration: NarrationConfig = Field(default_factory=NarrationConfig)

    paths: Paths = Field(default_factory=Paths)

    @field_validator("date_end")
    @classmethod
    def _end_after_start(cls, v: date, info) -> date:  # noqa: ANN001
        start = info.data.get("date_start")
        if start is not None and v < start:
            raise ValueError("date_end, date_start'tan önce olamaz")
        return v


REGIONS_DIR = REPO_ROOT / "config" / "regions"


def _deep_merge(base: dict, override: dict) -> dict:
    """İç içe sözlükleri birleştirir (override kazanır); listeler değiştirilir."""
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | Path | None = None, region: str | None = None) -> Config:
    """config.yaml'ı (varsa bölge yaml'ıyla birleştirerek) okur ve doğrular.

    Bölge seçimi: `region` parametresi > `ROADRISK_REGION` ortam değişkeni.
    `config/regions/<region>.yaml` taban config'in ÜZERİNE derin-birleştirilir;
    böylece bölge değişimi yalnız farklılaşan anahtarları tanımlar.
    """
    import os

    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        raise FileNotFoundError(f"Konfigürasyon bulunamadı: {cfg_path}")
    with cfg_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    region = region or os.environ.get("ROADRISK_REGION")
    if region:
        region_path = REGIONS_DIR / f"{region}.yaml"
        if not region_path.exists():
            available = sorted(p.stem for p in REGIONS_DIR.glob("*.yaml"))
            raise FileNotFoundError(
                f"Bölge yapılandırması yok: {region_path}. Mevcutlar: {available}"
            )
        with region_path.open("r", encoding="utf-8") as fh:
            raw = _deep_merge(raw, yaml.safe_load(fh) or {})
        logger.info("Bölge yapılandırması uygulandı: %s", region)
    return Config.model_validate(raw)


@lru_cache(maxsize=1)
def get_config() -> Config:
    """Süreç boyunca tek sefer yüklenen paylaşımlı konfigürasyon."""
    return load_config()


def resolve_models_dir(slug: str, cfg: Config) -> Path:
    """Bölgenin model artifact dizinini çözer (API çoklu-bölge yüklemesi için).

    Öncelik: `cfg.models_dir` (bölge yaml'ında açık beyan) → kural:
    `san_francisco` → `models/`, diğerleri → `models/<slug>`.
    NOT: `ROADRISK_MODELS_DIR` ortam değişkeni EĞİTİM süreçleri içindir
    (baseline.MODELS_DIR modül sabiti); API bölge başına bu fonksiyonu kullanır.
    """
    if cfg.models_dir:
        return REPO_ROOT / cfg.models_dir
    if slug == "san_francisco":
        return REPO_ROOT / "models"
    return REPO_ROOT / "models" / slug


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
    # Narration LLM'i için env override (NarrationConfig.enabled ile çift-kademe;
    # env True ise narration açılır — ROADRISK_LLM_ENABLED=1 veya LLM_ENABLED=1).
    llm_enabled: bool | None = Field(
        default=None,
        validation_alias=AliasChoices("ROADRISK_LLM_ENABLED", "LLM_ENABLED"),
    )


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

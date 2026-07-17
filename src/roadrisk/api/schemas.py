"""Faz 6: API istek/yanıt şemaları (Pydantic v2)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    region: str
    n_segments: int
    date_start: str
    date_end: str
    crime_layer: bool = False
    note: str = "Simüle gerçek zamanlı (geçmiş veri replay)."


class RiskFactor(BaseModel):
    """Tek bir SHAP risk sürücüsü (insan-okunur)."""

    feature: str
    label: str
    contribution_pct: float
    direction: str
    text: str


class RiskResponse(BaseModel):
    """Bir segment-zaman için risk skoru + açıklama."""

    segment_id: str
    t: datetime
    risk_score: int = Field(ge=0, le=100)
    prob: float
    factors: list[RiskFactor]
    summary: str


class LatLng(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class RouteRequest(BaseModel):
    origin: LatLng
    dest: LatLng
    t: datetime
    lam: float | None = Field(default=None, description="Risk cezası ağırlığı (λ)")
    persona: str | None = Field(
        default=None,
        description="Kargo profili (standard | high_value | hazmat). Verilirse "
        "genelleştirilmiş USD maliyetli 'recommended' rota da döner.",
    )


class RouteSegment(BaseModel):
    segment_id: str
    risk_score: int
    crime_risk: int = 0  # tarihsel suç indeksi (0-100); bkz. /crime/meta
    length_m: float


class RouteCosts(BaseModel):
    """USD maliyet dökümü. Zaman/yakıt birim fiyatları config'teki açık
    varsayımlardır (model çıktısı değildir); risk terimleri gerçek skorlardan."""

    time_usd: float
    fuel_usd: float
    crash_usd: float
    crime_usd: float
    total_usd: float


class RouteLeg(BaseModel):
    coordinates: list[list[float]]  # [[lat, lng], ...] (Leaflet sırası)
    distance_m: float
    time_min: float
    mean_risk: float
    risk_exposure: float
    mean_crime_risk: float = 0.0
    crime_exposure: float = 0.0
    fuel_l: float | None = None
    costs: RouteCosts | None = None
    segments: list[RouteSegment] = []


class CostComparison(BaseModel):
    """En hızlı vs önerilen (persona) rota $ kıyası."""

    persona: str
    fastest_total_usd: float
    recommended_total_usd: float
    extra_cost_usd: float
    extra_min: float
    crash_reduction_pct: float
    crime_reduction_pct: float


class RouteSummary(BaseModel):
    fastest_min: float
    safest_min: float
    extra_min: float
    risk_reduction_pct: float
    cost_comparison: CostComparison | None = None


class RouteResponse(BaseModel):
    fastest: RouteLeg
    safest: RouteLeg
    recommended: RouteLeg | None = None  # yalnız persona verildiğinde
    summary: RouteSummary
    top_risky: list[RouteSegment] = []  # güvenli/önerilen rotadaki en riskliler


class WeatherResponse(BaseModel):
    t: datetime
    precipitation: float | None = None
    temperature_2m: float | None = None
    wind_speed_10m: float | None = None
    weather_code: float | None = None


class HotspotItem(BaseModel):
    segment_id: str
    risk_score: int
    lat: float
    lng: float


class TimelinePoint(BaseModel):
    hour: int
    risk_score: int

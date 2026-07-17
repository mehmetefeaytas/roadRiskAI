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


class RouteLeg(BaseModel):
    coordinates: list[list[float]]  # [[lat, lng], ...] (Leaflet sırası)
    distance_m: float
    time_min: float
    mean_risk: float
    risk_exposure: float


class RouteSummary(BaseModel):
    fastest_min: float
    safest_min: float
    extra_min: float
    risk_reduction_pct: float


class RouteResponse(BaseModel):
    fastest: RouteLeg
    safest: RouteLeg
    summary: RouteSummary

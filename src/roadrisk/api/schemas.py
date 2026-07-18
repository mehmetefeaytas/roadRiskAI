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
    regions_loaded: list[str] = []
    note: str = "Simüle gerçek zamanlı (geçmiş veri replay)."


class RegionInfo(BaseModel):
    """Yüklü bir bölgenin arayüz seçicisi için özeti."""

    key: str
    name: str
    primary: bool
    n_segments: int
    center: dict  # {"lat": .., "lng": ..}
    bbox: dict    # {"north","south","east","west"}
    date_start: str
    date_end: str
    models: list[str]
    crime_layer: bool
    ksi: bool


class RegionsResponse(BaseModel):
    primary: str
    regions: list[RegionInfo]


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
    mode: str = "replay"  # replay | forecast
    top_risky: list[RouteSegment] = []  # güvenli/önerilen rotadaki en riskliler


class WeatherResponse(BaseModel):
    t: datetime
    mode: str = "replay"  # replay (geçmiş) | forecast (48s gerçek tahmin)
    precipitation: float | None = None
    temperature_2m: float | None = None
    wind_speed_10m: float | None = None
    weather_code: float | None = None


class AlternativeLeg(RouteLeg):
    """Pareto alternatifi: RouteLeg + iki-amaç değerleri."""

    alpha: float
    ops_usd: float      # zaman + yakıt
    safety_usd: float   # λ·kaza + μ·suç


class AlternativesResponse(BaseModel):
    alternatives: list[AlternativeLeg]
    recommended_index: int
    method: str  # weighted_sum_scan — dışbükey cephe (beyan)
    alphas: list[float]
    mode: str = "replay"


class DepartureScanRequest(BaseModel):
    origin: LatLng
    dest: LatLng
    start_t: datetime
    window_h: int = Field(default=12, ge=1, le=48)
    step_h: int = Field(default=1, ge=1, le=6)
    lam: float | None = None
    persona: str | None = None


class DeparturePoint(BaseModel):
    t: datetime
    mode: str  # replay | forecast
    time_min: float
    mean_risk: float
    mean_crime_risk: float
    risk_exposure: float
    total_cost_usd: float | None = None  # yalnız persona verildiğinde


class DepartureScanResponse(BaseModel):
    points: list[DeparturePoint]
    best_departure: DeparturePoint
    objective: str  # total_cost_usd | risk_exposure
    # İnsan-okunur kalkış önerisi (gerçek skorlardan türetilir; ör.
    # "En düşük maliyet 17:00; ilk saate göre %X daha düşük.").
    recommendation: str | None = None


class BatchStop(LatLng):
    """Teslimat noktası — LatLng (opsiyonel etiket ileride eklenebilir)."""


class BatchPlanRequest(BaseModel):
    depot: LatLng
    stops: list[LatLng] = Field(min_length=1, max_length=500)
    t: datetime
    persona: str = Field(description="Kargo profili (zorunlu — USD sıralama için).")


class OrderedStop(BaseModel):
    order: int          # ziyaret sırası (0 = depo)
    stop_index: int     # orijinal listedeki 0-tabanlı indeks; depo için -1
    lat: float
    lng: float


class BatchLeg(RouteLeg):
    """Toplu plan bacağı: RouteLeg + operasyon/güvenlik USD ayrışımı."""

    ops_usd: float
    safety_usd: float


class BatchTotal(BaseModel):
    distance_m: float
    time_min: float
    ops_usd: float
    safety_usd: float
    total_usd: float


class BatchPlanResponse(BaseModel):
    ordered_stops: list[OrderedStop]
    legs: list[BatchLeg]
    total: BatchTotal
    method: str = "nn_2opt"  # sezgisel — optimal tur garanti değil (beyan)
    note: str
    n_dijkstra: int
    elapsed_ms: int
    mode: str = "replay"


class PricingExposureRequest(BaseModel):
    """Maruziyet + prim isteği. segment_ids | address | (origin+dest)'ten biri."""

    t: datetime
    profile: str = "personal"
    segment_ids: list[str] | None = Field(default=None, max_length=500)
    address: LatLng | None = None
    origin: LatLng | None = None
    dest: LatLng | None = None


class ExposureSegment(BaseModel):
    segment_id: str
    mean_risk: float
    length_m: float
    exposure_km: float


class PricingResult(BaseModel):
    """Prim dökümü. base_rate/load config aktüeryal varsayımıdır (model değil)."""

    profile: str
    base_rate_usd: float
    load_multiplier: float
    risk_load_usd: float
    premium_usd: float
    note: str


class PricingExposureResponse(BaseModel):
    segments: list[ExposureSegment]
    total_exposure_km: float
    mean_risk: float
    n_timestamps: int
    method: str  # time_weighted_grid (beyan)
    pricing: PricingResult
    resolved_from: str  # segment_ids | address | route
    mode: str = "replay"


class PricingClaimRequest(BaseModel):
    t: datetime
    segment_id: str | None = None
    address: LatLng | None = None


class PricingClaimResponse(BaseModel):
    segment_id: str
    t: datetime
    risk_score: int = Field(ge=0, le=100)
    network_percentile: float
    interval: list[int] | None = None
    note: str
    mode: str = "replay"


class HotspotItem(BaseModel):
    segment_id: str
    risk_score: int
    lat: float
    lng: float


class TimelinePoint(BaseModel):
    hour: int
    risk_score: int


class SegmentOverride(BaseModel):
    """What-if karşı-olgu: seçili segmentlere uygulanacak yol tasarımı değişikliği.

    En az bir alan verilmelidir. Değişken alanlar model özellikleridir; başka
    hiçbir şey değişmez (kaza geçmişi, komşu propagasyonu sabit kalır).
    """

    maxspeed_kph: float | None = Field(default=None, ge=5, le=130)
    highway: str | None = None
    lanes: int | None = Field(default=None, ge=1, le=8)


class SimulateRequest(BaseModel):
    """Müdahale simülasyonu isteği: seçili segmentlere aynı değişikliği uygula."""

    segment_ids: list[str] = Field(min_length=1, max_length=500)
    t: datetime
    overrides: SegmentOverride


class SimScore(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    prob: float
    ksi_score: int | None = None  # göreli yüzdelik (0-100), mutlak DEĞİL


class SimSegment(BaseModel):
    segment_id: str
    before: SimScore
    after: SimScore
    risk_delta: int          # after - before (negatif = risk düştü)
    ksi_delta: int | None = None


class SimSummary(BaseModel):
    """Ağ-geneli karşı-olgu özeti (yalnız etkilenen segmentler üzerinde)."""

    n_segments: int
    mean_risk_before: float
    mean_risk_after: float
    mean_risk_delta: float
    # Maruziyet = Σ (risk/100)·km (cost_model deseni) — mesafe-ağırlıklı.
    risk_exposure_before: float
    risk_exposure_after: float
    risk_exposure_delta: float
    mean_ksi_delta: float | None = None


class SimulateResponse(BaseModel):
    segments: list[SimSegment]
    summary: SimSummary
    method: str = "counterfactual_rescoring"
    # DÜRÜSTLÜK: skorlar GÖRELİ (risk 0-100 kalibre olasılık, KSI yüzdelik).
    # "Önlenen kaza/can sayısı" DEĞİLDİR — mutlak birime çevrilmez.
    note: str = (
        "Karşı-olgu yeniden skorlama. Risk = kalibre P(kaza) 0-100; KSI = göreli "
        "yüzdelik. Mutlak olay/can sayısı üretilmez. Değişmeyen: kaza geçmişi, "
        "komşu propagasyonu."
    )
    mode: str = "replay"
    overrides: dict


class NarrateRequest(BaseModel):
    """Doğal dil özeti isteği: gerçek sayıları etiketli sözlük olarak taşır."""

    kind: str = Field("report", description="report|simulate|pricing|departure")
    # {etiket: değer} — değerler GERÇEK model çıktıları (sayı veya kısa metin).
    facts: dict[str, str | float | int]


class NarrateResponse(BaseModel):
    """Doğal dil özeti yanıtı — NARRATION etiketli.

    `source="qwen2.5:7b-instruct"` → LLM üretti (yalnız gerçek sayılardan, sayısal
    doğrulamadan geçti). `source="deterministic"` + `fallback=true` → LLM kapalı/
    erişilemez/doğrulama başarısız; metin sabit şablondan üretildi.
    """

    text: str
    source: str
    fallback: bool = False
    note: str = (
        "NARRATION: doğal dil özeti yalnız gerçek model çıktılarını yeniden ifade "
        "eder; yeni sayı üretmez, sayısal doğrulama filtresinden geçer."
    )


class ReportRenderRequest(BaseModel):
    """İstek-üzerine rapor üretimi: kind + ilgili panelin gerçek girdi parametreleri.

    `params`, ilgili compute endpoint'inin gövdesidir (ör. route → RouteRequest
    alanları); sunucu bu girdilerle SONUCU YENİDEN HESAPLAR (istemci sayısına
    güvenilmez — dürüstlük). segment/compare/executive için ek anahtarlar:
    `segment_id`, `segment_ids`, `t`, `hour`, `n`.
    """

    kind: str = Field(
        description=(
            "route|batch|pricing|claim|simulate|segment|backtest|executive|compare"
        )
    )
    params: dict = Field(default_factory=dict)


class ReportListItem(BaseModel):
    """Arşivlenmiş bir raporun listeleme kaydı."""

    name: str        # dosya adı (report/open için)
    kind: str
    created: str     # ISO zaman damgası (dosya değişiklik zamanı)
    title: str       # insan-okunur rapor başlığı

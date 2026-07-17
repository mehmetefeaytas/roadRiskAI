"""Genelleştirilmiş rota maliyeti (USD) — kargo profili (persona) tabanlı.

Yüksek güvenlikli taşımalar (darphane, mücevher, konvoy) için rota kararı tek
bir dolar-cinsinden maliyeti minimize eder::

    edge_cost($) = c_time · time_min                          (sürücü+araç zamanı)
                 + length_km · (L/100km / 100) · fuel_price   (yakıt)
                 + λ_crash · (crash_risk/100) · length_km     (kaza maruziyeti)
                 + μ_crime · (crime_risk/100) · length_km     (suç maruziyeti)

Risk terimleri mesafe-ağırlıklıdır (maruziyet = yoğunluk × uzunluk); böylece
kenar maliyetleri toplamı rota maliyetine eşittir ve Dijkstra doğru çalışır.
λ, μ ≥ 0 olduğundan maliyet risk skorlarında monoton artandır (testle doğrulanır).

DÜRÜSTLÜK: c_time / yakıt fiyatı / tüketim değerleri modelden gelmez —
config'te açık, kullanıcı-ayarlı VARSAYIMLARDIR ve UI'da öyle etiketlenir.
Kaza riski gerçek modelden (kalibre P(kaza) → 0-100), suç riski gerçek SFPD
kayıtlarının tarihsel indeksinden gelir.
"""

from __future__ import annotations

from dataclasses import dataclass

from roadrisk.config import Config

#: Sıfır ağırlıklı kenar bırakmamak için alt sınır (Dijkstra pozitiflik şartı).
MIN_EDGE_COST = 1e-6


@dataclass(frozen=True)
class PersonaParams:
    """Çözülmüş kargo profili: eksik alanlar route_cost varsayılanlarıyla dolu."""

    name: str
    lambda_crash_usd_per_km: float
    mu_crime_usd_per_km: float
    fuel_l_per_100km: float
    value_of_time_usd_per_min: float
    fuel_price_usd_per_l: float

    def __post_init__(self) -> None:
        if self.lambda_crash_usd_per_km < 0 or self.mu_crime_usd_per_km < 0:
            raise ValueError("λ ve μ negatif olamaz (monotonluk garantisi).")


def resolve_persona(cfg: Config, name: str) -> PersonaParams:
    """Config'ten persona çözer; boş alanları genel varsayılanlarla doldurur.

    Raises:
        KeyError: `name` config `personas` içinde tanımlı değilse.
    """
    if name not in cfg.personas:
        raise KeyError(
            f"Bilinmeyen kargo profili: {name!r}. Tanımlılar: {sorted(cfg.personas)}"
        )
    p = cfg.personas[name]
    rc = cfg.route_cost
    return PersonaParams(
        name=name,
        lambda_crash_usd_per_km=p.lambda_crash_usd_per_km,
        mu_crime_usd_per_km=p.mu_crime_usd_per_km,
        fuel_l_per_100km=(
            p.fuel_l_per_100km
            if p.fuel_l_per_100km is not None
            else rc.default_fuel_l_per_100km
        ),
        value_of_time_usd_per_min=(
            p.value_of_time_usd_per_min
            if p.value_of_time_usd_per_min is not None
            else rc.value_of_time_usd_per_min
        ),
        fuel_price_usd_per_l=rc.fuel_price_usd_per_l,
    )


def cost_breakdown(
    time_s: float,
    length_m: float,
    crash_risk: float,
    crime_risk: float,
    p: PersonaParams,
) -> dict[str, float]:
    """Tek kenar (veya toplam) için USD maliyet bileşenleri.

    `crash_risk`/`crime_risk` 0-100 skordur; bir yol toplamı için bu fonksiyon
    kenar kenar çağrılıp bileşenler toplanır (additivity).
    """
    time_min = float(time_s) / 60.0
    length_km = float(length_m) / 1000.0
    time_usd = p.value_of_time_usd_per_min * time_min
    fuel_usd = length_km * (p.fuel_l_per_100km / 100.0) * p.fuel_price_usd_per_l
    crash_usd = p.lambda_crash_usd_per_km * (float(crash_risk) / 100.0) * length_km
    crime_usd = p.mu_crime_usd_per_km * (float(crime_risk) / 100.0) * length_km
    return {
        "time_usd": time_usd,
        "fuel_usd": fuel_usd,
        "crash_usd": crash_usd,
        "crime_usd": crime_usd,
        "total_usd": time_usd + fuel_usd + crash_usd + crime_usd,
    }


def edge_cost(
    time_s: float,
    length_m: float,
    crash_risk: float,
    crime_risk: float,
    p: PersonaParams,
) -> float:
    """Kenarın genelleştirilmiş maliyeti (USD) — Dijkstra ağırlığı.

    Pozitiflik: tüm terimler ≥ 0; tamamen sıfır kenarlar MIN_EDGE_COST'a
    kenetlenir ki en kısa yol algoritması dejenere olmasın.
    """
    total = cost_breakdown(time_s, length_m, crash_risk, crime_risk, p)["total_usd"]
    return max(total, MIN_EDGE_COST)

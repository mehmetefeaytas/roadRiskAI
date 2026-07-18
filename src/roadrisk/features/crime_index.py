"""Zaman-bantlı suç yoğunluk indeksi — segment başına 0-100 göreli suç riski.

DÜRÜSTLÜK: Bu bir TAHMİN MODELİ DEĞİLDİR. Geçmiş SFPD olay kayıtlarının
(kategori-ağırlıklı) segment merkezleri etrafındaki Gauss kernel yoğunluğunun,
zaman bandı içindeki YÜZDELİK SIRASIDIR (0-100). API bu yöntemi
`/crime/meta` üzerinden açıkça beyan eder; UI etiketi
"Suç yoğunluğu (tarihsel indeks)".

Zaman bantları: 6 saat-dilimi × hafta içi/sonu = 12 bant. Böylece gece/gündüz
ve hafta sonu farkları indekse taşınır (örn. gece hayatı bölgeleri gece
bandında yükselir).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from roadrisk.config import Config, get_config
from roadrisk.data import crime as crime_mod

logger = logging.getLogger(__name__)

#: processed altında indeks parquet dosyası adı.
CRIME_INDEX_PARQUET = "crime_index.parquet"

#: Saat-dilimi bantları: (ad, dahil başlangıç saati, hariç bitiş saati).
HOUR_BANDS: tuple[tuple[str, int, int], ...] = (
    ("00-06", 0, 6),
    ("06-10", 6, 10),
    ("10-16", 10, 16),
    ("16-19", 16, 19),
    ("19-22", 19, 22),
    ("22-24", 22, 24),
)

_METRIC_CRS = "EPSG:32610"  # UTM 10N — SF için metre cinsinden doğru


def band_of(ts_local: pd.Timestamp) -> str:
    """Yerel zaman damgasını '00-06|wd' benzeri bant anahtarına eşler."""
    hour = int(ts_local.hour)
    suffix = "we" if ts_local.dayofweek >= 5 else "wd"
    for name, lo, hi in HOUR_BANDS:
        if lo <= hour < hi:
            return f"{name}|{suffix}"
    raise ValueError(f"Saat bant dışı: {hour}")  # pragma: no cover — 0-23 kapsanır


def _band_keys(hours: pd.Series, weekend: pd.Series) -> pd.Series:
    """Vektörize bant anahtarı üretimi (olay tablosu için)."""
    edges = [lo for _, lo, _ in HOUR_BANDS] + [24]
    labels = [name for name, _, _ in HOUR_BANDS]
    band = pd.cut(hours, bins=edges, labels=labels, right=False, include_lowest=True)
    suffix = np.where(weekend, "we", "wd")
    return band.astype(str) + "|" + suffix


def all_bands() -> list[str]:
    """12 bant anahtarının tam listesi."""
    return [f"{name}|{sfx}" for name, _, _ in HOUR_BANDS for sfx in ("wd", "we")]


def build_crime_index(cfg: Config | None = None) -> pd.DataFrame:
    """Segment × bant suç yoğunluk indeksini hesaplar ve parquet'e yazar.

    Yöntem: her bant için, olay noktalarının (kategori ağırlıklı) segment
    merkezine Gauss kernel (sigma=cfg.crime.kernel_sigma_m, cutoff=cfg.crime.cutoff_m)
    katkılarının toplamı → bant içinde percentile-rank → 0-100 `crime_risk`.

    Returns:
        DataFrame kolonları: segment_id, band, crime_density, crime_risk.
    """
    from roadrisk.features import map_match

    cfg = cfg or get_config()
    if cfg.crime is None:
        raise ValueError("config.crime tanımlı değil; suç katmanı kapalı.")

    crime = crime_mod.load_crime(cfg)
    seg_path = cfg.paths.resolved("processed") / map_match.SEGMENTS_PARQUET
    import geopandas as gpd

    segments = gpd.read_parquet(seg_path)

    # Metrik CRS'te koordinatlar.
    seg_pts = segments.geometry.to_crs(_METRIC_CRS).centroid
    seg_xy = np.column_stack([seg_pts.x.to_numpy(), seg_pts.y.to_numpy()])
    crime_pts = crime.geometry.to_crs(_METRIC_CRS)
    crime_xy = np.column_stack([crime_pts.x.to_numpy(), crime_pts.y.to_numpy()])

    crime = crime.assign(band=_band_keys(crime["hour"], crime["is_weekend"]))

    rows = kernel_density_by_band(
        seg_ids=segments["segment_id"].to_numpy(),
        seg_xy=seg_xy,
        crime_xy=crime_xy,
        crime_weights=crime["weight"].to_numpy(dtype=float),
        crime_bands=crime["band"].to_numpy(),
        sigma_m=cfg.crime.kernel_sigma_m,
        cutoff_m=cfg.crime.cutoff_m,
    )

    out_path = cfg.paths.resolved("processed") / CRIME_INDEX_PARQUET
    rows.to_parquet(out_path)
    logger.info(
        "Suç indeksi yazıldı: %s (%d segment × %d bant)",
        out_path,
        rows["segment_id"].nunique(),
        rows["band"].nunique(),
    )
    return rows


def kernel_density_by_band(
    seg_ids: np.ndarray,
    seg_xy: np.ndarray,
    crime_xy: np.ndarray,
    crime_weights: np.ndarray,
    crime_bands: np.ndarray,
    sigma_m: float,
    cutoff_m: float,
) -> pd.DataFrame:
    """Bant başına Gauss kernel yoğunluğu + bant içi percentile (saf fonksiyon).

    Testler ağ/dosya olmadan bu fonksiyonu doğrular. Yoğunluk, cutoff içindeki
    olayların `w · exp(-d²/2σ²)` katkı toplamıdır; `crime_risk` bant içindeki
    yüzdelik sıradır (0-100, yoğunluk 0 olan segmentlerde 0).
    """
    from scipy.stats import rankdata

    tree = cKDTree(crime_xy) if len(crime_xy) else None
    frames: list[pd.DataFrame] = []
    for band in all_bands():
        mask = crime_bands == band
        density = np.zeros(len(seg_ids), dtype=float)
        if tree is not None and mask.any():
            band_tree = cKDTree(crime_xy[mask])
            w = crime_weights[mask]
            neighbors = band_tree.query_ball_point(seg_xy, r=cutoff_m)
            for i, idx in enumerate(neighbors):
                if not idx:
                    continue
                d = np.linalg.norm(crime_xy[mask][idx] - seg_xy[i], axis=1)
                density[i] = float(np.sum(w[idx] * np.exp(-(d**2) / (2.0 * sigma_m**2))))
        # Percentile: yalnız yoğunluğu >0 olanlar sıralanır; 0 → risk 0
        # (aksi halde "hiç olay yok" segmentleri taban yüzdelik alırdı).
        risk = np.zeros_like(density)
        pos = density > 0
        if pos.any():
            risk[pos] = 100.0 * rankdata(density[pos]) / pos.sum()
        frames.append(
            pd.DataFrame(
                {
                    "segment_id": seg_ids,
                    "band": band,
                    "crime_density": density,
                    "crime_risk": np.round(risk).astype(int),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


@dataclass
class CrimeIndex:
    """Bellekte tutulan bant→(segment→risk) sözlüğüyle O(1) suç riski servisi."""

    by_band: dict[str, dict[str, int]]
    coverage_note: str | None = None

    @classmethod
    def load(cls, cfg: Config | None = None) -> CrimeIndex | None:
        """processed/crime_index.parquet'ten yükler; dosya yoksa None döner."""
        cfg = cfg or get_config()
        path = cfg.paths.resolved("processed") / CRIME_INDEX_PARQUET
        if not path.exists():
            logger.warning("Suç indeksi yok (%s); katman kapalı.", path)
            return None
        df = pd.read_parquet(path)
        by_band = {
            band: dict(zip(g["segment_id"], g["crime_risk"], strict=True))
            for band, g in df.groupby("band")
        }
        logger.info(
            "CrimeIndex yüklendi: %d bant, %d segment.", len(by_band), df["segment_id"].nunique()
        )
        note = cfg.crime.coverage_note if cfg.crime else None
        return cls(by_band=by_band, coverage_note=note)

    def _band_map(self, t: pd.Timestamp) -> dict[str, int]:
        local = t.tz_convert("America/Los_Angeles")
        return self.by_band.get(band_of(local), {})

    def risk(self, segment_id: str, t: pd.Timestamp) -> int:
        """Tek segmentin t anındaki (bant) suç riski (0-100; bilinmiyorsa 0)."""
        return int(self._band_map(t).get(segment_id, 0))

    def risk_by_segment(self, t: pd.Timestamp) -> dict[str, int]:
        """t anındaki {segment_id: crime_risk} eşlemesi (rota motoru/harita)."""
        return self._band_map(t)

    def meta(self) -> dict:
        """Yöntem beyanı — API /crime/meta için (dürüstlük)."""
        out = {
            "method": "historical_density_index",
            "label_tr": "Suç yoğunluğu (tarihsel indeks)",
            "description": (
                "Geçmiş polis olay kayıtlarının kategori-ağırlıklı, zaman-bantlı "
                "Gauss kernel yoğunluğunun bant içi yüzdelik sırası (0-100). "
                "Bir tahmin modeli DEĞİLDİR; olasılık ifade etmez."
            ),
            "bands": all_bands(),
        }
        if self.coverage_note:
            # DÜRÜSTLÜK: veri sağlayıcının yetki alanı bölge bbox'ından darsa
            # kapsam dışı segmentlerde 0 = "veri yok" demektir, "güvenli" değil.
            out["coverage_note"] = self.coverage_note
        return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    result = build_crime_index()
    top = result.groupby("segment_id")["crime_risk"].mean().nlargest(10).round(1)
    logger.info("Ortalama suç riski en yüksek 10 segment:\n%s", top.to_string())

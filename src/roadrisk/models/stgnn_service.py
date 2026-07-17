"""STGNN serving: kaydedilmiş checkpoint'ten günlük-ilçe risk gridi.

Başlangıçta ilçe ST veri seti kurulur, checkpoint istatistikleriyle normalize
edilir, model bir kez çalıştırılır → `[T_gün, N_ilçe]` risk gridi önbelleğe alınır
(grad yok). `score(t)` anlık lookup. STGNN nadir-olay olasılıkları görünür olsun
diye **yüzdelik (percentile)** 0–100 GÖRELİ risk indeksine ölçeklenir (etiketli).

KAPSAM: STGNN yalnızca **merkez koridor** segmentlerini, **günlük** çözünürlükte
kapsar (CatBoost: tüm ağ, saatlik). Bu fark API/arayüzde etiketlenir.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from roadrisk.config import Config, get_config
from roadrisk.models import stgnn as stgnn_mod

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
_LOCAL_TZ = "America/Los_Angeles"


@dataclass
class STGNNService:
    """STGNN günlük-ilçe risk servisi (önbellekli grid)."""

    segment_ids: list[str]
    dates: list[str]            # 'YYYY-MM-DD' sıralı
    risk_grid: np.ndarray       # [T, N] 0–100 göreli risk
    date_index: dict[str, int]

    @classmethod
    def load(cls, cfg: Config | None = None) -> STGNNService | None:
        """Checkpoint'ten servisi kurar. Checkpoint yoksa None döner."""
        import torch
        from scipy.stats import rankdata

        cfg = cfg or get_config()
        ckpt_path = REPO_ROOT / "models" / stgnn_mod.WEIGHTS_FILE
        if not ckpt_path.exists():
            logger.warning("STGNN checkpoint yok (%s); STGNN servisi kapalı.", ckpt_path)
            return None

        ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        data = stgnn_mod.build_st_dataset(cfg)
        if data["segment_ids"] != ckpt["segment_ids"]:
            logger.warning(
                "STGNN segment sırası checkpoint ile uyuşmuyor; STGNN servisi kapalı."
            )
            return None

        x = torch.tensor(data["x"])
        mean, std = ckpt["mean"], ckpt["std"]
        xn = (x - mean) / std
        ei = torch.tensor(data["edge_index"], dtype=torch.long)

        model = stgnn_mod.build_model(x.shape[2], ckpt["hidden"])
        model.load_state_dict(ckpt["state_dict"])
        model.train(False)
        with torch.no_grad():
            probs = torch.sigmoid(model(xn, ei)).T.numpy()  # [T, N]

        # Yüzdelik (percentile) → 0–100 göreli risk (nadir olasılıklar görünür olsun).
        flat = rankdata(probs.reshape(-1), method="average") / probs.size * 100.0
        grid = flat.reshape(probs.shape).astype(np.float32)

        logger.info(
            "STGNN servisi hazır: %d segment × %d gün (merkez koridor, günlük).",
            grid.shape[1], grid.shape[0],
        )
        return cls(
            segment_ids=data["segment_ids"],
            dates=data["dates"],
            risk_grid=grid,
            date_index={d: i for i, d in enumerate(data["dates"])},
        )

    def score(self, t: pd.Timestamp) -> pd.DataFrame:
        """t'nin yerel gününe ait ilçe segment riskleri (0–100 göreli)."""
        day = str(pd.Timestamp(t).tz_convert(_LOCAL_TZ).date())
        ti = self.date_index.get(day)
        if ti is None:  # aralık dışı → en yakın uç
            ti = 0 if day < self.dates[0] else len(self.dates) - 1
        risks = self.risk_grid[ti]
        return pd.DataFrame(
            {
                "segment_id": self.segment_ids,
                "risk_score": np.round(risks).astype(int),
                "prob": risks / 100.0,
            }
        )

    def covered(self) -> set[str]:
        """STGNN'in kapsadığı segment_id kümesi."""
        return set(self.segment_ids)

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
    """STGNN günlük risk servisi (önbellekli grid; ilçe VEYA tüm ağ)."""

    segment_ids: list[str]
    dates: list[str]            # 'YYYY-MM-DD' sıralı
    risk_grid: np.ndarray       # [T, N] 0–100 göreli risk
    date_index: dict[str, int]
    scope: str = "district"     # "district" | "full" (checkpoint'ten)

    @classmethod
    def load(
        cls, cfg: Config | None = None, models_dir: Path | None = None
    ) -> STGNNService | None:
        """Checkpoint'ten servisi kurar. Checkpoint yoksa None döner."""
        import torch
        from scipy.stats import rankdata

        cfg = cfg or get_config()
        ckpt_path = (models_dir or REPO_ROOT / "models") / stgnn_mod.WEIGHTS_FILE
        if not ckpt_path.exists():
            logger.warning("STGNN checkpoint yok (%s); STGNN servisi kapalı.", ckpt_path)
            return None

        ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        # Checkpoint hangi kapsamla eğitildiyse veri seti o kapsamla kurulur:
        # district=None → TÜM AĞ (A100 tüm-ağ koşusu), dict → o bbox.
        district = ckpt.get("district", stgnn_mod.DISTRICT)

        # Grid önbelleği: tüm-ağ çıkarımı ~50 s sürer; checkpoint değişmedikçe
        # hazır grid diskteki npz'den okunur (mtime ile eşleştirilir; pickle YOK
        # — yalnız sayısal/unicode diziler).
        grid_cache = ckpt_path.with_suffix(".grid.npz")
        ckpt_mtime = ckpt_path.stat().st_mtime
        if grid_cache.exists():
            cached = np.load(grid_cache)
            if float(cached["ckpt_mtime"]) == ckpt_mtime:
                logger.info("STGNN grid önbelleği kullanılıyor: %s", grid_cache.name)
                scope = "full" if district is None else "district"
                dates = [str(d) for d in cached["dates"]]
                return cls(
                    segment_ids=[str(s) for s in cached["segment_ids"]],
                    dates=dates,
                    risk_grid=cached["grid"],
                    date_index={d: i for i, d in enumerate(dates)},
                    scope=scope,
                )

        data = stgnn_mod.build_st_dataset(cfg, district=district)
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
        # Colab tüm-ağ checkpoint'i katmanları g1/g2 adlandırır; yerel sınıf
        # gcn1/gcn2 kullanır — anahtarlar yüklemede eşlenir (mimari birebir aynı).
        state = {
            k.replace("g1.", "gcn1.", 1).replace("g2.", "gcn2.", 1)
            if (k.startswith("g1.") or k.startswith("g2.")) else k: v
            for k, v in ckpt["state_dict"].items()
        }
        model.load_state_dict(state)
        model.train(False)
        # Parçalı çıkarım: tüm-ağ (27k segment × 911 gün) GRU'su tek geçişte
        # ~10+ GB ister; 128 günlük parçalar + taşınan gizli durum ile çıktı
        # BİREBİR aynıdır (GRU ardışıktır) ve bellek sınırlı kalır.
        chunk = 128
        with torch.no_grad():
            h = None
            parts = []
            for c0 in range(0, xn.shape[0], chunk):
                c1 = min(c0 + chunk, xn.shape[0])
                sp = [
                    model.act(model.gcn2(model.act(model.gcn1(xn[t], ei)), ei))
                    for t in range(c0, c1)
                ]
                o, h = model.gru(torch.stack(sp, 1), h)
                parts.append(torch.sigmoid(model.head(o).squeeze(-1)).T)  # [chunk, N]
            probs = torch.cat(parts, 0).numpy()  # [T, N]

        # Yüzdelik (percentile) → 0–100 göreli risk (nadir olasılıklar görünür olsun).
        flat = rankdata(probs.reshape(-1), method="average") / probs.size * 100.0
        grid = flat.reshape(probs.shape).astype(np.float32)

        np.savez_compressed(
            grid_cache, grid=grid, segment_ids=np.array(data["segment_ids"]),
            dates=np.array(data["dates"]), ckpt_mtime=ckpt_mtime,
        )
        scope = "full" if district is None else "district"
        logger.info(
            "STGNN servisi hazır: %d segment × %d gün (%s, günlük).",
            grid.shape[1], grid.shape[0],
            "TÜM AĞ" if scope == "full" else "merkez koridor",
        )
        return cls(
            segment_ids=data["segment_ids"],
            dates=data["dates"],
            risk_grid=grid,
            date_index={d: i for i, d in enumerate(data["dates"])},
            scope=scope,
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

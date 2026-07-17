"""RoadRisk AI — spatio-temporal accident risk prediction demo.

Alt paketler:
- ``data``      : kaza/yol/hava veri ingestion
- ``features``  : map-matching + feature engineering
- ``models``    : baseline (CatBoost), STGNN, açıklanabilirlik (SHAP)
- ``routing``   : risk-ağırlıklı güvenli rota
- ``api``       : FastAPI serving katmanı
"""

from __future__ import annotations

__version__ = "0.1.0"

from roadrisk.config import Config, get_config, load_config

__all__ = ["Config", "get_config", "load_config", "__version__"]

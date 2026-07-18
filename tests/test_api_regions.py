"""B1: çoklu-bölge API testleri — /regions, bölge çözümü, geri uyumluluk."""

from __future__ import annotations

import pytest

from roadrisk.config import REPO_ROOT, BBox, Config, load_config, resolve_models_dir
from roadrisk.models.baseline import FEATURE_META_FILE, MODEL_FILE, MODELS_DIR

_MODEL_READY = (MODELS_DIR / MODEL_FILE).exists() and (
    MODELS_DIR / FEATURE_META_FILE
).exists()


class TestResolveModelsDir:
    def _cfg(self, models_dir: str | None = None) -> Config:
        return Config(
            region_name="Test",
            bbox=BBox(north=38, south=37, east=-122, west=-123),
            date_start="2021-01-01", date_end="2023-06-30",
            models_dir=models_dir,
        )

    def test_san_francisco_koke_gider(self) -> None:
        assert resolve_models_dir("san_francisco", self._cfg()) == REPO_ROOT / "models"

    def test_diger_bolge_alt_dizine(self) -> None:
        assert (
            resolve_models_dir("oakland", self._cfg())
            == REPO_ROOT / "models" / "oakland"
        )

    def test_yaml_beyani_kurali_ezer(self) -> None:
        assert (
            resolve_models_dir("los_angeles", self._cfg("models/la"))
            == REPO_ROOT / "models" / "la"
        )

    def test_la_yaml_models_dir_tanimli(self) -> None:
        cfg = load_config(region="los_angeles")
        assert cfg.models_dir == "models/la"


@pytest.mark.skipif(not _MODEL_READY, reason="Eğitilmiş model yok (önce `make train`).")
class TestRegionsApi:
    @pytest.fixture(scope="class")
    def client(self):
        from fastapi.testclient import TestClient

        from roadrisk.api.main import app

        with TestClient(app) as c:
            yield c

    def test_regions_endpoint(self, client) -> None:
        r = client.get("/regions")
        assert r.status_code == 200
        body = r.json()
        assert body["primary"] == "san_francisco"
        assert len(body["regions"]) >= 1
        first = body["regions"][0]
        assert first["primary"] is True
        assert first["center"]["lat"] and first["bbox"]["north"]
        assert "catboost" in first["models"]

    def test_bilinmeyen_bolge_404(self, client) -> None:
        r = client.get("/segments", params={"t": "2023-02-15T18:00:00Z", "region": "mars"})
        assert r.status_code == 404
        assert "Yüklü bölgeler" in r.json()["detail"]

    def test_paramsiz_istek_birincile_gider(self, client) -> None:
        r = client.get("/health")
        assert r.status_code == 200
        body = r.json()
        assert "San Francisco" in body["region"]
        assert "san_francisco" in body["regions_loaded"]

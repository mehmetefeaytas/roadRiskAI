# RoadRisk AI — API için opsiyonel tek konteyner.
# NOT: Model + işlenmiş veri (make train sonrası) imaj içine kopyalanmalıdır;
# bu Dockerfile yalnızca serving katmanını (FastAPI) çalıştırır.
#
# Build:  docker build -t roadrisk-api .
# Run:    docker run -p 8000:8000 roadrisk-api
# (data/interim, data/processed ve models/ dizinleri mevcut olmalı.)

FROM python:3.11-slim

# Geospatial kütüphaneler için sistem bağımlılıkları (shapely/pyproj/geopandas).
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libgeos-dev libspatialindex-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt pyproject.toml ./
# Serving için torch/torch-geometric gerekmez (STGNN eğitimi Colab'da) — ama
# basitlik için tam requirements kurulur. Daha ince imaj isteyen ayıklayabilir.
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY config/ ./config/
COPY data/ ./data/
COPY models/ ./models/
RUN pip install --no-cache-dir -e . --no-deps

EXPOSE 8000
CMD ["uvicorn", "roadrisk.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

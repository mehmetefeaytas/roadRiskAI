# RoadRisk AI — API imajı (çok aşamalı build).
#
# İmaj yalnızca kod + bağımlılık içerir; data/, models/ ve web/tiles/ imaja
# GÖMÜLMEZ — docker-compose bunları volume olarak bağlar. Böylece imaj bir kez
# build edilir, veri/model güncellemeleri rebuild gerektirmez.
#
# Tek başına kullanım:
#   docker build -t roadrisk-api .
#   docker run -p 8000:8000 -v ./data:/app/data -v ./models:/app/models roadrisk-api
# Önerilen kullanım: docker compose up  (README → "Docker ile Kurulum")

# ---- Aşama 1: bağımlılıklar (build araçları yalnızca burada) ----------------
FROM python:3.11-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

ENV VIRTUAL_ENV=/opt/venv
RUN python -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

COPY requirements.txt ./
# torch önce CPU wheel'inden kurulur (varsayılan PyPI wheel'i CUDA'lı ve ~6GB;
# STGNN serving CPU'da çalışır). requirements.txt'teki torch pinini karşılar.
RUN pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# ---- Aşama 2: runtime (build araçsız, root'suz) ------------------------------
FROM python:3.11-slim

# libgomp1: catboost/scikit-learn OpenMP koşusu için.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r roadrisk && useradd -r -g roadrisk -d /app roadrisk

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
COPY config/ ./config/

# Paket editable kurulur (REPO_ROOT=/app olarak çözülür); volume bağlama
# noktaları önceden oluşturulur ki root'suz kullanıcı yazabilsin.
RUN pip install --no-cache-dir -e . --no-deps \
    && mkdir -p data/raw data/interim data/processed models web/tiles \
                reports/generated mlruns cache \
    && chown -R roadrisk:roadrisk /app

USER roadrisk

EXPOSE 8000

# curl slim imajda yok — healthcheck Python stdlib ile yapılır.
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

CMD ["uvicorn", "roadrisk.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

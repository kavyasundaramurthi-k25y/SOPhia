# ---- SOPhia backend ---------------------------------------------------------
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=8 \
    HF_HOME=/models/hf SOPHIA_MODEL_CACHE_DIR=/models
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

# Install dependencies first for layer caching. CPU-only torch keeps the image small.
WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-ml.txt backend/constraints.txt ./
ARG INSTALL_ML=true
RUN pip install -c constraints.txt -r requirements.txt && \
    if [ "$INSTALL_ML" = "true" ]; then \
      pip install -c constraints.txt -r requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu ; fi

# Optionally bake the models into the image (no download at first start)
ARG PRELOAD_MODELS=false
COPY backend/scripts/preload_models.py /tmp/preload_models.py
RUN mkdir -p /models && if [ "$PRELOAD_MODELS" = "true" ]; then python /tmp/preload_models.py; fi

COPY backend/app ./app
COPY backend/scripts ./scripts
COPY sample_documents /app/sample_documents
COPY evaluation /app/evaluation

RUN useradd --create-home --uid 1000 sophia && mkdir -p /data && chown -R sophia:sophia /app /data /models
USER sophia

ENV SOPHIA_DATA_DIR=/data SOPHIA_SAMPLE_DIR=/app/sample_documents
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=600s --retries=5 \
  CMD curl -fsS http://localhost:8000/api/v1/system/health || exit 1
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]

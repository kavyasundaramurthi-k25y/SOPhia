# Hugging Face Spaces (Docker SDK) image for the SOPhia API.
#
# Build context = a Space repository assembled by deploy/huggingface/deploy_space.py
# (this file as Dockerfile, the Space README.md, backend/, sample_documents/, evaluation/).
#
# Spaces run a single container, so Qdrant runs embedded on the container disk and the
# sample corpus is re-indexed on each cold start; set SOPHIA_QDRANT_URL /
# SOPHIA_QDRANT_API_KEY (Space secrets) to use a Qdrant Cloud cluster instead.
# The real models are baked into the image at build time: no download at start-up, and
# SOPHIA_ALLOW_MODEL_FALLBACK=false makes a failed model load an error, not a silent fallback.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=8 \
    HF_HOME=/home/user/models/hf SOPHIA_MODEL_CACHE_DIR=/home/user/models \
    SOPHIA_DATA_DIR=/home/user/data SOPHIA_SAMPLE_DIR=/home/user/app/sample_documents \
    SOPHIA_ALLOW_MODEL_FALLBACK=false SOPHIA_ENVIRONMENT=production PORT=7860 \
    PATH=/home/user/.local/bin:$PATH
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app/backend

COPY --chown=user backend/requirements.txt backend/requirements-ml.txt backend/constraints.txt ./
RUN pip install --user -c constraints.txt -r requirements.txt && \
    pip install --user -c constraints.txt -r requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu

COPY --chown=user backend/scripts/preload_models.py /tmp/preload_models.py
RUN python /tmp/preload_models.py

COPY --chown=user backend/app ./app
COPY --chown=user sample_documents /home/user/app/sample_documents
COPY --chown=user evaluation /home/user/app/evaluation

EXPOSE 7860
# SOPHIA_SECRET_KEY and SOPHIA_AUTH_MODE (both required in production), SOPHIA_ADMIN_PASSWORD, SOPHIA_CORS_ORIGINS and the optional
# SOPHIA_LLM_* / SOPHIA_QDRANT_* values come from the Space's secrets and variables.
CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --proxy-headers --forwarded-allow-ips='*'"]

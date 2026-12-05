# Hugging Face Spaces (Docker SDK) image for the SOPhia API.
# Spaces run a single container, so Qdrant runs in embedded (local) mode on the
# container disk, or point SOPHIA_QDRANT_URL at Qdrant Cloud (Space secret).
# Copy this file to the root of the Space repository together with backend/,
# sample_documents/ and evaluation/.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/home/user/models/hf \
    SOPHIA_MODEL_CACHE_DIR=/home/user/models SOPHIA_DATA_DIR=/home/user/data \
    SOPHIA_SAMPLE_DIR=/home/user/app/sample_documents PORT=7860 \
    SOPHIA_CORS_ORIGINS='["*"]'
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app/backend
COPY --chown=user backend/requirements.txt backend/requirements-ml.txt ./
RUN pip install --user -r requirements.txt && \
    pip install --user -r requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu
COPY --chown=user backend/app ./app
COPY --chown=user sample_documents /home/user/app/sample_documents
COPY --chown=user evaluation /home/user/app/evaluation
EXPOSE 7860
CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port 7860"]

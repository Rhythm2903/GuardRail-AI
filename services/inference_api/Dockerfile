# ── Stage 1: dependency builder ──────────────────────────────────────────────
# Isolate pip install in a separate layer so code changes don't re-download deps
FROM python:3.11-slim AS builder

WORKDIR /build

# System deps needed to compile sentencepiece
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        cmake \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ── Stage 2: runtime image ────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

# Non-root user for security
RUN useradd --create-home --shell /bin/bash guardrail
WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application code
COPY main.py .

# Model cache directory — mount a volume here to persist downloaded weights
ENV HF_HOME=/app/.cache/huggingface
RUN mkdir -p /app/.cache/huggingface && chown -R guardrail:guardrail /app

USER guardrail

# Tune these via environment variables in docker-compose / Kubernetes
ENV MODEL_NAME="unitary/multilingual-toxic-xlm-roberta" \
    GUARDRAIL_THRESHOLD="0.65" \
    LORA_ADAPTER_PATH="" \
    CORS_ORIGINS="*" \
    OMP_NUM_THREADS="2" \
    MKL_NUM_THREADS="2"

EXPOSE 8000

# --workers 1 keeps a single model copy in memory per container.
# Scale horizontally by adding replicas, not workers.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

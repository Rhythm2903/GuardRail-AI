"""
services/inference_api/main.py

Standalone FastAPI microservice for toxicity inference.
Runs independently of Streamlit — can be scaled, replaced, or GPU-accelerated
without touching the frontend at all.

Endpoints:
  GET  /health          — liveness probe (used by Docker / Kubernetes)
  GET  /ready           — readiness probe (returns 503 until model is loaded)
  POST /predict         — score a single message
  POST /predict/batch   — score up to 32 messages in one call
"""

import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("guardrail.api")

MODEL_NAME = os.getenv("MODEL_NAME", "unitary/multilingual-toxic-xlm-roberta")
THRESHOLD  = float(os.getenv("GUARDRAIL_THRESHOLD", "0.65"))
MAX_CHARS  = 512
BATCH_LIMIT = 32

# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------

class PredictRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHARS)
    context_window: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("text")
    @classmethod
    def strip_text(cls, v: str) -> str:
        return v.strip()


class PredictResponse(BaseModel):
    is_toxic: bool
    score: float
    reason: str
    raw_labels: dict[str, float]
    model: str
    latency_ms: float


class BatchPredictRequest(BaseModel):
    items: list[PredictRequest] = Field(..., min_length=1, max_length=BATCH_LIMIT)


class BatchPredictResponse(BaseModel):
    results: list[PredictResponse]
    total_latency_ms: float


class HealthResponse(BaseModel):
    status: str
    model_loaded: bool
    uptime_seconds: float


# ---------------------------------------------------------------------------
# Model — loaded once at startup, shared across all requests
# ---------------------------------------------------------------------------

class _ModelState:
    classifier  = None
    tokenizer   = None
    loaded      = False
    load_error: Optional[str] = None
    started_at  = time.time()


_model = _ModelState()


def _load_model() -> None:
    """Blocking model load — called once inside the lifespan handler."""
    import torch
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        pipeline,
    )

    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("MKL_NUM_THREADS", "2")

    logger.info("Loading model '%s'…", MODEL_NAME)
    t0 = time.time()

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, use_fast=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME, low_cpu_mem_usage=True
    )

    # Load LoRA adapter if one exists
    adapter_path = os.getenv("LORA_ADAPTER_PATH", "")
    if adapter_path and os.path.isdir(adapter_path):
        try:
            from peft import PeftModel
            model = PeftModel.from_pretrained(model, adapter_path)
            model = model.merge_and_unload()   # Bake adapter into weights for fast inference
            logger.info("LoRA adapter loaded and merged from '%s'.", adapter_path)
        except Exception as e:
            logger.warning("Could not load LoRA adapter: %s — using base model.", e)

    _model.classifier = pipeline(
        "text-classification",
        model=model,
        tokenizer=tokenizer,
        top_k=None,
        truncation=True,
        max_length=MAX_CHARS,
        device="cuda:0" if torch.cuda.is_available() else "cpu",
    )
    _model.tokenizer = tokenizer
    _model.loaded    = True
    logger.info("Model ready in %.1fs.", time.time() - t0)


# ---------------------------------------------------------------------------
# Lifespan — replaces deprecated @app.on_event("startup")
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        _load_model()
    except Exception as e:
        _model.load_error = str(e)
        logger.error("Model failed to load: %s", e)
    yield   # App runs here
    logger.info("Shutting down inference API.")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="GuardRail Inference API",
    description="Multilingual toxicity scoring microservice.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Nuance helpers (same logic as before, but living in the API now)
# ---------------------------------------------------------------------------

_DEFENSIVE = frozenset([
    "why did you say", "reported", "quoting", "stop saying",
    "flagged", "this is wrong", "example of", "discussing",
])
_EDUCATIONAL = frozenset([
    "educational purposes", "example of hate", "discussing the word",
    "for research", "counter-speech",
])


def _is_nuanced(text: str, context: list[str]) -> bool:
    lowered = text.lower().strip()
    if any(s in lowered for s in _EDUCATIONAL):
        return True
    for past in context:
        if lowered in past.lower() or past.lower() in lowered:
            if any(kw in lowered for kw in _DEFENSIVE):
                return True
    return False


def _build_reason(label_map: dict, is_toxic: bool) -> str:
    if not is_toxic:
        return "Content classified as safe."
    secondary = [l for l, s in label_map.items() if l != "toxicity" and s >= 0.40]
    if secondary:
        return f"Elevated markers detected: {', '.join(secondary)}."
    return "High probability of toxic or dehumanising language."


def _score_one(req: PredictRequest) -> tuple[dict, float]:
    """Run the classifier and return (label_map, latency_ms)."""
    t0  = time.perf_counter()
    raw = _model.classifier(req.text[:MAX_CHARS])[0]
    ms  = (time.perf_counter() - t0) * 1000
    return {item["label"]: round(item["score"], 4) for item in raw}, ms


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health", response_model=HealthResponse, tags=["ops"])
def health():
    return HealthResponse(
        status="ok",
        model_loaded=_model.loaded,
        uptime_seconds=round(time.time() - _model.started_at, 1),
    )


@app.get("/ready", tags=["ops"])
def ready():
    if not _model.loaded:
        detail = _model.load_error or "Model is still loading."
        raise HTTPException(status_code=503, detail=detail)
    return {"status": "ready"}


@app.post("/predict", response_model=PredictResponse, tags=["inference"])
def predict(req: PredictRequest):
    if not _model.loaded:
        raise HTTPException(status_code=503, detail="Model not ready.")

    if _is_nuanced(req.text, req.context_window):
        return PredictResponse(
            is_toxic=False, score=0.0,
            reason="Context check: educational, reporting, or counter-speech.",
            raw_labels={}, model=MODEL_NAME, latency_ms=0.0,
        )

    label_map, latency_ms = _score_one(req)
    score    = label_map.get("toxicity", max(label_map.values()))
    is_toxic = score >= THRESHOLD

    return PredictResponse(
        is_toxic=is_toxic,
        score=score,
        reason=_build_reason(label_map, is_toxic),
        raw_labels=label_map,
        model=MODEL_NAME,
        latency_ms=round(latency_ms, 2),
    )


@app.post("/predict/batch", response_model=BatchPredictResponse, tags=["inference"])
def predict_batch(req: BatchPredictRequest):
    if not _model.loaded:
        raise HTTPException(status_code=503, detail="Model not ready.")

    t_total = time.perf_counter()
    results = []

    for item in req.items:
        if _is_nuanced(item.text, item.context_window):
            results.append(PredictResponse(
                is_toxic=False, score=0.0,
                reason="Context check: educational, reporting, or counter-speech.",
                raw_labels={}, model=MODEL_NAME, latency_ms=0.0,
            ))
            continue

        label_map, latency_ms = _score_one(item)
        score    = label_map.get("toxicity", max(label_map.values()))
        is_toxic = score >= THRESHOLD

        results.append(PredictResponse(
            is_toxic=is_toxic,
            score=score,
            reason=_build_reason(label_map, is_toxic),
            raw_labels=label_map,
            model=MODEL_NAME,
            latency_ms=round(latency_ms, 2),
        ))

    return BatchPredictResponse(
        results=results,
        total_latency_ms=round((time.perf_counter() - t_total) * 1000, 2),
    )


# ---------------------------------------------------------------------------
# Global error handler — never expose stack traces to clients
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def global_error_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s: %s", request.url, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})

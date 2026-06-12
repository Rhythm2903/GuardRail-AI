"""
inference.py — Toxicity prediction client.

In production (INFERENCE_API_URL is set): calls the FastAPI microservice.
In local dev (no env var):               loads the model in-process as before.
"""

import logging
import os
from dataclasses import dataclass, field

from src.nuance import is_nuanced

logger = logging.getLogger(__name__)

INFERENCE_API_URL = os.getenv("INFERENCE_API_URL", "").rstrip("/")
MODEL_NAME        = os.getenv("MODEL_NAME", "unitary/multilingual-toxic-xlm-roberta")
THRESHOLD         = float(os.getenv("GUARDRAIL_THRESHOLD", "0.65"))
MAX_CHARS         = 512


@dataclass
class PredictionResult:
    is_toxic: bool
    score: float
    reason: str
    raw_labels: dict = field(default_factory=dict)
    latency_ms: float = 0.0


class ModerationEngine:
    """
    Unified interface regardless of whether inference is local or remote.
    """

    def __init__(self) -> None:
        if INFERENCE_API_URL:
            self._mode = "api"
            self._init_api_client()
            logger.info("ModerationEngine → API mode (%s)", INFERENCE_API_URL)
        else:
            self._mode = "local"
            self._init_local()
            logger.info("ModerationEngine → local mode (model in-process)")

    def _init_api_client(self) -> None:
        import httpx
        self._client = httpx.Client(base_url=INFERENCE_API_URL, timeout=30.0)

    def _init_local(self) -> None:
        os.environ.setdefault("OMP_NUM_THREADS", "2")
        os.environ.setdefault("MKL_NUM_THREADS", "2")

        from transformers import (
            AutoModelForSequenceClassification,
            AutoTokenizer,
            pipeline,
        )
        tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, use_fast=False)
        model = AutoModelForSequenceClassification.from_pretrained(
            MODEL_NAME, low_cpu_mem_usage=True
        )
        self._classifier = pipeline(
            "text-classification",
            model=model,
            tokenizer=tokenizer,
            top_k=None,
            truncation=True,
            max_length=MAX_CHARS,
        )

    def predict(self, text: str, context_window: list[str] | None = None) -> PredictionResult:
        if not isinstance(text, str) or not text.strip():
            return PredictionResult(False, 0.0, "Empty input — skipped.")

        context_window = context_window or []
        text = text[:MAX_CHARS]

        if self._mode == "api":
            return self._predict_api(text, context_window)
        return self._predict_local(text, context_window)

    def _predict_api(self, text: str, context_window: list[str]) -> PredictionResult:
        try:
            resp = self._client.post(
                "/predict",
                json={"text": text, "context_window": context_window},
            )
            resp.raise_for_status()
            data = resp.json()
            return PredictionResult(
                is_toxic   = data["is_toxic"],
                score      = data["score"],
                reason     = data["reason"],
                raw_labels = data.get("raw_labels", {}),
                latency_ms = data.get("latency_ms", 0.0),
            )
        except Exception as e:
            logger.error("Inference API call failed: %s — failing open.", e)
            return PredictionResult(
                False, 0.0,
                f"Inference API unavailable ({e}). Post allowed — flagged for review.",
            )

    def _predict_local(self, text: str, context_window: list[str]) -> PredictionResult:
        # Uses multilingual nuance module (Hindi/Hinglish/Arabic/etc.)
        if is_nuanced(text, context_window):
            return PredictionResult(
                False, 0.0,
                "Context check: educational, reporting, or counter-speech."
            )

        raw       = self._classifier(text)[0]
        label_map = {item["label"]: round(item["score"], 4) for item in raw}
        score     = label_map.get("toxicity", max(label_map.values()))
        is_toxic  = score >= THRESHOLD

        return PredictionResult(
            is_toxic   = is_toxic,
            score      = round(float(score), 4),
            reason     = self._build_reason(label_map, is_toxic),
            raw_labels = label_map,
        )

    @staticmethod
    def _build_reason(label_map: dict, is_toxic: bool) -> str:
        if not is_toxic:
            return "Content classified as safe."
        secondary = [l for l, s in label_map.items() if l != "toxicity" and s >= 0.40]
        if secondary:
            return f"Elevated markers detected: {', '.join(secondary)}."
        return "High probability of toxic or dehumanising language."
"""
training.py — LoRA fine-tuning pipeline for GuardRail AI.

Triggered automatically when enough labelled samples accumulate, or manually
from the Analytics tab.  Tracks every run with MLflow.

Requirements (add to requirements.txt if using):
    peft>=0.10.0
    mlflow>=2.12.0
    datasets>=2.19.0
    accelerate>=0.29.0
"""

import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_ROOT         = Path(__file__).resolve().parent.parent
DB_PATH       = _ROOT / "data" / "guardrail.db"
MODEL_NAME    = "unitary/multilingual-toxic-xlm-roberta"
ADAPTER_DIR   = _ROOT / "data" / "lora_adapter"        # Saved LoRA weights
MLFLOW_URI    = os.getenv("MLFLOW_TRACKING_URI", str(_ROOT / "data" / "mlruns"))
MIN_SAMPLES   = int(os.getenv("GUARDRAIL_RETRAIN_MIN_SAMPLES", "100"))  # Lower default for dev
TRAIN_EPOCHS  = int(os.getenv("GUARDRAIL_TRAIN_EPOCHS", "3"))


@dataclass
class TrainingResult:
    success: bool
    message: str
    samples_used: int = 0
    eval_accuracy: float = 0.0
    adapter_path: str = ""


def get_labelled_samples() -> list[dict]:
    """Pull confirmed labels from the moderator queue."""
    query = """
        SELECT user_text, moderator_status
        FROM   moderation_logs
        WHERE  moderator_status IN ('Confirmed_Hate', 'False_Positive')
    """
    conn = sqlite3.connect(str(DB_PATH))
    try:
        rows = conn.execute(query).fetchall()
    finally:
        conn.close()

    return [
        {
            "text":  row[0],
            # 1 = toxic, 0 = not toxic
            "label": 1 if row[1] == "Confirmed_Hate" else 0,
        }
        for row in rows
    ]


def count_labelled_samples() -> dict:
    """Return label counts without pulling all text data."""
    conn = sqlite3.connect(str(DB_PATH))
    try:
        confirmed = conn.execute(
            "SELECT COUNT(*) FROM moderation_logs WHERE moderator_status='Confirmed_Hate'"
        ).fetchone()[0]
        false_pos = conn.execute(
            "SELECT COUNT(*) FROM moderation_logs WHERE moderator_status='False_Positive'"
        ).fetchone()[0]
    finally:
        conn.close()
    return {"confirmed_hate": confirmed, "false_positive": false_pos, "total": confirmed + false_pos}


def run_lora_finetuning(force: bool = False) -> TrainingResult:
    """
    Main entry point.  Checks sample threshold, then runs LoRA fine-tuning.

    Args:
        force: Skip the MIN_SAMPLES threshold check (for manual triggers).

    Returns:
        TrainingResult dataclass with outcome details.
    """
    counts = count_labelled_samples()
    total  = counts["total"]

    if not force and total < MIN_SAMPLES:
        msg = (
            f"Not enough labelled samples ({total}/{MIN_SAMPLES}). "
            "Keep reviewing the moderator queue."
        )
        logger.info(msg)
        return TrainingResult(success=False, message=msg, samples_used=total)

    # Lazy imports — heavy deps only loaded when training actually runs
    try:
        import mlflow
        import numpy as np
        import torch
        from datasets import Dataset
        from peft import LoraConfig, TaskType, get_peft_model
        from sklearn.metrics import accuracy_score
        from sklearn.model_selection import train_test_split
        from transformers import (
            AutoModelForSequenceClassification,
            AutoTokenizer,
            Trainer,
            TrainingArguments,
        )
    except ImportError as e:
        msg = (
            f"Missing training dependency: {e}. "
            "Run: pip install peft mlflow datasets accelerate scikit-learn"
        )
        logger.error(msg)
        return TrainingResult(success=False, message=msg)

    logger.info("Starting LoRA fine-tuning with %d samples…", total)

    # ── 1. Load & split data ────────────────────────────────────────────────
    samples = get_labelled_samples()
    texts  = [s["text"]  for s in samples]
    labels = [s["label"] for s in samples]

    train_texts, eval_texts, train_labels, eval_labels = train_test_split(
        texts, labels, test_size=0.15, random_state=42, stratify=labels
    )

    # ── 2. Tokenise ─────────────────────────────────────────────────────────
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, use_fast=False)

    def tokenize(batch):
        return tokenizer(
            batch["text"],
            truncation=True,
            padding="max_length",
            max_length=128,
        )

    train_ds = Dataset.from_dict({"text": train_texts, "labels": train_labels}).map(tokenize, batched=True)
    eval_ds  = Dataset.from_dict({"text": eval_texts,  "labels": eval_labels }).map(tokenize, batched=True)

    # ── 3. Load base model + attach LoRA adapter ────────────────────────────
    base_model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME, num_labels=2, low_cpu_mem_usage=True
    )

    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=8,                    # Low-rank dimension — keeps adapter tiny
        lora_alpha=16,
        lora_dropout=0.1,
        target_modules=["query", "value"],
    )
    model = get_peft_model(base_model, lora_config)
    trainable, total_params = model.get_nb_trainable_parameters()
    logger.info(
        "LoRA trainable params: %d / %d (%.2f%%)",
        trainable, total_params, 100 * trainable / total_params,
    )

    # ── 4. Training arguments ───────────────────────────────────────────────
    ADAPTER_DIR.mkdir(parents=True, exist_ok=True)
    args = TrainingArguments(
        output_dir=str(ADAPTER_DIR / "checkpoints"),
        num_train_epochs=TRAIN_EPOCHS,
        per_device_train_batch_size=8,
        per_device_eval_batch_size=16,
        evaluation_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="accuracy",
        logging_steps=10,
        report_to="none",       # We handle MLflow manually below
        no_cuda=not torch.cuda.is_available(),
    )

    def compute_metrics(eval_pred):
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=-1)
        return {"accuracy": accuracy_score(labels, preds)}

    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        compute_metrics=compute_metrics,
    )

    # ── 5. Train with MLflow tracking ───────────────────────────────────────
    mlflow.set_tracking_uri(MLFLOW_URI)
    mlflow.set_experiment("guardrail-lora-finetuning")

    with mlflow.start_run() as run:
        mlflow.log_params({
            "base_model":    MODEL_NAME,
            "lora_r":        lora_config.r,
            "lora_alpha":    lora_config.lora_alpha,
            "train_samples": len(train_texts),
            "eval_samples":  len(eval_texts),
            "epochs":        TRAIN_EPOCHS,
        })

        trainer.train()
        eval_results = trainer.evaluate()
        accuracy     = eval_results.get("eval_accuracy", 0.0)

        mlflow.log_metrics({
            "eval_accuracy": accuracy,
            "eval_loss":     eval_results.get("eval_loss", 0.0),
        })

        # Save adapter weights
        adapter_path = str(ADAPTER_DIR / "latest")
        model.save_pretrained(adapter_path)
        tokenizer.save_pretrained(adapter_path)
        mlflow.log_artifacts(adapter_path, artifact_path="lora_adapter")

        logger.info(
            "Training complete. Accuracy: %.4f  Run ID: %s",
            accuracy, run.info.run_id,
        )

    return TrainingResult(
        success=True,
        message=f"Fine-tuning complete. Eval accuracy: {accuracy:.2%}",
        samples_used=total,
        eval_accuracy=accuracy,
        adapter_path=adapter_path,
    )

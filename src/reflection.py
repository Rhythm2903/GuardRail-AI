"""
reflection.py — Empathetic reflection generator using a local free LLM.

Model: Qwen/Qwen2.5-0.5B-Instruct  (~1 GB RAM, CPU-friendly, multilingual)
No API keys. No internet calls at runtime after first download.

Supports: English, Hindi, Hinglish, Urdu, Arabic, Spanish, French, German,
          Bengali, Tamil, Telugu, Marathi, Gujarati, Russian, Chinese.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

logger = logging.getLogger(__name__)

MODEL_ID       = os.getenv("REFLECTION_MODEL", "Qwen/Qwen2.5-0.5B-Instruct")
MAX_NEW_TOKENS = 180

_SEVERITY_THRESHOLDS = {
    "mild":     (0.0,  0.72),
    "moderate": (0.72, 0.87),
    "severe":   (0.87, 1.01),
}

_pipeline = None  # Loaded once, reused across calls


def _load_pipeline():
    global _pipeline
    if _pipeline is not None:
        return _pipeline

    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("MKL_NUM_THREADS", "2")

    from transformers import pipeline as hf_pipeline
    logger.info("Loading reflection model '%s'...", MODEL_ID)
    _pipeline = hf_pipeline(
        "text-generation",
        model=MODEL_ID,
        max_new_tokens=MAX_NEW_TOKENS,
        do_sample=True,
        temperature=0.7,
        top_p=0.9,
        device_map="auto",
    )
    logger.info("Reflection model ready.")
    return _pipeline


@dataclass
class ReflectionResult:
    message: str
    severity: str
    detected_language: str
    success: bool
    fallback: bool = False


def _detect_language(text: str) -> str:
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "Hindi"
    if any("\u0600" <= ch <= "\u06ff" for ch in text):
        return "Arabic / Urdu"
    if any("\u0980" <= ch <= "\u09ff" for ch in text):
        return "Bengali"
    if any("\u0b80" <= ch <= "\u0bff" for ch in text):
        return "Tamil"
    if any("\u0c00" <= ch <= "\u0c7f" for ch in text):
        return "Telugu"
    if any("\u0a80" <= ch <= "\u0aff" for ch in text):
        return "Gujarati"
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return "Chinese"
    if any("\u0400" <= ch <= "\u04ff" for ch in text):
        return "Russian"
    _hinglish = {
        "bhai", "yaar", "kya", "nahi", "hai", "tu", "tere", "teri",
        "bc", "mc", "saale", "harami", "kamina", "bakwaas", "yeh", "mujhe",
    }
    if any(w in _hinglish for w in text.lower().split()):
        return "Hinglish"
    return "English"


def _severity(score: float) -> str:
    for label, (lo, hi) in _SEVERITY_THRESHOLDS.items():
        if lo <= score < hi:
            return label
    return "severe"


_SYSTEM = (
    "You are a compassionate community guide. "
    "When a user posts hateful content, write a short empathetic reflection "
    "to help them understand the impact — not to shame them. "
    "Rules: (1) Reply in the SAME language as the flagged message. "
    "(2) Never quote the hateful content. "
    "(3) Mild -> gentle nudge; moderate -> honest concern; severe -> firm but human. "
    "(4) End with one open reflective question. "
    "(5) Under 100 words."
)

_SEVERITY_GUIDANCE = {
    "mild":     "Tone: gentle and curious. Assume good intent.",
    "moderate": "Tone: honest and concerned. Acknowledge real harm without shaming.",
    "severe":   "Tone: firm but human. Name the harm clearly. Invite empathy toward the target.",
}


def _build_prompt(text: str, score: float, reason: str, severity: str, lang: str) -> str:
    return (
        f"Flagged message toxicity: {score:.0%}. Reason: {reason}.\n"
        f"Severity: {severity}. {_SEVERITY_GUIDANCE[severity]}\n"
        f"Reply language: {lang}.\n\n"
        f"Flagged message:\n---\n{text}\n---\n\n"
        f"Write a compassionate reflection in {lang}. Do NOT quote the message."
    )


def generate_reflection(
    text: str,
    score: float,
    reason: str,
    raw_labels: dict | None = None,
) -> ReflectionResult:
    sev  = _severity(score)
    lang = _detect_language(text)

    try:
        pipe = _load_pipeline()
        messages = [
            {"role": "system", "content": _SYSTEM},
            {"role": "user",   "content": _build_prompt(text, score, reason, sev, lang)},
        ]
        output    = pipe(messages)
        generated = output[0]["generated_text"]

        # Chat pipeline returns list of turns; grab last assistant content
        if isinstance(generated, list):
            reflection_text = generated[-1].get("content", "").strip()
        else:
            reflection_text = str(generated).strip()

        if not reflection_text:
            raise ValueError("Empty generation")

        return ReflectionResult(
            message=reflection_text,
            severity=sev,
            detected_language=lang,
            success=True,
        )

    except Exception as exc:
        logger.error("Local reflection generation failed: %s", exc)
        return _fallback(sev)


def _fallback(severity: str) -> ReflectionResult:
    msgs = {
        "mild": (
            "Your message may come across more harshly than intended. "
            "Would you like to rephrase before posting?"
        ),
        "moderate": (
            "This message could genuinely hurt someone. Words carry real weight online. "
            "What would you want the reader to feel after seeing this?"
        ),
        "severe": (
            "This message contains language that can deeply harm people. "
            "There's a real person behind every screen. "
            "What would you want someone to feel after reading your words?"
        ),
    }
    return ReflectionResult(
        message=msgs.get(severity, msgs["moderate"]),
        severity=severity,
        detected_language="Unknown",
        success=False,
        fallback=True,
    )
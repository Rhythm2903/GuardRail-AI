"""
utils.py — UI helpers, token highlighter, and lightweight PII scrubber.
"""

import re

# ---------------------------------------------------------------------------
# PII scrubbing — strip obvious identifiers before storage / inference
# ---------------------------------------------------------------------------

_PII_PATTERNS: list[tuple[str, str]] = [
    (r"\b[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}\b",             "[EMAIL]"),
    (r"\b(?:\+?\d[\d\s\-().]{7,}\d)\b",                 "[PHONE]"),
    (r"\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b", "[CARD]"),
    (r"\b\d{3}-\d{2}-\d{4}\b",                          "[SSN]"),
]


def scrub_pii(text: str) -> str:
    """
    Replace common PII patterns with placeholder tokens.
    Applied before text is stored in the database or sent to the model.
    """
    for pattern, placeholder in _PII_PATTERNS:
        text = re.sub(pattern, placeholder, text)
    return text


# ---------------------------------------------------------------------------
# Token highlighter
# ---------------------------------------------------------------------------

_HTML_HIGHLIGHT = (
    "<mark style='"
    "background-color:#ffcccc;"
    "color:#cc0000;"
    "padding:2px 4px;"
    "border-radius:4px;"
    "font-weight:600;"
    "'>{word}</mark>"
)

# Fallback list used when the model doesn't provide per-token attributions
_DEFAULT_FLAGGED_WORDS: list[str] = [
    "hate", "kill", "trash", "scum", "idiot", "moron",
]


def highlight_toxic_tokens(text: str, flagged_words: list[str] | None = None) -> str:
    """
    Wrap *flagged_words* found in *text* with an HTML highlight span.

    Args:
        text:          The original message string.
        flagged_words: Words to highlight.  Falls back to _DEFAULT_FLAGGED_WORDS
                       when not supplied (useful for development / demos).

    Returns:
        HTML-safe string with highlighted tokens.
    """
    if flagged_words is None:
        flagged_words = _DEFAULT_FLAGGED_WORDS

    # Escape < > & in the base text to prevent XSS via user-supplied content
    safe_text = (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
    )

    for word in flagged_words:
        # Escape any regex special chars inside the word itself
        escaped = re.escape(word)
        pattern = re.compile(rf"\b({escaped})\b", re.IGNORECASE)
        replacement = _HTML_HIGHLIGHT.replace("{word}", r"\1")
        safe_text = pattern.sub(replacement, safe_text)

    return safe_text


# ---------------------------------------------------------------------------
# Session ID helper
# ---------------------------------------------------------------------------

def get_or_create_session_id() -> str:
    """
    Return a stable session identifier for the current Streamlit browser tab.
    Stored in st.session_state so it survives reruns within the same session.
    """
    import streamlit as st
    import uuid

    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid.uuid4())
    return st.session_state.session_id

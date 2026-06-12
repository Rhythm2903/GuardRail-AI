"""
nuance.py — Context-aware nuance detection for counter-speech, quoting, and reporting.

Expands the original keyword filter with:
  - Hindi, Hinglish, Urdu, and other South Asian language markers
  - Arabic, French, Spanish, German, Portuguese markers
  - Romanised transliterations of common defensive phrases
  - Educational / research framing across languages

Used by both src/inference.py (local mode) and services/inference_api/main.py.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# English — defensive / educational
# ---------------------------------------------------------------------------

_EN_DEFENSIVE = frozenset([
    "why did you say", "reported", "quoting", "stop saying",
    "flagged", "this is wrong", "example of", "discussing",
    "i was quoting", "quoting this", "reporting this",
    "screenshot of", "look what they said", "can you believe",
    "they wrote", "someone said", "he said", "she said",
    "this person said", "here is what", "documenting",
])

_EN_EDUCATIONAL = frozenset([
    "educational purposes", "example of hate", "discussing the word",
    "for research", "counter-speech", "awareness", "study",
    "academic", "journalism", "news article", "documentary",
    "fighting hate", "raising awareness", "this is harmful",
    "trigger warning", "content warning", "cw:", "tw:",
    "i do not agree", "i disagree with", "unacceptable",
    "this should not be said", "should not be acceptable",
    "hate speech is wrong", "racism is wrong", "bigotry is wrong",
])

# ---------------------------------------------------------------------------
# Hinglish / Hindi (romanised)
# ---------------------------------------------------------------------------

_HINGLISH_DEFENSIVE = frozenset([
    # "why did you say this" variants
    "yeh kyun kaha", "ye kyun likha", "iska matlab kya",
    "kyu bola", "kyun likha",
    # "reporting" / "flagging"
    "report kar raha", "report kar rahi", "flagging this",
    "screenshot le raha", "screenshot le rahi", "dekho inhone",
    # "quoting" / "look what they said"
    "unhone kaha", "usne kaha", "inhone likha", "ye likha hai",
    "yeh dekho", "yaar dekh", "bhai dekh",
    # Disagreement
    "galat hai", "yeh galat hai", "ye sahi nahi", "yeh sahi nahi",
    "nahi karna chahiye", "aise nahi bolte",
])

_HINGLISH_EDUCATIONAL = frozenset([
    # Educational / awareness
    "padhne ke liye", "jagrukta", "awareness ke liye",
    "research ke liye", "education ke liye", "samajhne ke liye",
    "nefrat ki baat", "nafrat failana", "nafrat galat hai",
    "nefrat failana galat", "aise bolna galat",
    # Counter-speech in Hinglish
    "yeh soch badlo", "soch badlo", "galat soch",
    "ye sunke bura laga", "sun ke dukh hua",
])

# ---------------------------------------------------------------------------
# Hindi (Devanagari script)
# ---------------------------------------------------------------------------

_HINDI_DEVANAGARI_DEFENSIVE = frozenset([
    "यह क्यों कहा", "रिपोर्ट कर रहा", "रिपोर्ट कर रही",
    "उन्होंने कहा", "इसने कहा", "देखो इन्होंने",
    "यह गलत है", "यह सही नहीं", "ऐसा नहीं बोलते",
])

_HINDI_DEVANAGARI_EDUCATIONAL = frozenset([
    "शिक्षा के लिए", "जागरूकता के लिए", "नफरत गलत है",
    "नफरत फैलाना गलत है", "यह नफरत है", "सोच बदलो",
    "ऐसी सोच गलत है",
])

# ---------------------------------------------------------------------------
# Urdu (Arabic script + romanised)
# ---------------------------------------------------------------------------

_URDU_DEFENSIVE = frozenset([
    "انہوں نے کہا", "یہ غلط ہے", "رپورٹ کر رہا ہوں",
    "unhone kaha", "yeh ghalat hai", "report kar raha hun",
    "nafrat ghalat hai",
])

# ---------------------------------------------------------------------------
# Arabic
# ---------------------------------------------------------------------------

_ARABIC_EDUCATIONAL = frozenset([
    "هذا خطأ", "هذا ليس صحيحاً", "أبلغ عن هذا",
    "للتوعية", "للبحث العلمي", "الكراهية خاطئة",
    "هذا كلام كراهية",
])

# ---------------------------------------------------------------------------
# Spanish
# ---------------------------------------------------------------------------

_SPANISH_EDUCATIONAL = frozenset([
    "con fines educativos", "ejemplo de odio", "discutiendo la palabra",
    "para investigación", "estoy reportando", "esto es incorrecto",
    "el odio está mal", "citando esto",
])

# ---------------------------------------------------------------------------
# French
# ---------------------------------------------------------------------------

_FRENCH_EDUCATIONAL = frozenset([
    "à des fins éducatives", "exemple de haine", "pour la recherche",
    "je signale ceci", "c'est faux", "la haine est mauvaise",
    "en citant",
])

# ---------------------------------------------------------------------------
# German
# ---------------------------------------------------------------------------

_GERMAN_EDUCATIONAL = frozenset([
    "zu bildungszwecken", "beispiel für hassrede", "zur forschung",
    "ich melde das", "das ist falsch", "hass ist falsch",
    "ich zitiere",
])

# ---------------------------------------------------------------------------
# Portuguese
# ---------------------------------------------------------------------------

_PORTUGUESE_EDUCATIONAL = frozenset([
    "para fins educacionais", "exemplo de discurso de ódio",
    "para pesquisa", "estou denunciando", "isso está errado",
    "o ódio é errado", "citando isso",
])

# ---------------------------------------------------------------------------
# Bengali (romanised)
# ---------------------------------------------------------------------------

_BENGALI_EDUCATIONAL = frozenset([
    "shiksha r jonno", "sচetona r jonno", "ghrina khoti",
    "eta uchit noy", "report korchi",
])

# ---------------------------------------------------------------------------
# Merge all sets
# ---------------------------------------------------------------------------

ALL_DEFENSIVE = (
    _EN_DEFENSIVE
    | _HINGLISH_DEFENSIVE
    | _HINDI_DEVANAGARI_DEFENSIVE
    | _URDU_DEFENSIVE
)

ALL_EDUCATIONAL = (
    _EN_EDUCATIONAL
    | _HINGLISH_EDUCATIONAL
    | _HINDI_DEVANAGARI_EDUCATIONAL
    | _ARABIC_EDUCATIONAL
    | _SPANISH_EDUCATIONAL
    | _FRENCH_EDUCATIONAL
    | _GERMAN_EDUCATIONAL
    | _PORTUGUESE_EDUCATIONAL
    | _BENGALI_EDUCATIONAL
)


def is_nuanced(text: str, context: list[str]) -> bool:
    """
    Return True if the message is likely counter-speech, quoting, or educational
    rather than genuine hate speech.

    Checks both the message text and any recent context messages.
    """
    lowered = text.lower().strip()

    # Direct educational framing in the message itself
    if any(phrase in lowered for phrase in ALL_EDUCATIONAL):
        return True

    # Devanagari educational phrases (exact containment, no lowercasing needed)
    if any(phrase in text for phrase in _HINDI_DEVANAGARI_EDUCATIONAL):
        return True

    # Arabic / Urdu script educational phrases
    if any(phrase in text for phrase in _ARABIC_EDUCATIONAL | _URDU_DEFENSIVE):
        return True

    # Context-aware defensive framing
    for past_msg in context:
        past_lowered = past_msg.lower()
        # If current message appears to be reacting to a prior message defensively
        if lowered in past_lowered or past_lowered in lowered:
            if any(kw in lowered for kw in ALL_DEFENSIVE):
                return True

    return False
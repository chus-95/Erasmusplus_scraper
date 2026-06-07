from __future__ import annotations

import re
from difflib import SequenceMatcher

from app.salto.models import TrainingOffer


LOOKUP_MARKERS = [
    "salto",
    "training",
    "curso",
    "course",
    "workshop",
    "busca",
    "búscame",
    "buscame",
    "encuentra",
    "internet",
    "preparedness",
]


def salto_lookup_query_from_message(message: str) -> str:
    text = _strip_urls(" ".join(message.split()))
    if not text or not any(marker in text.lower() for marker in LOOKUP_MARKERS):
        return ""

    quoted = _quoted_text(text)
    if quoted:
        return _clean_query(quoted)

    for pattern in [
        r"(?:búscame|buscame|busca|encuentra|lee|analiza|investiga|search|find)\s+(?:en internet\s+)?(?:el|la|este|ese|un|una)?\s*(?:curso|training|workshop)?\s*(.+)",
        r"(?:curso|training|workshop)\s+(?:llamado|named|called|sobre|de)?\s*(.+)",
    ]:
        match = re.search(pattern, text, flags=re.I)
        if match:
            return _clean_query(match.group(1))

    return _clean_query(text)


def select_best_training_offer(query: str, offers: list[TrainingOffer]) -> TrainingOffer | None:
    cleaned = _clean_query(query)
    if not cleaned or not offers:
        return None
    ranked = sorted(((training_match_score(cleaned, offer), offer) for offer in offers), key=lambda item: item[0], reverse=True)
    score, offer = ranked[0]
    return offer if score >= 0.34 else None


def training_match_score(query: str, offer: TrainingOffer) -> float:
    query_text = _clean_query(query).lower()
    title = _clean_query(offer.title).lower()
    haystack = " ".join([title, offer.summary.lower(), offer.description.lower()])
    query_tokens = _tokens(query_text)
    if not query_tokens:
        return 0.0
    title_tokens = _tokens(title)
    overlap = len(query_tokens & title_tokens) / max(1, len(query_tokens))
    sequence = SequenceMatcher(a=query_text, b=title).ratio()
    phrase_bonus = 0.2 if query_text in haystack or title in query_text else 0.0
    return min(1.0, max(overlap, sequence) + phrase_bonus)


def _strip_urls(text: str) -> str:
    return re.sub(r"https?://\S+", " ", text)


def _quoted_text(text: str) -> str:
    for pattern in [r'"([^"]{4,120})"', r"“([^”]{4,120})”", r"'([^']{4,120})'"]:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return ""


def _clean_query(value: str) -> str:
    text = re.split(
        r"\s+(?:y dime|y explica|y busca|and tell|and explain|is it|es para|para mí|para mi|me sirve|encaja)\b",
        value.strip(),
        maxsplit=1,
        flags=re.I,
    )[0]
    text = re.sub(r"^[¿?¡!.,:;\-\s]+|[¿?¡!.,:;\-\s]+$", "", text)
    text = re.sub(r"\b(este|ese|this|that)\b$", "", text, flags=re.I).strip()
    return " ".join(text.split())[:120]


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9áéíóúñ']{3,}", value.lower()) if token not in {"the", "and", "for", "con", "para"}}

"""Keyword lists for grocery auto-tick and skip-AI brand detection."""

from __future__ import annotations

# Pre-tick "Include for repay" when these appear in merchant/description.
GROCERY_KEYWORDS: tuple[str, ...] = (
    "DELHAIZE",
    "ALDI",
    "AH ",
    "AHOLD",
    "COLRUYT",
    "LIDL",
    "CARREFOUR",
    "BIO-PLANET",
    "OKAY",
    "SPAR ",
    "APOTHEEK",
    "PHARMA",
    "MULTIPHARMA",
    "NEWPHARMA",
)

# Card merchants matching these are already readable; do not send to Claude.
SKIP_AI_KEYWORDS: tuple[str, ...] = (
    "DELHAIZE",
    "ALDI",
    "AH ",
    "COLRUYT",
    "LIDL",
    "CARREFOUR",
    "BOL.COM",
    "HEMA",
    "MCDONALD",
    "FRITUUR",
    "CAFE ",
    "CAFÉ ",
    "BAKKERIJ",
)


def _haystack(text: str) -> str:
    return (text or "").upper()


def matches_keywords(text: str, keywords: tuple[str, ...]) -> bool:
    hay = _haystack(text)
    return any(keyword.upper() in hay for keyword in keywords)


def is_grocery_or_pharmacy(text: str) -> bool:
    return matches_keywords(text, GROCERY_KEYWORDS)


def is_clear_brand(text: str) -> bool:
    return matches_keywords(text, SKIP_AI_KEYWORDS)

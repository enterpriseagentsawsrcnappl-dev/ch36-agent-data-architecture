"""Deterministic question parser for the lineage assistant.

The design has no model-driven agent in the core path, so the assistant uses keyword rules. This keeps
tests offline and makes the answers reproducible. No LLM adapter is included.
"""

from __future__ import annotations

import re

from app.seed import CATALOGUE


def parse_question(question: str) -> str | None:
    """Return the context field the question is about, or None when no catalogue field matches."""
    words = set(re.findall(r"[a-z_]+", question.lower().replace("-", "_")))
    best: tuple[int, str] | None = None
    for entry in CATALOGUE:
        field_words = set(entry["field"].split("_"))
        score = len(field_words & words)
        if score and (best is None or score > best[0]):
            best = (score, entry["field"])
    return best[1] if best else None

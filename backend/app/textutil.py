import re

from rapidfuzz import fuzz


def norm(s: str | None) -> str:
    """Lowercase, drop punctuation, collapse whitespace."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower())).strip()


def similarity(a: str, b: str) -> float:
    """0..1 similarity robust to word order and extra words ("Name of Client" ~ "Client Name")."""
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return max(fuzz.token_set_ratio(a, b), fuzz.token_sort_ratio(a, b) * 0.95) / 100

"""Reciprocal Rank Fusion and a light rerank. Pure functions, no I/O."""


def rrf(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank + 1)
    return scores


def rerank(query: str, hits: list[dict]) -> list[dict]:
    """Boost hits whose card name contains query words (helps exact product names)."""
    words = {w for w in query.lower().split() if len(w) > 2}
    for h in hits:
        name = h["name"].lower()
        overlap = sum(1 for w in words if w in name)
        h["score"] = h["score"] + 0.01 * overlap
    return sorted(hits, key=lambda h: h["score"], reverse=True)

"""Bayesian rating pre-ranker, preference booster, and compact LLM serializer."""

import re

from src.models.schemas import RestaurantCandidate, UserPreferences

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "and",
    "the",
    "for",
    "with",
    "good",
    "best",
    "nice",
    "food",
    "place",
    "restaurant",
    "looking",
    "want",
    "need",
}


def bayesian_weighted_rating(
    rating: float | None,
    votes: int,
    mean_rating: float = 3.5,
    min_votes: int = 50,
) -> float:
    """Compute vote-weighted Bayesian rating; unrated items score 0.0."""
    if rating is None:
        return 0.0
    safe_votes = max(0, votes)
    denom = safe_votes + max(0, min_votes)
    if denom == 0:
        return float(rating)
    return (safe_votes / denom) * float(rating) + (min_votes / denom) * float(mean_rating)


def _compute_preference_boost(candidate: RestaurantCandidate, preferences: UserPreferences) -> float:
    """Compute soft bonus points for multi-cuisine matches and additional_preferences."""
    boost = 0.0

    # Reward matching more requested cuisines when user specifies multiple.
    if preferences.cuisine and len(preferences.cuisine) > 1:
        candidate_cuisines = " ".join(c.lower() for c in candidate.cuisines)
        matches = sum(1 for req in preferences.cuisine if req.strip().lower() in candidate_cuisines)
        boost += 0.15 * matches

    if not preferences.additional_preferences:
        return boost

    pref_text = preferences.additional_preferences.lower()
    rest_text = " ".join(candidate.rest_types + candidate.service_types).lower()

    if any(kw in pref_text for kw in ("quick", "fast", "delivery", "takeaway")):
        if candidate.has_online_order:
            boost += 0.25
        if any(tag in rest_text for tag in ("quick bites", "delivery", "takeaway")):
            boost += 0.35

    if any(kw in pref_text for kw in ("family", "dinner", "dine", "reservation", "book", "kids", "group")):
        if candidate.has_table_booking:
            boost += 0.25
        if any(tag in rest_text for tag in ("casual dining", "fine dining", "family")):
            boost += 0.35

    if any(kw in pref_text for kw in ("cafe", "coffee", "work", "hangout")):
        if any(tag in rest_text for tag in ("cafe", "bakery")):
            boost += 0.3

    if "buffet" in pref_text and "buffet" in rest_text:
        boost += 0.35

    # General meaningful keyword overlap against dishes, types, and review highlights.
    pref_tokens = {
        tok
        for tok in _WORD_RE.findall(pref_text)
        if len(tok) >= 4 and tok not in _STOPWORDS
    }
    if pref_tokens:
        haystack = " ".join(
            candidate.popular_dishes + candidate.review_highlights + candidate.rest_types
        ).lower()
        overlap = sum(1 for tok in pref_tokens if tok in haystack)
        boost += min(0.4, 0.1 * overlap)

    return boost


def score_candidate(
    candidate: RestaurantCandidate,
    preferences: UserPreferences,
    *,
    mean_rating: float = 3.5,
    min_votes: int = 50,
) -> float:
    """Combine Bayesian weighted rating with soft preference boosts."""
    base = bayesian_weighted_rating(
        candidate.rating,
        candidate.votes,
        mean_rating=mean_rating,
        min_votes=min_votes,
    )
    return base + _compute_preference_boost(candidate, preferences)


def pre_rank_candidates(
    candidates: list[RestaurantCandidate],
    preferences: UserPreferences,
    *,
    mean_rating: float = 3.5,
    min_votes: int = 50,
    max_candidates: int = 20,
) -> list[RestaurantCandidate]:
    """Sort candidates by composite score and cap to max_candidates for LLM context."""
    ranked = sorted(
        candidates,
        key=lambda c: (
            score_candidate(c, preferences, mean_rating=mean_rating, min_votes=min_votes),
            c.votes,
            c.restaurant_id,
        ),
        reverse=True,
    )
    return ranked[:max_candidates]


def serialize_candidates_for_llm(candidates: list[RestaurantCandidate]) -> list[dict[str, object]]:
    """Serialize pre-ranked candidates into compact JSON dictionaries."""
    return [candidate.to_llm_dict() for candidate in candidates]

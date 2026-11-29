"""Structured DuckDB filtering and progressive constraint relaxation."""

import difflib
import re
from dataclasses import dataclass, field
from typing import Any

from src.config.settings import Settings
from src.ingestion.store import RestaurantStore
from src.models.schemas import BudgetTier, RestaurantCandidate, UserPreferences

_ADJACENT_TIERS: dict[BudgetTier, list[str]] = {
    BudgetTier.LOW: ["low", "medium"],
    BudgetTier.MEDIUM: ["low", "medium", "high"],
    BudgetTier.HIGH: ["medium", "high"],
}


@dataclass(frozen=True)
class FilterResult:
    """Result of structured filtering including any applied constraint relaxations."""

    candidates: list[RestaurantCandidate]
    relaxed_constraints: list[str] = field(default_factory=list)
    total_matched: int = 0


class FilterEngine:
    """Queries the cleaned restaurant store with progressive relaxation on sparse matches."""

    def __init__(self, store: RestaurantStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    def _resolve_location_term(self, raw_location: str) -> str:
        """Normalize location and apply high-confidence fuzzy matching for typos."""
        cleaned = raw_location.strip()
        if self._location_has_any_rows(cleaned):
            return cleaned

        metadata = self.store.get_metadata()
        if not metadata.locations:
            return cleaned

        lower_map = {loc.lower(): loc for loc in metadata.locations}
        matches = difflib.get_close_matches(cleaned.lower(), list(lower_map.keys()), n=1, cutoff=0.78)
        if matches:
            return lower_map[matches[0]]
        return cleaned

    def _location_has_any_rows(self, location_term: str) -> bool:
        pattern = f"%{location_term.lower()}%"
        rows = self.store.query_candidates(
            "(LOWER(location) LIKE ? OR LOWER(city_area) LIKE ? OR LOWER(address) LIKE ?) LIMIT 1",
            [pattern, pattern, pattern],
        )
        return len(rows) > 0

    def _broaden_location_term(self, location_term: str) -> str | None:
        """Extract the primary locality hub (e.g., 'Koramangala 5th Block' -> 'Koramangala')."""
        tokens = [tok for tok in re.split(r"[\s,]+", location_term.strip()) if tok]
        if len(tokens) > 1 and len(tokens[0]) >= 3:
            return tokens[0]
        return None

    def _build_and_run_query(
        self,
        preferences: UserPreferences,
        *,
        location_term: str | None,
        allowed_tiers: list[str] | None,
        min_rating: float,
    ) -> list[RestaurantCandidate]:
        clauses: list[str] = []
        params: list[Any] = []

        if location_term:
            pattern = f"%{location_term.lower()}%"
            clauses.append("(LOWER(location) LIKE ? OR LOWER(city_area) LIKE ? OR LOWER(address) LIKE ?)")
            params.extend([pattern, pattern, pattern])

        if allowed_tiers:
            placeholders = ", ".join("?" for _ in allowed_tiers)
            clauses.append(f"budget_tier IN ({placeholders})")
            params.extend(allowed_tiers)

        if preferences.cuisine:
            cuisine_clauses: list[str] = []
            for cuisine in preferences.cuisine:
                token = re.escape(cuisine.strip().lower())
                word_regex = rf"(^|\W){token}(\W|$)"
                cuisine_clauses.append(
                    "EXISTS (SELECT 1 FROM UNNEST(cuisines) AS t(c) "
                    "WHERE LOWER(t.c) = ? OR regexp_matches(LOWER(t.c), ?))"
                )
                params.extend([cuisine.strip().lower(), word_regex])
            clauses.append("(" + " OR ".join(cuisine_clauses) + ")")

        if min_rating > 0.0:
            clauses.append("rating IS NOT NULL AND rating >= ?")
            params.append(min_rating)

        where_sql = " AND ".join(clauses) if clauses else "TRUE"
        return self.store.query_candidates(where_sql, params)

    def filter_candidates(self, preferences: UserPreferences) -> FilterResult:
        """Run strict filters first, progressively relaxing secondary constraints if sparse."""
        if not self.store.is_ready():
            return FilterResult(candidates=[], relaxed_constraints=[], total_matched=0)

        resolved_location = (
            self._resolve_location_term(preferences.location) if preferences.location else None
        )
        if resolved_location and not self._location_has_any_rows(resolved_location):
            return FilterResult(candidates=[], relaxed_constraints=[], total_matched=0)

        strict_tiers = [preferences.budget.value] if preferences.budget else None
        strict_rating = preferences.min_rating

        best_candidates = self._build_and_run_query(
            preferences,
            location_term=resolved_location,
            allowed_tiers=strict_tiers,
            min_rating=strict_rating,
        )
        if len(best_candidates) >= preferences.top_k:
            return FilterResult(
                candidates=best_candidates,
                relaxed_constraints=[],
                total_matched=len(best_candidates),
            )

        relaxed: list[str] = []
        active_tiers = strict_tiers
        active_rating = strict_rating
        active_location = resolved_location

        # Step 1: Relax budget tier to adjacent bands.
        widened_tiers = _ADJACENT_TIERS[preferences.budget] if preferences.budget is not None else None
        if widened_tiers is not None:
            step1 = self._build_and_run_query(
                preferences,
                location_term=active_location,
                allowed_tiers=widened_tiers,
                min_rating=active_rating,
            )
            if len(step1) > len(best_candidates):
                best_candidates = step1
                active_tiers = widened_tiers
                relaxed = ["budget"]
            if len(best_candidates) >= preferences.top_k:
                return FilterResult(
                    candidates=best_candidates,
                    relaxed_constraints=relaxed,
                    total_matched=len(best_candidates),
                )

        # Step 2: Lower minimum rating by 0.3 (floor 3.0), trying minimal then cumulative tiers.
        if preferences.min_rating > 3.0:
            lowered_rating = round(max(3.0, preferences.min_rating - 0.3), 2)
            tier_attempts: list[tuple[list[str] | None, list[str]]] = [
                (active_tiers, list(relaxed) + ["min_rating"])
            ]
            if widened_tiers is not None and active_tiers != widened_tiers:
                tier_attempts.append((widened_tiers, ["budget", "min_rating"]))

            for candidate_tiers, candidate_relaxed in tier_attempts:
                step2 = self._build_and_run_query(
                    preferences,
                    location_term=active_location,
                    allowed_tiers=candidate_tiers,
                    min_rating=lowered_rating,
                )
                if len(step2) > len(best_candidates):
                    best_candidates = step2
                    active_tiers = candidate_tiers
                    active_rating = lowered_rating
                    relaxed = candidate_relaxed
                if len(best_candidates) >= preferences.top_k:
                    return FilterResult(
                        candidates=best_candidates,
                        relaxed_constraints=relaxed,
                        total_matched=len(best_candidates),
                    )

        # Step 3: Broaden multi-word locality (e.g., 'Koramangala 5th Block' -> 'Koramangala').
        if active_location:
            broader = self._broaden_location_term(active_location)
            if broader and broader.lower() != active_location.lower():
                step3_tiers = widened_tiers if widened_tiers is not None else active_tiers
                step3 = self._build_and_run_query(
                    preferences,
                    location_term=broader,
                    allowed_tiers=step3_tiers,
                    min_rating=active_rating,
                )
                if len(step3) > len(best_candidates):
                    best_candidates = step3
                    if step3_tiers != strict_tiers and "budget" not in relaxed:
                        relaxed.append("budget")
                    if "location" not in relaxed:
                        relaxed.append("location")

        return FilterResult(
            candidates=best_candidates,
            relaxed_constraints=relaxed,
            total_matched=len(best_candidates),
        )

"""Unit tests for Phase 3 filtering, constraint relaxation, and Bayesian pre-ranking."""

from pathlib import Path

import pandas as pd
import pytest

from src.config.settings import Settings
from src.ingestion.store import RestaurantStore, save_dataset
from src.models.schemas import BudgetTier, RestaurantCandidate, UserPreferences
from src.retrieval.filter_engine import FilterEngine
from src.retrieval.pre_ranker import (
    bayesian_weighted_rating,
    pre_rank_candidates,
    serialize_candidates_for_llm,
)


def _build_fixture_store(tmp_path: Path) -> tuple[RestaurantStore, Settings]:
    settings = Settings(_env_file=None)
    df = pd.DataFrame(
        [
            {
                "restaurant_id": "r_1",
                "name": "Bella Italia",
                "address": "Koramangala 5th Block, Bangalore",
                "location": "Koramangala 5th Block",
                "city_area": "Koramangala",
                "cuisines": ["Italian", "Pizza"],
                "cuisines_display": "Italian, Pizza",
                "rating": 4.5,
                "votes": 1200,
                "cost_for_two": 950,
                "budget_tier": "medium",
                "rest_types": ["Casual Dining"],
                "service_types": ["Dine-out"],
                "has_online_order": True,
                "has_table_booking": True,
                "popular_dishes": ["Margherita Pizza", "Tiramisu"],
                "review_highlights": ["Great family dinner spot with quiet seating."],
            },
            {
                "restaurant_id": "r_2",
                "name": "Quick Slice",
                "address": "Koramangala 4th Block, Bangalore",
                "location": "Koramangala 4th Block",
                "city_area": "Koramangala",
                "cuisines": ["Italian", "Fast Food"],
                "cuisines_display": "Italian, Fast Food",
                "rating": 4.1,
                "votes": 400,
                "cost_for_two": 400,
                "budget_tier": "low",
                "rest_types": ["Quick Bites"],
                "service_types": ["Delivery"],
                "has_online_order": True,
                "has_table_booking": False,
                "popular_dishes": ["Garlic Bread"],
                "review_highlights": ["Super fast delivery and quick service."],
            },
            {
                "restaurant_id": "r_3",
                "name": "Spice Route",
                "address": "Indiranagar, Bangalore",
                "location": "Indiranagar",
                "city_area": "Indiranagar",
                "cuisines": ["North Indian", "Chinese"],
                "cuisines_display": "North Indian, Chinese",
                "rating": 4.6,
                "votes": 3000,
                "cost_for_two": 1500,
                "budget_tier": "high",
                "rest_types": ["Fine Dining"],
                "service_types": ["Dine-out"],
                "has_online_order": False,
                "has_table_booking": True,
                "popular_dishes": ["Butter Chicken"],
                "review_highlights": ["Upscale ambiance."],
            },
            {
                "restaurant_id": "r_4",
                "name": "Tiny New Joint",
                "address": "Koramangala 5th Block, Bangalore",
                "location": "Koramangala 5th Block",
                "city_area": "Koramangala",
                "cuisines": ["Italian"],
                "cuisines_display": "Italian",
                "rating": None,
                "votes": 0,
                "cost_for_two": None,
                "budget_tier": None,
                "rest_types": ["Cafe"],
                "service_types": ["Cafes"],
                "has_online_order": False,
                "has_table_booking": False,
                "popular_dishes": [],
                "review_highlights": [],
            },
            {
                "restaurant_id": "r_5",
                "name": "One Vote Wonder",
                "address": "Koramangala 5th Block, Bangalore",
                "location": "Koramangala 5th Block",
                "city_area": "Koramangala",
                "cuisines": ["Italian"],
                "cuisines_display": "Italian",
                "rating": 5.0,
                "votes": 1,
                "cost_for_two": 850,
                "budget_tier": "medium",
                "rest_types": ["Cafe"],
                "service_types": ["Cafes"],
                "has_online_order": False,
                "has_table_booking": False,
                "popular_dishes": [],
                "review_highlights": [],
            },
            {
                "restaurant_id": "r_6",
                "name": "Bangkok Bowl",
                "address": "BTM 2nd Stage, Bangalore",
                "location": "BTM",
                "city_area": "BTM",
                "cuisines": ["Chinese", "Thai"],
                "cuisines_display": "Chinese, Thai",
                "rating": 4.2,
                "votes": 600,
                "cost_for_two": 800,
                "budget_tier": "medium",
                "rest_types": ["Casual Dining"],
                "service_types": ["Dine-out"],
                "has_online_order": True,
                "has_table_booking": False,
                "popular_dishes": ["Pad Thai"],
                "review_highlights": [],
            },
        ]
    )
    parquet_path = tmp_path / "restaurants.parquet"
    db_path = tmp_path / "restaurants.duckdb"
    save_dataset(df, parquet_path, db_path)
    return RestaurantStore(db_path), settings


class TestFilterEngine:
    """Tests for strict filtering, typo resolution, and progressive relaxation."""

    def test_strict_filtering_excludes_null_rating_and_null_cost(self, tmp_path: Path) -> None:
        store, settings = _build_fixture_store(tmp_path)
        engine = FilterEngine(store, settings)

        prefs = UserPreferences(
            location="Koramangala 5th Block",
            budget=BudgetTier.MEDIUM,
            cuisine="Italian",
            min_rating=4.0,
            top_k=2,
        )
        result = engine.filter_candidates(prefs)
        ids = {c.restaurant_id for c in result.candidates}
        assert ids == {"r_1", "r_5"}
        assert result.relaxed_constraints == []

    def test_out_of_coverage_city_returns_empty_without_relaxation(self, tmp_path: Path) -> None:
        store, settings = _build_fixture_store(tmp_path)
        engine = FilterEngine(store, settings)

        prefs = UserPreferences(
            location="Delhi",
            budget=BudgetTier.MEDIUM,
            cuisine="North Indian",
            min_rating=3.5,
            top_k=5,
        )
        result = engine.filter_candidates(prefs)
        assert result.candidates == []
        assert result.relaxed_constraints == []

    def test_fuzzy_location_resolves_minor_typo(self, tmp_path: Path) -> None:
        store, settings = _build_fixture_store(tmp_path)
        engine = FilterEngine(store, settings)

        prefs = UserPreferences(location="Indranagar", top_k=1)
        result = engine.filter_candidates(prefs)
        assert len(result.candidates) == 1
        assert result.candidates[0].restaurant_id == "r_3"

    def test_progressive_relaxation_widens_budget_and_location(self, tmp_path: Path) -> None:
        store, settings = _build_fixture_store(tmp_path)
        engine = FilterEngine(store, settings)

        # Strict: Koramangala 5th Block + low budget + Italian has 0 matches;
        # relaxing budget -> r_1 & r_5 (medium), broadening location -> r_2 (Koramangala 4th Block, low).
        prefs = UserPreferences(
            location="Koramangala 5th Block",
            budget=BudgetTier.LOW,
            cuisine="Italian",
            min_rating=4.0,
            top_k=3,
        )
        result = engine.filter_candidates(prefs)
        ids = {c.restaurant_id for c in result.candidates}
        assert {"r_1", "r_2", "r_5"}.issubset(ids)
        assert "budget" in result.relaxed_constraints
        assert "location" in result.relaxed_constraints

    def test_cuisine_word_boundary_prevents_ice_matching_spice(self, tmp_path: Path) -> None:
        store, settings = _build_fixture_store(tmp_path)
        engine = FilterEngine(store, settings)

        # Should match Indian word boundary ("North Indian")
        indian = engine.filter_candidates(UserPreferences(cuisine="Indian", top_k=5))
        assert {c.restaurant_id for c in indian.candidates} == {"r_3"}

        # "Ice" must NOT match "Spice" or anything unrelated
        ice = engine.filter_candidates(UserPreferences(cuisine="Ice", top_k=5))
        assert ice.candidates == []

    def test_unrated_included_only_when_min_rating_is_zero(self, tmp_path: Path) -> None:
        store, settings = _build_fixture_store(tmp_path)
        engine = FilterEngine(store, settings)

        res = engine.filter_candidates(UserPreferences(location="Koramangala 5th Block", min_rating=0.0, top_k=5))
        assert "r_4" in {c.restaurant_id for c in res.candidates}


class TestPreRanker:
    """Tests for Bayesian rating, preference boosts, and candidate cap."""

    def test_bayesian_weighted_rating_penalizes_low_votes(self) -> None:
        one_vote = bayesian_weighted_rating(5.0, 1, mean_rating=3.5, min_votes=50)
        established = bayesian_weighted_rating(4.5, 1200, mean_rating=3.5, min_votes=50)
        assert established > one_vote
        assert bayesian_weighted_rating(None, 100) == 0.0

    def test_pre_ranker_boosts_preferences_and_caps_results(self, tmp_path: Path) -> None:
        store, settings = _build_fixture_store(tmp_path)
        engine = FilterEngine(store, settings)
        all_candidates = store.query_candidates()

        prefs = UserPreferences(
            cuisine=["Chinese", "Thai"],
            additional_preferences="quick service online delivery",
        )
        filtered = engine.filter_candidates(prefs).candidates
        ranked_filtered = pre_rank_candidates(
            filtered,
            prefs,
            mean_rating=3.8,
            min_votes=50,
            max_candidates=4,
        )
        # Bangkok Bowl (r_6) matches both Chinese and Thai plus online_order
        assert ranked_filtered[0].restaurant_id in {"r_3", "r_6"}
        assert {c.restaurant_id for c in ranked_filtered} == {"r_3", "r_6"}

        # Verify cap and unrated placement across all candidates
        capped = pre_rank_candidates(
            all_candidates,
            UserPreferences(),
            mean_rating=3.8,
            min_votes=50,
            max_candidates=4,
        )
        assert len(capped) == 4
        assert "r_4" not in {c.restaurant_id for c in capped}

        serialized = serialize_candidates_for_llm(capped)
        assert len(serialized) == 4
        assert set(serialized[0].keys()) >= {"id", "name", "location", "cuisines", "rating", "cost_for_two"}

    def test_quick_service_vs_family_friendly_preference_ordering(self) -> None:
        quick = RestaurantCandidate(
            restaurant_id="q1",
            name="Fast Bite",
            rating=4.3,
            votes=500,
            rest_types=["Quick Bites"],
            service_types=["Delivery"],
            has_online_order=True,
            has_table_booking=False,
        )
        family = RestaurantCandidate(
            restaurant_id="f1",
            name="Family Hall",
            rating=4.3,
            votes=500,
            rest_types=["Casual Dining"],
            service_types=["Dine-out"],
            has_online_order=False,
            has_table_booking=True,
        )

        quick_ranked = pre_rank_candidates(
            [family, quick],
            UserPreferences(additional_preferences="quick service"),
        )
        assert quick_ranked[0].restaurant_id == "q1"

        family_ranked = pre_rank_candidates(
            [quick, family],
            UserPreferences(additional_preferences="family-friendly table reservation"),
        )
        assert family_ranked[0].restaurant_id == "f1"

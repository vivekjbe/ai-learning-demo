"""Unit tests for Phase 1 configuration and Pydantic schemas."""

import math

import pytest
from pydantic import ValidationError

from src.config.settings import Settings
from src.models.schemas import (
    BudgetTier,
    FilterMetadata,
    HealthResponse,
    RecommendationItem,
    RecommendationResponse,
    RestaurantCandidate,
    UserPreferences,
)


class TestSettings:
    """Tests for application Settings and threshold validation."""

    def test_defaults_and_offline_llm_credentials(self) -> None:
        settings = Settings(_env_file=None, groq_api_key=None, llm_api_key=None)
        assert settings.llm_provider == "groq"
        assert settings.llm_model == "openai/gpt-oss-120b"
        assert settings.budget_low_max == 500
        assert settings.budget_medium_max == 1200
        assert settings.max_candidates == 20
        assert settings.has_llm_credentials() is False

    def test_blank_llm_api_key_treated_as_missing(self) -> None:
        settings = Settings(_env_file=None, groq_api_key="   ", llm_api_key="   ", llm_base_url="  ")
        assert settings.groq_api_key is None
        assert settings.llm_api_key is None
        assert settings.llm_base_url is None
        assert settings.has_llm_credentials() is False

    def test_valid_llm_credentials(self) -> None:
        with_groq = Settings(_env_file=None, groq_api_key="gsk-test-123")
        assert with_groq.has_llm_credentials() is True
        assert with_groq.resolve_llm_api_key() == "gsk-test-123"

        with_override = Settings(_env_file=None, groq_api_key="gsk-test", llm_api_key="sk-override")
        assert with_override.resolve_llm_api_key() == "sk-override"

    @pytest.mark.parametrize(
        ("low_max", "medium_max"),
        [(500, 500), (1200, 500)],
    )
    def test_invalid_budget_thresholds_raise_error(self, low_max: int, medium_max: int) -> None:
        with pytest.raises(ValidationError):
            Settings(_env_file=None, budget_low_max=low_max, budget_medium_max=medium_max)

    @pytest.mark.parametrize(
        ("cost", "expected"),
        [
            (None, None),
            (0, None),
            (300, "low"),
            (500, "low"),
            (501, "medium"),
            (1200, "medium"),
            (1201, "high"),
        ],
    )
    def test_classify_budget_tier(self, cost: int | None, expected: str | None) -> None:
        settings = Settings(_env_file=None)
        assert settings.classify_budget_tier(cost) == expected

    def test_cors_origins_and_blank_regex_normalization(self) -> None:
        settings = Settings(
            _env_file=None,
            cors_origins=" https://app.vercel.app , , http://localhost:5173 ",
            cors_origin_regex="   ",
        )
        assert settings.get_cors_origins() == ["https://app.vercel.app", "http://localhost:5173"]
        assert settings.cors_origin_regex is None


class TestUserPreferences:
    """Tests for UserPreferences normalization and edge-case validation."""

    def test_defaults(self) -> None:
        prefs = UserPreferences()
        assert prefs.location is None
        assert prefs.budget is None
        assert prefs.cuisine is None
        assert prefs.min_rating == 0.0
        assert prefs.additional_preferences is None
        assert prefs.top_k == 5

    def test_whitespace_strings_coerced_to_none(self) -> None:
        prefs = UserPreferences(
            location="   ",
            budget="  ",
            cuisine=" , ",
            additional_preferences="\n\t ",
        )
        assert prefs.location is None
        assert prefs.budget is None
        assert prefs.cuisine is None
        assert prefs.additional_preferences is None

    def test_budget_case_normalization_and_invalid_values(self) -> None:
        prefs = UserPreferences(budget="MEDIUM")
        assert prefs.budget == BudgetTier.MEDIUM

        for invalid in ("cheap", "$$"):
            with pytest.raises(ValidationError):
                UserPreferences(budget=invalid)

    @pytest.mark.parametrize("bad_rating", [-0.1, 5.1, math.nan, math.inf, "4+"])
    def test_invalid_min_rating_rejected(self, bad_rating: object) -> None:
        with pytest.raises(ValidationError):
            UserPreferences(min_rating=bad_rating)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_top_k", [0, -2, 11, 500])
    def test_invalid_top_k_rejected(self, bad_top_k: int) -> None:
        with pytest.raises(ValidationError):
            UserPreferences(top_k=bad_top_k)

    def test_cuisine_string_and_list_normalization(self) -> None:
        from_str = UserPreferences(cuisine=" Italian , Chinese , ")
        assert from_str.cuisine == ["Italian", "Chinese"]

        from_list = UserPreferences(cuisine=[" North Indian ", "", "Cafe"])
        assert from_list.cuisine == ["North Indian", "Cafe"]


class TestDomainAndResponseSchemas:
    """Tests for candidate serialization and API response models."""

    def test_candidate_to_llm_dict_caps_lists(self) -> None:
        candidate = RestaurantCandidate(
            restaurant_id="r_101",
            name="Truffles",
            location="Koramangala",
            cuisines=["American", "Cafe"],
            rating=4.7,
            votes=14000,
            cost_for_two=900,
            budget_tier=BudgetTier.MEDIUM,
            rest_types=["Cafe", "Casual Dining"],
            has_online_order=True,
            has_table_booking=False,
            popular_dishes=["D1", "D2", "D3", "D4", "D5", "D6"],
            review_highlights=["R1", "R2", "R3"],
        )
        payload = candidate.to_llm_dict()
        assert payload["id"] == "r_101"
        assert len(payload["popular_dishes"]) == 5  # type: ignore[arg-type]
        assert len(payload["review_highlights"]) == 2  # type: ignore[arg-type]

    def test_response_contracts(self) -> None:
        item = RecommendationItem(
            rank=1,
            restaurant_id="r_101",
            restaurant_name="Truffles",
            location="Koramangala",
            cuisine="American, Cafe",
            rating=4.7,
            votes=14000,
            estimated_cost="₹900 for two (medium)",
            cost_for_two=900,
            budget_tier=BudgetTier.MEDIUM,
            explanation="Highly rated cafe matching your medium budget in Koramangala.",
        )
        response = RecommendationResponse(
            summary="Top pick in Koramangala.",
            total_candidates_matched=12,
            recommendations=[item],
        )
        assert response.recommendations[0].restaurant_name == "Truffles"
        assert HealthResponse(status="ok", dataset_ready=True, total_restaurants=100).dataset_ready
        assert FilterMetadata(total_restaurants=100).budget_tiers == [
            BudgetTier.LOW,
            BudgetTier.MEDIUM,
            BudgetTier.HIGH,
        ]

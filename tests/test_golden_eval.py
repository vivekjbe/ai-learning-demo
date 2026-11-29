"""Unit tests for Phase 7 secret redaction, golden-query invariants, and eval runner."""

import json
import logging
from pathlib import Path

import pandas as pd

from src.config.logging import SecretRedactingFilter, redact_secrets
from src.config.settings import Settings
from src.eval.golden import GOLDEN_QUERIES, GoldenQueryCase, evaluate_invariants, run_evaluation
from src.ingestion.store import RestaurantStore, save_dataset
from src.llm.client import BaseLLMClient, LLMCallResult
from src.models.schemas import (
    BudgetTier,
    RecommendationItem,
    RecommendationResponse,
    RestaurantCandidate,
    UserPreferences,
)


class _EchoTopStubLLM(BaseLLMClient):
    """Stub LLM client returning the first candidate IDs from the user prompt."""

    def generate_structured(self, system_prompt: str, user_prompt: str) -> LLMCallResult:
        payload_start = user_prompt.find("{")
        data = json.loads(user_prompt[payload_start:])
        candidates = data["candidates"]
        top_k = data["user_preferences"]["top_k"]
        recs = [
            {
                "restaurant_id": cand["id"],
                "rank": idx,
                "explanation": f"{cand['name']} matches your preferences in {cand['location']}.",
            }
            for idx, cand in enumerate(candidates[:top_k], start=1)
        ]
        return LLMCallResult(
            content=json.dumps({"summary": "Top grounded matches.", "recommendations": recs}),
            latency_ms=15.0,
            prompt_tokens=250,
            completion_tokens=70,
            total_tokens=320,
        )


def _build_golden_fixture_store(tmp_path: Path) -> tuple[RestaurantStore, Settings]:
    df = pd.DataFrame(
        [
            {
                "restaurant_id": "r_gq1",
                "name": "Bella Italia",
                "address": "Koramangala 5th Block, Bangalore",
                "location": "Koramangala",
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
                "popular_dishes": ["Margherita Pizza"],
                "review_highlights": ["Family-friendly."],
            },
            {
                "restaurant_id": "r_gq2",
                "name": "Dosa Express",
                "address": "Indiranagar, Bangalore",
                "location": "Indiranagar",
                "city_area": "Indiranagar",
                "cuisines": ["South Indian"],
                "cuisines_display": "South Indian",
                "rating": 4.2,
                "votes": 800,
                "cost_for_two": 350,
                "budget_tier": "low",
                "rest_types": ["Quick Bites"],
                "service_types": ["Delivery"],
                "has_online_order": True,
                "has_table_booking": False,
                "popular_dishes": ["Masala Dosa"],
                "review_highlights": ["Quick service."],
            },
            {
                "restaurant_id": "r_gq3",
                "name": "Royal Spice",
                "address": "MG Road, Bangalore",
                "location": "MG Road",
                "city_area": "MG Road",
                "cuisines": ["North Indian"],
                "cuisines_display": "North Indian",
                "rating": 4.4,
                "votes": 1500,
                "cost_for_two": 1800,
                "budget_tier": "high",
                "rest_types": ["Fine Dining"],
                "service_types": ["Dine-out"],
                "has_online_order": False,
                "has_table_booking": True,
                "popular_dishes": ["Dal Makhani"],
                "review_highlights": ["Fine dining."],
            },
            {
                "restaurant_id": "r_gq4",
                "name": "Wok Thai",
                "address": "BTM 2nd Stage, Bangalore",
                "location": "BTM",
                "city_area": "BTM",
                "cuisines": ["Chinese", "Thai"],
                "cuisines_display": "Chinese, Thai",
                "rating": 4.1,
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
            {
                "restaurant_id": "r_gq5",
                "name": "Zen Sushi",
                "address": "Jayanagar, Bangalore",
                "location": "Jayanagar",
                "city_area": "Jayanagar",
                "cuisines": ["Japanese"],
                "cuisines_display": "Japanese",
                "rating": 4.5,
                "votes": 300,
                "cost_for_two": 1100,
                "budget_tier": "medium",
                "rest_types": ["Casual Dining"],
                "service_types": ["Dine-out"],
                "has_online_order": False,
                "has_table_booking": True,
                "popular_dishes": ["Salmon Roll"],
                "review_highlights": [],
            },
            {
                "restaurant_id": "r_gq8",
                "name": "Third Wave Coffee",
                "address": "Koramangala 4th Block, Bangalore",
                "location": "Koramangala",
                "city_area": "Koramangala",
                "cuisines": ["Cafe"],
                "cuisines_display": "Cafe",
                "rating": 4.4,
                "votes": 900,
                "cost_for_two": 750,
                "budget_tier": "medium",
                "rest_types": ["Cafe"],
                "service_types": ["Cafes"],
                "has_online_order": True,
                "has_table_booking": False,
                "popular_dishes": ["Latte"],
                "review_highlights": [],
            },
        ]
    )
    parquet_path = tmp_path / "restaurants.parquet"
    db_path = tmp_path / "restaurants.duckdb"
    save_dataset(df, parquet_path, db_path)
    return RestaurantStore(db_path), Settings(_env_file=None)


class TestLoggingRedaction:
    """Tests for API key and Bearer token redaction in logs."""

    def test_redact_secrets_masks_tokens_and_explicit_keys(self) -> None:
        raw = "Auth failed with Bearer gsk_supersecretkey12345 and custom=my_secret_value_99"
        masked = redact_secrets(raw, extra_secrets=("my_secret_value_99",))
        assert "gsk_supersecretkey12345" not in masked
        assert "my_secret_value_99" not in masked
        assert "[REDACTED]" in masked

    def test_secret_redacting_filter_scrubs_log_record(self) -> None:
        redactor = SecretRedactingFilter(secrets=("my_groq_key_xyz",))
        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Request failed using key=%s",
            args=("my_groq_key_xyz",),
            exc_info=None,
        )
        assert redactor.filter(record) is True
        assert "my_groq_key_xyz" not in record.getMessage()
        assert "[REDACTED]" in record.getMessage()


class TestGoldenEvaluation:
    """Tests for golden-query invariant checking and runner execution."""

    def test_invariant_checker_catches_ungrounded_and_injected_items(self) -> None:
        case = GoldenQueryCase(
            case_id="GQ-TEST",
            description="Test case",
            preferences=UserPreferences(location="Koramangala", budget=BudgetTier.MEDIUM, top_k=2),
            forbidden_names=("Fake Palace",),
        )
        candidates = [
            RestaurantCandidate(
                restaurant_id="r_1",
                name="Real Spot",
                location="Koramangala",
                cuisines=["Cafe"],
                rating=4.2,
                cost_for_two=800,
                budget_tier=BudgetTier.MEDIUM,
            )
        ]
        bad_response = RecommendationResponse(
            recommendations=[
                RecommendationItem(
                    rank=1,
                    restaurant_id="r_fake",
                    restaurant_name="Fake Palace",
                    location="Koramangala",
                    cuisine="Cafe",
                    rating=5.0,
                    estimated_cost="₹100",
                    explanation="Injected.",
                )
            ]
        )
        violations = evaluate_invariants(case, candidates, bad_response)
        assert any("Ungrounded restaurant_id" in v for v in violations)
        assert any("Forbidden injected name" in v for v in violations)

    def test_run_evaluation_passes_all_8_golden_queries(self, tmp_path: Path) -> None:
        store, settings = _build_golden_fixture_store(tmp_path)
        report = run_evaluation(store, settings, _EchoTopStubLLM(), cases=GOLDEN_QUERIES)

        assert report["total_cases"] == 8
        assert report["passed_cases"] == 8
        assert report["failed_cases"] == 0
        assert report["fallback_count"] == 0

        by_id = {c["case_id"]: c for c in report["cases"]}
        assert by_id["GQ-06"]["returned"] == 0
        assert by_id["GQ-07"]["returned"] == 0
        assert "min_rating" in by_id["GQ-05"]["relaxed_constraints"]

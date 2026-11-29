"""Unit tests for Phase 4 LLM prompt builder, grounding engine, and fallback behavior."""

import json

from src.config.settings import Settings
from src.llm.client import (
    GROQ_BASE_URL,
    BaseLLMClient,
    GroqLLMClient,
    LLMCallResult,
    LLMClientError,
    OpenAICompatibleLLMClient,
    build_llm_client,
)
from src.llm.engine import RecommendationEngine, format_estimated_cost
from src.llm.prompt_builder import SYSTEM_PROMPT, build_user_prompt, sanitize_untrusted_text
from src.models.schemas import BudgetTier, RestaurantCandidate, UserPreferences


class _StubLLMClient(BaseLLMClient):
    """Deterministic stub client returning pre-configured responses or raising errors."""

    def __init__(self, content: str | Exception) -> None:
        self._content = content
        self.calls: int = 0
        self.last_user_prompt: str = ""

    def generate_structured(self, system_prompt: str, user_prompt: str) -> LLMCallResult:
        self.calls += 1
        self.last_user_prompt = user_prompt
        if isinstance(self._content, Exception):
            raise self._content
        return LLMCallResult(
            content=self._content,
            latency_ms=42.5,
            prompt_tokens=300,
            completion_tokens=120,
            total_tokens=420,
        )


def _sample_candidates() -> list[RestaurantCandidate]:
    return [
        RestaurantCandidate(
            restaurant_id="r_1",
            name="Bella Italia",
            location="Koramangala 5th Block",
            cuisines=["Italian", "Pizza"],
            cuisines_display="Italian, Pizza",
            rating=4.5,
            votes=1200,
            cost_for_two=950,
            budget_tier=BudgetTier.MEDIUM,
            rest_types=["Casual Dining"],
            has_table_booking=True,
            popular_dishes=["Margherita Pizza", "Tiramisu"],
            review_highlights=["Great family spot."],
        ),
        RestaurantCandidate(
            restaurant_id="r_2",
            name="Cafe Mocha",
            location="Koramangala 4th Block",
            cuisines=["Cafe", "Italian"],
            cuisines_display="Cafe, Italian",
            rating=None,
            votes=0,
            cost_for_two=None,
            budget_tier=None,
            rest_types=["Cafe"],
            has_online_order=True,
        ),
        RestaurantCandidate(
            restaurant_id="r_3",
            name="Pasta Street",
            location="Koramangala 6th Block",
            cuisines=["Italian"],
            cuisines_display="Italian",
            rating=4.3,
            votes=800,
            cost_for_two=1100,
            budget_tier=BudgetTier.MEDIUM,
            rest_types=["Casual Dining"],
            has_table_booking=True,
        ),
    ]


class TestPromptBuilderAndClientFactory:
    """Tests for prompt sanitization, token sizing, and client factory."""

    def test_sanitize_untrusted_text_strips_control_chars_and_truncates(self) -> None:
        dirty = "family\x00friendly\n\tquiet " + ("x" * 350)
        cleaned = sanitize_untrusted_text(dirty, max_length=100)
        assert cleaned is not None
        assert "\x00" not in cleaned
        assert "\n" not in cleaned
        assert len(cleaned) <= 100
        assert cleaned.endswith("...")

    def test_build_user_prompt_bounded_for_20_candidates(self) -> None:
        base = _sample_candidates()[0]
        twenty = [
            base.model_copy(
                update={
                    "restaurant_id": f"r_{i}",
                    "popular_dishes": [f"Dish {j}" for j in range(10)],
                    "review_highlights": [f"Review {j}" for j in range(5)],
                }
            )
            for i in range(20)
        ]
        prompt = build_user_prompt(
            UserPreferences(location="Koramangala", additional_preferences="family-friendly"),
            twenty,
            relaxed_constraints=["budget"],
        )
        # Compact payload for 20 candidates should remain well under ~12k chars (~3k tokens)
        assert len(SYSTEM_PROMPT) + len(prompt) < 12000
        assert "relaxed_constraints" in prompt

    def test_build_llm_client_returns_none_without_credentials(self) -> None:
        settings = Settings(_env_file=None, groq_api_key=None, llm_api_key=None, llm_base_url=None)
        assert build_llm_client(settings) is None

        groq_settings = Settings(_env_file=None, groq_api_key="gsk-test-123")
        groq_client = build_llm_client(groq_settings)
        assert isinstance(groq_client, GroqLLMClient)
        assert groq_client.model == "openai/gpt-oss-120b"
        assert str(groq_client._client.base_url).rstrip("/") == GROQ_BASE_URL

        openai_settings = Settings(
            _env_file=None,
            llm_provider="openai",
            llm_model="gpt-4o-mini",
            llm_api_key="sk-test",
        )
        openai_client = build_llm_client(openai_settings)
        assert isinstance(openai_client, OpenAICompatibleLLMClient)
        assert not isinstance(openai_client, GroqLLMClient)


class TestRecommendationEngine:
    """Tests for grounding, hydration, deduplication, and fallback behavior."""

    def test_happy_path_ranking_and_canonical_hydration(self) -> None:
        payload = json.dumps(
            {
                "summary": "Pasta Street and Bella Italia both offer cozy Italian dining.",
                "recommendations": [
                    {
                        "restaurant_id": "r_3",
                        "rank": 1,
                        "explanation": "Top pick for Italian in Koramangala 6th Block.",
                    },
                    {
                        "restaurant_id": "r_2",
                        "rank": 2,
                        "explanation": "Casual cafe option with online ordering.",
                    },
                ],
            }
        )
        client = _StubLLMClient(payload)
        engine = RecommendationEngine(client)
        prefs = UserPreferences(location="Koramangala", top_k=2)

        response, telemetry = engine.recommend_with_telemetry(
            prefs, _sample_candidates(), relaxed_constraints=[], total_matched=3
        )
        assert response.used_fallback is False
        assert telemetry.llm_called is True
        assert telemetry.total_tokens == 420
        assert [item.restaurant_id for item in response.recommendations] == ["r_3", "r_2"]
        assert response.recommendations[0].restaurant_name == "Pasta Street"
        assert response.recommendations[0].estimated_cost == "₹1100 for two (medium)"
        assert response.recommendations[1].estimated_cost == "Cost N/A"
        assert response.recommendations[1].rating is None

    def test_strips_hallucinated_and_duplicate_ids_and_backfills(self) -> None:
        # Includes markdown fences, one fake ID, and one duplicate ID.
        fenced_payload = """```json
        {
          "summary": "Selected options.",
          "recommendations": [
            {"restaurant_id": "r_fake_999", "rank": 1, "explanation": "Invented."},
            {"restaurant_id": "r_1", "rank": 2, "explanation": "Great family dinner spot."},
            {"restaurant_id": "r_1", "rank": 3, "explanation": "Duplicate entry."}
          ]
        }
        ```"""
        engine = RecommendationEngine(_StubLLMClient(fenced_payload))
        prefs = UserPreferences(location="Koramangala", top_k=2)

        response = engine.recommend(prefs, _sample_candidates())
        ids = [item.restaurant_id for item in response.recommendations]
        assert "r_fake_999" not in ids
        assert len(ids) == 2
        assert ids[0] == "r_1"
        assert ids[1] == "r_2"  # Backfilled deterministically
        assert [item.rank for item in response.recommendations] == [1, 2]
        assert response.used_fallback is False

    def test_empty_candidates_short_circuits_without_calling_llm(self) -> None:
        client = _StubLLMClient("{}")
        engine = RecommendationEngine(client)

        response, telemetry = engine.recommend_with_telemetry(
            UserPreferences(location="Delhi"),
            [],
        )
        assert client.calls == 0
        assert telemetry.llm_called is False
        assert response.recommendations == []
        assert response.message is not None
        assert "Delhi" in response.message

    def test_llm_error_and_malformed_json_trigger_deterministic_fallback(self) -> None:
        prefs = UserPreferences(location="Koramangala", additional_preferences="family-friendly", top_k=2)

        # Case 1: LLMClientError (timeout/5xx)
        err_engine = RecommendationEngine(_StubLLMClient(LLMClientError("Timeout")))
        err_resp, err_tel = err_engine.recommend_with_telemetry(prefs, _sample_candidates())
        assert err_resp.used_fallback is True
        assert err_tel.used_fallback is True
        assert [item.restaurant_id for item in err_resp.recommendations] == ["r_1", "r_2"]

        # Case 2: Malformed JSON
        bad_json_engine = RecommendationEngine(_StubLLMClient("not valid json at all"))
        bad_resp = bad_json_engine.recommend(prefs, _sample_candidates())
        assert bad_resp.used_fallback is True
        assert len(bad_resp.recommendations) == 2

        # Case 3: LLM returns only unknown IDs -> full fallback
        all_fake = json.dumps(
            {
                "summary": "Fake",
                "recommendations": [{"restaurant_id": "r_ghost", "rank": 1, "explanation": "Ghost"}],
            }
        )
        fake_engine = RecommendationEngine(_StubLLMClient(all_fake))
        fake_resp = fake_engine.recommend(prefs, _sample_candidates())
        assert fake_resp.used_fallback is True
        assert "r_ghost" not in {item.restaurant_id for item in fake_resp.recommendations}

    def test_offline_no_client_uses_deterministic_fallback(self) -> None:
        engine = RecommendationEngine(llm_client=None)
        response, telemetry = engine.recommend_with_telemetry(
            UserPreferences(top_k=2),
            _sample_candidates(),
        )
        assert telemetry.llm_called is False
        assert response.used_fallback is True
        assert len(response.recommendations) == 2
        assert format_estimated_cost(None, None) == "Cost N/A"

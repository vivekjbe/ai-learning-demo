"""Integration tests for Phase 5 FastAPI endpoints, caching, and error handling."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pandas as pd

from src.api.app import TTLCache, create_app
from src.config.settings import Settings
from src.ingestion.store import save_dataset
from src.llm.client import BaseLLMClient, LLMCallResult, LLMClientError
from src.models.schemas import UserPreferences


class _RecordingLLMClient(BaseLLMClient):
    """Stub LLM client that can simulate failures then recovery."""

    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = list(responses)
        self.calls: int = 0

    def generate_structured(self, system_prompt: str, user_prompt: str) -> LLMCallResult:
        self.calls += 1
        outcome = self._responses.pop(0) if len(self._responses) > 1 else self._responses[0]
        if isinstance(outcome, Exception):
            raise outcome
        return LLMCallResult(
            content=outcome,
            latency_ms=25.0,
            prompt_tokens=200,
            completion_tokens=80,
            total_tokens=280,
        )


def _create_test_settings(tmp_path: Path, *, with_dataset: bool = True) -> Settings:
    parquet_path = tmp_path / "restaurants.parquet"
    db_path = tmp_path / "restaurants.duckdb"
    if with_dataset:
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
                    "popular_dishes": ["Margherita Pizza"],
                    "review_highlights": ["Great family dinner spot."],
                },
                {
                    "restaurant_id": "r_2",
                    "name": "Pasta House",
                    "address": "Koramangala 4th Block, Bangalore",
                    "location": "Koramangala 4th Block",
                    "city_area": "Koramangala",
                    "cuisines": ["Italian"],
                    "cuisines_display": "Italian",
                    "rating": 4.2,
                    "votes": 500,
                    "cost_for_two": 850,
                    "budget_tier": "medium",
                    "rest_types": ["Casual Dining"],
                    "service_types": ["Dine-out"],
                    "has_online_order": True,
                    "has_table_booking": False,
                    "popular_dishes": ["Alfredo Penne"],
                    "review_highlights": ["Cozy seating."],
                },
            ]
        )
        save_dataset(df, parquet_path, db_path)

    return Settings(
        _env_file=None,
        data_processed_path=parquet_path,
        db_path=db_path,
        cache_ttl_seconds=300,
    )


class TestFastAPIEndpoints:
    """End-to-end API tests using FastAPI TestClient."""

    def test_degraded_health_and_503_when_dataset_missing(self, tmp_path: Path) -> None:
        settings = _create_test_settings(tmp_path, with_dataset=False)
        client = TestClient(create_app(settings=settings))

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "degraded", "dataset_ready": False, "total_restaurants": 0}

        meta = client.get("/metadata/filters")
        assert meta.status_code == 503

        recs = client.post("/recommendations", json={"location": "Koramangala"})
        assert recs.status_code == 503

    def test_health_metadata_and_recommendations_happy_path(self, tmp_path: Path) -> None:
        settings = _create_test_settings(tmp_path, with_dataset=True)
        llm_payload = json.dumps(
            {
                "summary": "Bella Italia is the top Italian pick in Koramangala.",
                "recommendations": [
                    {
                        "restaurant_id": "r_1",
                        "rank": 1,
                        "explanation": "4.5-rated family-friendly Italian spot in Koramangala 5th Block.",
                    },
                    {
                        "restaurant_id": "r_2",
                        "rank": 2,
                        "explanation": "Solid medium-budget Italian option in Koramangala 4th Block.",
                    },
                ],
            }
        )
        stub_llm = _RecordingLLMClient([llm_payload])
        client = TestClient(create_app(settings=settings, llm_client=stub_llm))

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "dataset_ready": True, "total_restaurants": 2}

        meta = client.get("/metadata/filters")
        assert meta.status_code == 200
        meta_body = meta.json()
        assert "Koramangala 5th Block" in meta_body["locations"]
        assert "Italian" in meta_body["cuisines"]
        assert meta_body["total_restaurants"] == 2

        resp = client.post(
            "/recommendations",
            json={
                "location": "Koramangala",
                "budget": "medium",
                "cuisine": "Italian",
                "min_rating": 4.0,
                "additional_preferences": "family-friendly",
                "top_k": 2,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["used_fallback"] is False
        assert body["total_candidates_matched"] == 2
        assert len(body["recommendations"]) == 2
        assert body["recommendations"][0]["restaurant_name"] == "Bella Italia"
        assert body["recommendations"][0]["estimated_cost"] == "₹950 for two (medium)"

        # Normalized equivalent request hits cache (no second LLM call).
        cached_resp = client.post(
            "/recommendations",
            json={
                "location": " koramangala ",
                "budget": "MEDIUM",
                "cuisine": ["italian"],
                "min_rating": 4.0,
                "additional_preferences": "Family-Friendly ",
                "top_k": 2,
            },
        )
        assert cached_resp.status_code == 200
        assert stub_llm.calls == 1

        # Different top_k must NOT collide in cache.
        top1_resp = client.post(
            "/recommendations",
            json={
                "location": "Koramangala",
                "budget": "medium",
                "cuisine": "Italian",
                "min_rating": 4.0,
                "additional_preferences": "family-friendly",
                "top_k": 1,
            },
        )
        assert top1_resp.status_code == 200
        assert len(top1_resp.json()["recommendations"]) == 1
        assert stub_llm.calls == 2

    def test_fallback_responses_are_not_cached(self, tmp_path: Path) -> None:
        settings = _create_test_settings(tmp_path, with_dataset=True)
        recovered_payload = json.dumps(
            {
                "summary": "Recovered recommendation.",
                "recommendations": [
                    {"restaurant_id": "r_1", "rank": 1, "explanation": "Recovered LLM pick."}
                ],
            }
        )
        stub_llm = _RecordingLLMClient([LLMClientError("Transient 503"), recovered_payload])
        client = TestClient(create_app(settings=settings, llm_client=stub_llm))

        first = client.post("/recommendations", json={"location": "Koramangala", "top_k": 1})
        assert first.status_code == 200
        assert first.json()["used_fallback"] is True

        second = client.post("/recommendations", json={"location": "Koramangala", "top_k": 1})
        assert second.status_code == 200
        assert second.json()["used_fallback"] is False
        assert second.json()["recommendations"][0]["explanation"] == "Recovered LLM pick."
        assert stub_llm.calls == 2

    def test_validation_error_returns_422_and_openapi_available(self, tmp_path: Path) -> None:
        settings = _create_test_settings(tmp_path, with_dataset=True)
        client = TestClient(create_app(settings=settings))

        bad_resp = client.post("/recommendations", json={"min_rating": "high"})
        assert bad_resp.status_code == 422

        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        assert "/recommendations" in openapi.json()["paths"]

    def test_cache_key_normalization(self) -> None:
        k1 = TTLCache.build_key(UserPreferences(location="Koramangala ", cuisine=["Italian", "Pizza"]))
        k2 = TTLCache.build_key(UserPreferences(location="koramangala", cuisine=["pizza", "italian"]))
        k3 = TTLCache.build_key(UserPreferences(location="koramangala", cuisine=["italian"], top_k=3))
        assert k1 == k2
        assert k1 != k3

    def test_configurable_cors_origins_and_regex(self, tmp_path: Path) -> None:
        settings = _create_test_settings(tmp_path, with_dataset=True).model_copy(
            update={
                "cors_origins": "https://prod.example.com",
                "cors_origin_regex": r"https://.*\.vercel\.app",
            }
        )
        client = TestClient(create_app(settings=settings))

        prod_resp = client.get("/health", headers={"Origin": "https://prod.example.com"})
        assert prod_resp.headers.get("access-control-allow-origin") == "https://prod.example.com"

        preview_resp = client.get("/health", headers={"Origin": "https://demo-git-main.vercel.app"})
        assert preview_resp.headers.get("access-control-allow-origin") == "https://demo-git-main.vercel.app"

        blocked_resp = client.get("/health", headers={"Origin": "https://evil.example.org"})
        assert "access-control-allow-origin" not in blocked_resp.headers

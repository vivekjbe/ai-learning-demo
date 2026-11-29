"""Unit tests for Phase 6 Streamlit UI helpers and backend error handling."""

import httpx
import pytest

from src.ui.streamlit_app import (
    build_recommendation_payload,
    escape_display_text,
    fetch_filter_metadata,
    format_rating_badge,
    request_recommendations,
)


class TestUIFormattingAndPayloads:
    """Tests for display formatting, XSS escaping, and request payload construction."""

    def test_format_rating_badge_handles_unrated_and_rated(self) -> None:
        assert format_rating_badge(None, 0) == "Unrated"
        assert format_rating_badge(4.6, 1450) == "4.6 / 5 (1,450 votes)"

    def test_escape_display_text_escapes_html_scripts(self) -> None:
        escaped = escape_display_text("<script>alert('xss')</script>")
        assert "<script>" not in escaped
        assert "&lt;script&gt;" in escaped
        assert escape_display_text(None) == ""

    def test_build_recommendation_payload_precedence_and_defaults(self) -> None:
        custom_payload = build_recommendation_payload(
            location_choice="Indiranagar",
            custom_location="  Koramangala  ",
            budget_choice="Any",
            cuisines=["Italian", "Cafe"],
            min_rating=4.0,
            additional_preferences="  family-friendly ",
            top_k=5,
        )
        assert custom_payload["location"] == "Koramangala"
        assert custom_payload["budget"] is None
        assert custom_payload["cuisine"] == ["Italian", "Cafe"]
        assert custom_payload["additional_preferences"] == "family-friendly"

        any_payload = build_recommendation_payload(
            location_choice="Any",
            custom_location="  ",
            budget_choice="medium",
            cuisines=[],
            min_rating=3.5,
            additional_preferences="",
            top_k=3,
        )
        assert any_payload["location"] is None
        assert any_payload["budget"] == "medium"
        assert any_payload["cuisine"] is None
        assert any_payload["additional_preferences"] is None
        assert any_payload["top_k"] == 3


class TestUIBackendClient:
    """Tests for HTTP calls to FastAPI metadata and recommendation endpoints."""

    def test_fetch_filter_metadata_offline_returns_actionable_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        class _OfflineClient:
            def __init__(self, *args: object, **kwargs: object) -> None:
                pass

            def __enter__(self) -> "_OfflineClient":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def get(self, url: str) -> httpx.Response:
                raise httpx.ConnectError("Connection refused")

        monkeypatch.setattr("src.ui.streamlit_app.httpx.Client", _OfflineClient)
        metadata, error = fetch_filter_metadata("http://localhost:8000")
        assert metadata is None
        assert error is not None
        assert "Cannot connect" in error

    def test_fetch_filter_metadata_success_and_503(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def _make_client(status_code: int, json_body: dict[str, object]) -> type:
            class _MockClient:
                def __init__(self, *args: object, **kwargs: object) -> None:
                    pass

                def __enter__(self) -> "_MockClient":
                    return self

                def __exit__(self, *args: object) -> None:
                    return None

                def get(self, url: str) -> httpx.Response:
                    return httpx.Response(status_code=status_code, json=json_body)

            return _MockClient

        monkeypatch.setattr(
            "src.ui.streamlit_app.httpx.Client",
            _make_client(200, {"locations": ["Koramangala"], "cuisines": ["Italian"], "total_restaurants": 1}),
        )
        meta, err = fetch_filter_metadata("http://localhost:8000")
        assert err is None
        assert meta is not None
        assert meta.locations == ["Koramangala"]

        monkeypatch.setattr(
            "src.ui.streamlit_app.httpx.Client",
            _make_client(503, {"detail": "Dataset not ready"}),
        )
        meta_err, err_msg = fetch_filter_metadata("http://localhost:8000")
        assert meta_err is None
        assert err_msg is not None
        assert "503" in err_msg

    def test_request_recommendations_success_and_timeout(self, monkeypatch: pytest.MonkeyPatch) -> None:
        class _TimeoutClient:
            def __init__(self, *args: object, **kwargs: object) -> None:
                pass

            def __enter__(self) -> "_TimeoutClient":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def post(self, url: str, json: dict[str, object]) -> httpx.Response:
                raise httpx.ReadTimeout("Timed out")

        monkeypatch.setattr("src.ui.streamlit_app.httpx.Client", _TimeoutClient)
        resp, err = request_recommendations("http://localhost:8000", {"top_k": 3})
        assert resp is None
        assert err is not None
        assert "timed out" in err.lower()

        class _OkClient:
            def __init__(self, *args: object, **kwargs: object) -> None:
                pass

            def __enter__(self) -> "_OkClient":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def post(self, url: str, json: dict[str, object]) -> httpx.Response:
                return httpx.Response(
                    status_code=200,
                    json={
                        "summary": "Great Italian spot.",
                        "relaxed_constraints": [],
                        "used_fallback": False,
                        "total_candidates_matched": 1,
                        "recommendations": [
                            {
                                "rank": 1,
                                "restaurant_id": "r_1",
                                "restaurant_name": "Bella Italia",
                                "location": "Koramangala",
                                "cuisine": "Italian",
                                "rating": 4.5,
                                "votes": 1200,
                                "estimated_cost": "₹950 for two (medium)",
                                "cost_for_two": 950,
                                "budget_tier": "medium",
                                "explanation": "Matches your Italian preference.",
                            }
                        ],
                    },
                )

        monkeypatch.setattr("src.ui.streamlit_app.httpx.Client", _OkClient)
        ok_resp, ok_err = request_recommendations("http://localhost:8000", {"top_k": 1})
        assert ok_err is None
        assert ok_resp is not None
        assert ok_resp.recommendations[0].restaurant_name == "Bella Italia"

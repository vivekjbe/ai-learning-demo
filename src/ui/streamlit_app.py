"""Streamlit frontend for the AI-Powered Restaurant Recommendation System."""

import html
import os
from typing import Any

import httpx
import streamlit as st

from src.models.schemas import FilterMetadata, RecommendationResponse

DEFAULT_API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

_BUDGET_LABELS: dict[str, str] = {
    "Any": "Any budget",
    "low": "Low (<= ₹500 for two)",
    "medium": "Medium (₹501 – ₹1,200 for two)",
    "high": "High (> ₹1,200 for two)",
}


def escape_display_text(value: str | None) -> str:
    """HTML-escape untrusted dataset strings for safe display."""
    if not value:
        return ""
    return html.escape(value, quote=True)


def format_rating_badge(rating: float | None, votes: int = 0) -> str:
    """Format rating and vote count cleanly, handling unrated restaurants."""
    if rating is None:
        return "Unrated"
    return f"{rating:.1f} / 5 ({votes:,} votes)"


def build_recommendation_payload(
    *,
    location_choice: str | None,
    custom_location: str,
    budget_choice: str,
    cuisines: list[str],
    min_rating: float,
    additional_preferences: str,
    top_k: int,
) -> dict[str, Any]:
    """Convert Streamlit widget values into a UserPreferences API payload."""
    custom = custom_location.strip()
    if custom:
        location: str | None = custom
    elif location_choice and location_choice != "Any":
        location = location_choice
    else:
        location = None

    budget = None if budget_choice == "Any" else budget_choice
    return {
        "location": location,
        "budget": budget,
        "cuisine": cuisines or None,
        "min_rating": round(float(min_rating), 1),
        "additional_preferences": additional_preferences.strip() or None,
        "top_k": int(top_k),
    }


def fetch_filter_metadata(
    api_base_url: str,
    *,
    timeout: float = 10.0,
) -> tuple[FilterMetadata | None, str | None]:
    """Fetch available locations and cuisines from the FastAPI backend."""
    url = f"{api_base_url.rstrip('/')}/metadata/filters"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(url)
        if resp.status_code == 200:
            return FilterMetadata.model_validate(resp.json()), None
        detail = resp.json().get("detail", resp.text) if resp.content else resp.reason_phrase
        return None, f"Backend returned {resp.status_code}: {detail}"
    except httpx.ConnectError:
        return None, (
            f"Cannot connect to the API backend at `{api_base_url}`. "
            "Start it with: `uvicorn src.api.app:app --reload`"
        )
    except httpx.TimeoutException:
        return None, f"Timed out connecting to API backend at `{api_base_url}`."
    except Exception as exc:
        return None, f"Unexpected error loading filter options: {exc}"


def request_recommendations(
    api_base_url: str,
    payload: dict[str, Any],
    *,
    timeout: float = 30.0,
) -> tuple[RecommendationResponse | None, str | None]:
    """Submit user preferences to POST /recommendations and parse the response."""
    url = f"{api_base_url.rstrip('/')}/recommendations"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=payload)
        if resp.status_code == 200:
            return RecommendationResponse.model_validate(resp.json()), None
        detail = resp.json().get("detail", resp.text) if resp.content else resp.reason_phrase
        return None, f"Request failed ({resp.status_code}): {detail}"
    except httpx.ConnectError:
        return None, (
            f"Cannot reach API backend at `{api_base_url}`. "
            "Ensure FastAPI is running (`uvicorn src.api.app:app --reload`)."
        )
    except httpx.TimeoutException:
        return None, "Recommendation request timed out. Please try again."
    except Exception as exc:
        return None, f"Failed to fetch recommendations: {exc}"


def render_app() -> None:
    """Render the interactive Streamlit application."""
    st.set_page_config(
        page_title="AI Restaurant Recommender (Zomato)",
        page_icon="🍽️",
        layout="wide",
    )

    st.title("AI-Powered Restaurant Recommendation System")
    st.caption(
        "Zomato-inspired personalized dining recommendations powered by structured filtering and Groq LLM."
    )

    api_base_url = DEFAULT_API_BASE_URL
    metadata, meta_error = fetch_filter_metadata(api_base_url)

    if meta_error:
        st.error(meta_error)
        st.info("Once the API server is running and the dataset is built, refresh this page.")
        return

    assert metadata is not None
    location_options = ["Any"] + metadata.locations
    cuisine_options = metadata.cuisines

    with st.sidebar:
        st.header("Your Preferences")
        st.caption(f"Indexed restaurants: {metadata.total_restaurants:,}")

        with st.form("preferences_form"):
            location_choice = st.selectbox(
                "Location (Locality)",
                options=location_options,
                index=0,
                help="Search or pick a locality from the dataset, or leave as Any.",
            )
            custom_location = st.text_input(
                "Or type a custom location",
                value="",
                placeholder="e.g., Koramangala, Indiranagar",
            )
            budget_choice = st.radio(
                "Budget (for two)",
                options=["Any", "low", "medium", "high"],
                format_func=lambda val: _BUDGET_LABELS[val],
                index=0,
            )
            cuisines = st.multiselect(
                "Cuisine(s)",
                options=cuisine_options,
                default=[],
                placeholder="Select one or more cuisines",
            )
            min_rating = st.slider(
                "Minimum Rating",
                min_value=0.0,
                max_value=5.0,
                value=3.5,
                step=0.1,
            )
            additional_preferences = st.text_input(
                "Additional Preferences",
                value="",
                placeholder="e.g., family-friendly, quick service, table booking",
            )
            top_k = st.slider(
                "Number of Recommendations",
                min_value=1,
                max_value=10,
                value=5,
                step=1,
            )
            submitted = st.form_submit_button(
                "Get Recommendations",
                type="primary",
                use_container_width=True,
            )

    if not submitted:
        st.info(
            "Select your dining preferences in the sidebar and click **Get Recommendations**."
        )
        return

    payload = build_recommendation_payload(
        location_choice=location_choice,
        custom_location=custom_location,
        budget_choice=budget_choice,
        cuisines=cuisines,
        min_rating=min_rating,
        additional_preferences=additional_preferences,
        top_k=top_k,
    )

    with st.spinner("Finding and ranking the best matching restaurants..."):
        response, req_error = request_recommendations(api_base_url, payload)

    if req_error:
        st.error(req_error)
        return

    assert response is not None

    if response.relaxed_constraints:
        relaxed_list = ", ".join(response.relaxed_constraints)
        st.warning(
            f"Exact filters had few matches, so the following constraints were broadened: **{relaxed_list}**."
        )

    if response.used_fallback:
        st.info(
            "Showing deterministic top-rated matches (LLM ranking was unavailable or bypassed)."
        )

    if not response.recommendations:
        st.warning(response.message or "No matching restaurants were found.")
        st.markdown(
            "**Suggestions:** Try selecting `Any` location, clearing specific cuisine filters, "
            "or lowering the minimum rating slider."
        )
        return

    if response.summary:
        st.success(f"**AI Summary:** {response.summary}")

    st.subheader(
        f"Top {len(response.recommendations)} Recommendations "
        f"(from {response.total_candidates_matched:,} matched)"
    )

    for item in response.recommendations:
        with st.container(border=True):
            header_col, meta_col = st.columns([3, 1])
            with header_col:
                st.markdown(f"### #{item.rank} — {item.restaurant_name}")
                st.caption(f"Location: {item.location}")
            with meta_col:
                st.metric("Rating", format_rating_badge(item.rating, item.votes))

            detail_col1, detail_col2 = st.columns(2)
            with detail_col1:
                st.markdown(f"**Cuisine:** {item.cuisine}")
            with detail_col2:
                st.markdown(f"**Estimated Cost:** {item.estimated_cost}")

            st.markdown(f"**Why this fits:** {item.explanation}")


if __name__ == "__main__":
    render_app()

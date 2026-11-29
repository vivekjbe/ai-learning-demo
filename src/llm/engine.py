"""Recommendation engine orchestrating LLM ranking, ID grounding, hydration, and fallback."""

from dataclasses import dataclass
import json
import re

from pydantic import ValidationError

from src.llm.client import BaseLLMClient, LLMClientError
from src.llm.prompt_builder import SYSTEM_PROMPT, build_user_prompt
from src.models.schemas import (
    BudgetTier,
    LLMRecommendationOutput,
    RecommendationItem,
    RecommendationResponse,
    RestaurantCandidate,
    UserPreferences,
)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


@dataclass(frozen=True)
class LLMTelemetry:
    """Telemetry recorded per recommendation invocation."""

    llm_called: bool = False
    llm_latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    used_fallback: bool = False


def extract_json_payload(raw_text: str) -> str:
    """Strip markdown code fences and isolate the JSON object body."""
    stripped = _CODE_FENCE_RE.sub("", raw_text.strip()).strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


def format_estimated_cost(cost_for_two: int | None, budget_tier: BudgetTier | None) -> str:
    """Format cost-for-two and budget tier cleanly for display."""
    if cost_for_two is None:
        return "Cost N/A"
    tier_suffix = f" ({budget_tier.value})" if budget_tier else ""
    return f"₹{cost_for_two} for two{tier_suffix}"


def build_fallback_explanation(
    candidate: RestaurantCandidate,
    preferences: UserPreferences,
) -> str:
    """Generate a deterministic grounded explanation when LLM output is unavailable."""
    parts: list[str] = []
    loc = candidate.location or candidate.city_area or "Bangalore"
    cuisines = candidate.cuisines_display or ", ".join(candidate.cuisines) or "multi-cuisine"
    parts.append(f"Located in {loc}, serving {cuisines}.")

    if candidate.rating is not None:
        parts.append(f"Rated {candidate.rating:.1f}/5 across {candidate.votes:,} votes.")
    else:
        parts.append("Newly listed restaurant without an aggregated rating yet.")

    if candidate.cost_for_two is not None:
        parts.append(f"Estimated cost is {format_estimated_cost(candidate.cost_for_two, candidate.budget_tier)}.")

    highlights: list[str] = []
    if candidate.has_table_booking:
        highlights.append("table booking available")
    if candidate.has_online_order:
        highlights.append("online delivery supported")
    if candidate.popular_dishes:
        highlights.append(f"popular dishes include {', '.join(candidate.popular_dishes[:2])}")
    if highlights:
        parts.append("Highlights: " + "; ".join(highlights) + ".")

    if preferences.additional_preferences:
        parts.append(f"Selected via top preference match for '{preferences.additional_preferences}'.")

    return " ".join(parts)


def hydrate_recommendation_item(
    rank: int,
    candidate: RestaurantCandidate,
    explanation: str,
) -> RecommendationItem:
    """Build RecommendationItem strictly from canonical DB candidate fields."""
    return RecommendationItem(
        rank=rank,
        restaurant_id=candidate.restaurant_id,
        restaurant_name=candidate.name,
        location=candidate.location or candidate.city_area or "Bangalore",
        cuisine=candidate.cuisines_display or ", ".join(candidate.cuisines) or "N/A",
        rating=candidate.rating,
        votes=candidate.votes,
        estimated_cost=format_estimated_cost(candidate.cost_for_two, candidate.budget_tier),
        cost_for_two=candidate.cost_for_two,
        budget_tier=candidate.budget_tier,
        explanation=explanation.strip(),
    )


class RecommendationEngine:
    """Ranks candidate restaurants using an LLM with strict grounding and fallback."""

    def __init__(self, llm_client: BaseLLMClient | None = None) -> None:
        self.llm_client = llm_client

    def _build_fallback_response(
        self,
        preferences: UserPreferences,
        candidates: list[RestaurantCandidate],
        relaxed_constraints: list[str],
        total_matched: int,
    ) -> RecommendationResponse:
        selected = candidates[: preferences.top_k]
        items = [
            hydrate_recommendation_item(
                rank=idx,
                candidate=cand,
                explanation=build_fallback_explanation(cand, preferences),
            )
            for idx, cand in enumerate(selected, start=1)
        ]
        top_names = ", ".join(item.restaurant_name for item in items[:3])
        summary = f"Top matches based on rating and preference fit: {top_names}." if items else None
        return RecommendationResponse(
            summary=summary,
            relaxed_constraints=relaxed_constraints,
            used_fallback=True,
            total_candidates_matched=total_matched,
            recommendations=items,
        )

    def _parse_llm_output(self, raw_content: str) -> LLMRecommendationOutput:
        json_body = extract_json_payload(raw_content)
        data = json.loads(json_body)
        return LLMRecommendationOutput.model_validate(data)

    def recommend_with_telemetry(
        self,
        preferences: UserPreferences,
        candidates: list[RestaurantCandidate],
        *,
        relaxed_constraints: list[str] | None = None,
        total_matched: int | None = None,
    ) -> tuple[RecommendationResponse, LLMTelemetry]:
        """Return grounded recommendations and execution telemetry."""
        relaxed = list(relaxed_constraints or [])
        matched_count = total_matched if total_matched is not None else len(candidates)

        # Short-circuit without invoking the LLM when no candidates matched.
        if not candidates:
            location_note = (
                f" for '{preferences.location}'"
                if preferences.location
                else ""
            )
            message = (
                f"No matching restaurants found{location_note}. "
                "The dataset primarily covers Bangalore localities; try broadening your location, cuisine, or rating filters."
            )
            return (
                RecommendationResponse(
                    summary=None,
                    relaxed_constraints=relaxed,
                    used_fallback=False,
                    total_candidates_matched=0,
                    message=message,
                    recommendations=[],
                ),
                LLMTelemetry(llm_called=False, used_fallback=False),
            )

        if self.llm_client is None:
            response = self._build_fallback_response(preferences, candidates, relaxed, matched_count)
            return response, LLMTelemetry(llm_called=False, used_fallback=True)

        user_prompt = build_user_prompt(preferences, candidates, relaxed)
        try:
            call_result = self.llm_client.generate_structured(SYSTEM_PROMPT, user_prompt)
            parsed = self._parse_llm_output(call_result.content)
        except (LLMClientError, json.JSONDecodeError, ValidationError):
            response = self._build_fallback_response(preferences, candidates, relaxed, matched_count)
            return response, LLMTelemetry(llm_called=True, used_fallback=True)

        candidate_map = {cand.restaurant_id: cand for cand in candidates}
        target_k = min(preferences.top_k, len(candidates))

        seen_ids: set[str] = set()
        grounded_items: list[RecommendationItem] = []

        for ranked_item in sorted(parsed.recommendations, key=lambda item: item.rank):
            cand = candidate_map.get(ranked_item.restaurant_id)
            if cand is None or cand.restaurant_id in seen_ids:
                continue
            seen_ids.add(cand.restaurant_id)
            grounded_items.append(
                hydrate_recommendation_item(
                    rank=len(grounded_items) + 1,
                    candidate=cand,
                    explanation=ranked_item.explanation,
                )
            )
            if len(grounded_items) >= target_k:
                break

        # If LLM returned 0 valid candidate IDs, treat as full fallback.
        if not grounded_items:
            response = self._build_fallback_response(preferences, candidates, relaxed, matched_count)
            return response, LLMTelemetry(
                llm_called=True,
                llm_latency_ms=call_result.latency_ms,
                prompt_tokens=call_result.prompt_tokens,
                completion_tokens=call_result.completion_tokens,
                total_tokens=call_result.total_tokens,
                used_fallback=True,
            )

        # Backfill remaining slots deterministically if LLM returned fewer valid IDs than target_k.
        if len(grounded_items) < target_k:
            for cand in candidates:
                if cand.restaurant_id in seen_ids:
                    continue
                seen_ids.add(cand.restaurant_id)
                grounded_items.append(
                    hydrate_recommendation_item(
                        rank=len(grounded_items) + 1,
                        candidate=cand,
                        explanation=build_fallback_explanation(cand, preferences),
                    )
                )
                if len(grounded_items) >= target_k:
                    break

        return (
            RecommendationResponse(
                summary=parsed.summary.strip() if parsed.summary else None,
                relaxed_constraints=relaxed,
                used_fallback=False,
                total_candidates_matched=matched_count,
                recommendations=grounded_items,
            ),
            LLMTelemetry(
                llm_called=True,
                llm_latency_ms=call_result.latency_ms,
                prompt_tokens=call_result.prompt_tokens,
                completion_tokens=call_result.completion_tokens,
                total_tokens=call_result.total_tokens,
                used_fallback=False,
            ),
        )

    def recommend(
        self,
        preferences: UserPreferences,
        candidates: list[RestaurantCandidate],
        *,
        relaxed_constraints: list[str] | None = None,
        total_matched: int | None = None,
    ) -> RecommendationResponse:
        """Return grounded recommendations without telemetry wrapper."""
        response, _ = self.recommend_with_telemetry(
            preferences,
            candidates,
            relaxed_constraints=relaxed_constraints,
            total_matched=total_matched,
        )
        return response

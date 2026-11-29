"""Core Pydantic schemas for requests, domain entities, LLM outputs, and API responses."""

import math
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class BudgetTier(str, Enum):
    """Supported budget tiers for restaurant filtering."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


def _clean_optional_str(value: object) -> object:
    """Strip whitespace from strings and convert blank strings to None."""
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return value


class UserPreferences(BaseModel):
    """Validated user preference payload for restaurant recommendations."""

    location: str | None = None
    budget: BudgetTier | None = None
    cuisine: list[str] | None = None
    min_rating: float = Field(default=0.0, ge=0.0, le=5.0, allow_inf_nan=False)
    additional_preferences: str | None = None
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("location", "additional_preferences", mode="before")
    @classmethod
    def _normalize_optional_text(cls, value: object) -> object:
        return _clean_optional_str(value)

    @field_validator("budget", mode="before")
    @classmethod
    def _normalize_budget(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip().lower()
            return stripped if stripped else None
        return value

    @field_validator("cuisine", mode="before")
    @classmethod
    def _normalize_cuisine(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            items = [part.strip() for part in value.split(",") if part.strip()]
            return items or None
        if isinstance(value, list):
            items = [str(item).strip() for item in value if str(item).strip()]
            return items or None
        return value

    @field_validator("min_rating", mode="after")
    @classmethod
    def _validate_finite_rating(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("min_rating must be a finite number.")
        return value


class RestaurantCandidate(BaseModel):
    """Normalized internal restaurant record stored and used for filtering and ranking."""

    restaurant_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    address: str = ""
    location: str = ""
    city_area: str = ""
    cuisines: list[str] = Field(default_factory=list)
    cuisines_display: str = ""
    rating: float | None = Field(default=None, ge=0.0, le=5.0, allow_inf_nan=False)
    votes: int = Field(default=0, ge=0)
    cost_for_two: int | None = Field(default=None, gt=0)
    budget_tier: BudgetTier | None = None
    rest_types: list[str] = Field(default_factory=list)
    service_types: list[str] = Field(default_factory=list)
    has_online_order: bool = False
    has_table_booking: bool = False
    popular_dishes: list[str] = Field(default_factory=list)
    review_highlights: list[str] = Field(default_factory=list)

    def to_llm_dict(self) -> dict[str, object]:
        """Serialize candidate into a token-efficient dictionary for LLM prompting."""
        return {
            "id": self.restaurant_id,
            "name": self.name,
            "location": self.location or self.city_area,
            "cuisines": self.cuisines,
            "rating": self.rating,
            "votes": self.votes,
            "cost_for_two": self.cost_for_two,
            "rest_types": self.rest_types,
            "table_booking": self.has_table_booking,
            "online_order": self.has_online_order,
            "popular_dishes": self.popular_dishes[:5],
            "review_highlights": self.review_highlights[:2],
        }


class LLMRankedItem(BaseModel):
    """Single ranked restaurant item returned by the LLM."""

    restaurant_id: str = Field(min_length=1)
    rank: int = Field(ge=1)
    explanation: str = Field(min_length=1)


class LLMRecommendationOutput(BaseModel):
    """Structured JSON output expected from the LLM engine."""

    summary: str | None = None
    recommendations: list[LLMRankedItem] = Field(default_factory=list)


class RecommendationItem(BaseModel):
    """User-facing restaurant recommendation hydrated from canonical store data."""

    rank: int = Field(ge=1)
    restaurant_id: str = Field(min_length=1)
    restaurant_name: str = Field(min_length=1)
    location: str
    cuisine: str
    rating: float | None = None
    votes: int = Field(default=0, ge=0)
    estimated_cost: str
    cost_for_two: int | None = None
    budget_tier: BudgetTier | None = None
    explanation: str


class RecommendationResponse(BaseModel):
    """API response contract for POST /recommendations."""

    summary: str | None = None
    relaxed_constraints: list[str] = Field(default_factory=list)
    used_fallback: bool = False
    total_candidates_matched: int = Field(default=0, ge=0)
    message: str | None = None
    recommendations: list[RecommendationItem] = Field(default_factory=list)


class FilterMetadata(BaseModel):
    """Metadata payload describing available filter options in the dataset."""

    locations: list[str] = Field(default_factory=list)
    cuisines: list[str] = Field(default_factory=list)
    budget_tiers: list[BudgetTier] = Field(
        default_factory=lambda: [BudgetTier.LOW, BudgetTier.MEDIUM, BudgetTier.HIGH]
    )
    total_restaurants: int = Field(default=0, ge=0)


class HealthResponse(BaseModel):
    """API response contract for GET /health."""

    status: Literal["ok", "degraded"]
    dataset_ready: bool
    total_restaurants: int = Field(default=0, ge=0)

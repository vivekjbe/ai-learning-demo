"""Cleaning, normalization, and deduplication for the Zomato restaurant dataset."""

import ast
import hashlib
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

import pandas as pd

from src.config.settings import Settings

_RATING_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:/\s*5)?")
_RATED_PREFIX_RE = re.compile(r"^\s*RATED\s*", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_EDGE_RE = re.compile(r"^[\W_]+|[\W_]+$")


@dataclass(frozen=True)
class IngestionStats:
    """Summary statistics produced by the cleaning pipeline."""

    raw_rows: int
    cleaned_rows: int
    duplicates_merged: int
    null_ratings: int
    null_costs: int


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and pd.isna(value):
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _clean_text(value: Any) -> str:
    if _is_missing(value):
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    return _WHITESPACE_RE.sub(" ", text).strip()


def parse_rating(raw_rate: Any) -> float | None:
    """Parse rating strings like '4.1/5' or '4.1' into a bounded float, else None."""
    text = _clean_text(raw_rate)
    if not text or text.upper() in {"NEW", "-", "NA", "N/A", "NONE"}:
        return None
    match = _RATING_RE.match(text)
    if not match:
        return None
    rating = float(match.group(1))
    if 0.0 <= rating <= 5.0:
        return round(rating, 2)
    return None


def parse_cost(raw_cost: Any) -> int | None:
    """Parse cost strings like '1,200' or '1,200.00' into a positive integer, else None."""
    text = _clean_text(raw_cost)
    if not text:
        return None
    cleaned = re.sub(r"[,₹$Rs.\s]+", "", text, flags=re.IGNORECASE)
    if not cleaned:
        return None
    try:
        numeric = float(text.replace(",", "").replace("₹", "").strip())
    except ValueError:
        return None
    cost = int(round(numeric))
    return cost if cost > 0 else None


def parse_votes(raw_votes: Any) -> int:
    """Parse vote counts into a non-negative integer."""
    if _is_missing(raw_votes):
        return 0
    try:
        return max(0, int(float(str(raw_votes).replace(",", "").strip())))
    except (ValueError, TypeError):
        return 0


def parse_bool_flag(raw_flag: Any) -> bool:
    """Normalize 'Yes'/'No' style categorical flags into booleans."""
    text = _clean_text(raw_flag).lower()
    return text in {"yes", "true", "1", "y"}


def normalize_token_list(raw_text: Any) -> tuple[list[str], str]:
    """Split a comma-separated string into deduplicated tokens and display string."""
    text = _clean_text(raw_text)
    if not text:
        return [], ""
    seen: set[str] = set()
    tokens: list[str] = []
    for part in text.split(","):
        token = _WHITESPACE_RE.sub(" ", part).strip()
        if not token:
            continue
        key = token.lower()
        if key not in seen:
            seen.add(key)
            tokens.append(token)
    return tokens, ", ".join(tokens)


def _merge_unique_tokens(existing: list[str], incoming: list[str], limit: int | None = None) -> list[str]:
    """Merge token lists preserving order and case-insensitive uniqueness."""
    seen = {item.lower() for item in existing}
    merged = list(existing)
    for item in incoming:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            merged.append(item)
            if limit is not None and len(merged) >= limit:
                break
    return merged[:limit] if limit is not None else merged


def parse_reviews_highlights(
    raw_reviews: Any,
    *,
    max_reviews: int = 3,
    max_chars: int = 200,
) -> list[str]:
    """Safely extract concise review snippets from Zomato's serialized reviews_list."""
    if _is_missing(raw_reviews):
        return []

    parsed: Any = raw_reviews
    if isinstance(raw_reviews, str):
        text = raw_reviews.strip()
        if not text or text == "[]":
            return []
        try:
            parsed = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            return []

    if not isinstance(parsed, (list, tuple)):
        return []

    highlights: list[str] = []
    seen: set[str] = set()
    for entry in parsed:
        body = ""
        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            body = str(entry[1])
        elif isinstance(entry, str):
            body = entry

        cleaned = _RATED_PREFIX_RE.sub("", _clean_text(body))
        if not cleaned:
            continue
        if len(cleaned) > max_chars:
            cleaned = cleaned[: max_chars - 3].rstrip() + "..."
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            highlights.append(cleaned)
        if len(highlights) >= max_reviews:
            break
    return highlights


def build_dedup_key(name: str, address: str) -> str:
    """Create a canonical deduplication key from restaurant name and address."""
    norm_name = _PUNCT_EDGE_RE.sub("", _clean_text(name).lower())
    norm_addr = _PUNCT_EDGE_RE.sub("", _clean_text(address).lower())
    return f"{norm_name}||{norm_addr}"


def make_restaurant_id(dedup_key: str) -> str:
    """Generate a deterministic short restaurant identifier from its dedup key."""
    digest = hashlib.sha1(dedup_key.encode("utf-8")).hexdigest()[:12]
    return f"r_{digest}"


def clean_and_deduplicate(raw_df: pd.DataFrame, settings: Settings) -> tuple[pd.DataFrame, IngestionStats]:
    """Clean raw Zomato rows and merge duplicate listings across listed_in(type)."""
    records_by_key: dict[str, dict[str, Any]] = {}
    raw_rows = len(raw_df)

    for row in raw_df.to_dict(orient="records"):
        name = _clean_text(row.get("name"))
        if not name:
            continue
        address = _clean_text(row.get("address"))
        location = _clean_text(row.get("location"))
        city_area = _clean_text(row.get("listed_in(city)"))

        dedup_key = build_dedup_key(name, address)
        rating = parse_rating(row.get("rate"))
        votes = parse_votes(row.get("votes"))
        cost = parse_cost(row.get("approx_cost(for two people)"))
        cuisines, cuisines_display = normalize_token_list(row.get("cuisines"))
        rest_types, _ = normalize_token_list(row.get("rest_type"))
        service_types, _ = normalize_token_list(row.get("listed_in(type)"))
        popular_dishes, _ = normalize_token_list(row.get("dish_liked"))
        has_online_order = parse_bool_flag(row.get("online_order"))
        has_table_booking = parse_bool_flag(row.get("book_table"))
        review_highlights = parse_reviews_highlights(row.get("reviews_list"))

        existing = records_by_key.get(dedup_key)
        if existing is None:
            records_by_key[dedup_key] = {
                "restaurant_id": make_restaurant_id(dedup_key),
                "name": name,
                "address": address,
                "location": location or city_area,
                "city_area": city_area or location,
                "cuisines": cuisines,
                "cuisines_display": cuisines_display,
                "rating": rating,
                "votes": votes,
                "cost_for_two": cost,
                "budget_tier": settings.classify_budget_tier(cost),
                "rest_types": rest_types,
                "service_types": service_types,
                "has_online_order": has_online_order,
                "has_table_booking": has_table_booking,
                "popular_dishes": popular_dishes,
                "review_highlights": review_highlights,
                "_rating_votes": votes if rating is not None else -1,
            }
            continue

        # Merge duplicate listing across service categories.
        existing["cuisines"] = _merge_unique_tokens(existing["cuisines"], cuisines)
        existing["cuisines_display"] = ", ".join(existing["cuisines"])
        existing["rest_types"] = _merge_unique_tokens(existing["rest_types"], rest_types)
        existing["service_types"] = _merge_unique_tokens(existing["service_types"], service_types)
        existing["popular_dishes"] = _merge_unique_tokens(existing["popular_dishes"], popular_dishes, limit=10)
        existing["review_highlights"] = _merge_unique_tokens(
            existing["review_highlights"], review_highlights, limit=3
        )
        existing["has_online_order"] = existing["has_online_order"] or has_online_order
        existing["has_table_booking"] = existing["has_table_booking"] or has_table_booking

        if votes > existing["votes"]:
            existing["votes"] = votes
        if rating is not None and (existing["rating"] is None or votes >= existing["_rating_votes"]):
            existing["rating"] = rating
            existing["_rating_votes"] = votes
        if cost is not None and existing["cost_for_two"] is None:
            existing["cost_for_two"] = cost
            existing["budget_tier"] = settings.classify_budget_tier(cost)
        if not existing["location"] and location:
            existing["location"] = location
        if not existing["city_area"] and city_area:
            existing["city_area"] = city_area

    cleaned_records = []
    for record in records_by_key.values():
        record.pop("_rating_votes", None)
        cleaned_records.append(record)

    cleaned_df = pd.DataFrame(cleaned_records)
    if cleaned_df.empty:
        cleaned_df = pd.DataFrame(
            columns=[
                "restaurant_id",
                "name",
                "address",
                "location",
                "city_area",
                "cuisines",
                "cuisines_display",
                "rating",
                "votes",
                "cost_for_two",
                "budget_tier",
                "rest_types",
                "service_types",
                "has_online_order",
                "has_table_booking",
                "popular_dishes",
                "review_highlights",
            ]
        )

    null_ratings = int(cleaned_df["rating"].isna().sum()) if not cleaned_df.empty else 0
    null_costs = int(cleaned_df["cost_for_two"].isna().sum()) if not cleaned_df.empty else 0
    stats = IngestionStats(
        raw_rows=raw_rows,
        cleaned_rows=len(cleaned_df),
        duplicates_merged=raw_rows - len(cleaned_df),
        null_ratings=null_ratings,
        null_costs=null_costs,
    )
    return cleaned_df, stats

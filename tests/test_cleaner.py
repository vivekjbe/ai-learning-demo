"""Unit tests for Phase 2 ingestion, cleaning, deduplication, and DuckDB storage."""

from pathlib import Path

import pandas as pd
import pytest

from src.config.settings import Settings
from src.ingestion.cleaner import (
    clean_and_deduplicate,
    normalize_token_list,
    parse_bool_flag,
    parse_cost,
    parse_rating,
    parse_reviews_highlights,
)
from src.ingestion.loader import load_raw_dataset
from src.ingestion.store import RestaurantStore, save_dataset


class TestParsingHelpers:
    """Tests for individual field normalization helpers."""

    @pytest.mark.parametrize(
        ("raw_rate", "expected"),
        [
            ("4.1/5", 4.1),
            ("4.5 /5", 4.5),
            ("3.8", 3.8),
            ("NEW", None),
            ("-", None),
            (None, None),
            ("invalid", None),
            ("6.2/5", None),
        ],
    )
    def test_parse_rating(self, raw_rate: object, expected: float | None) -> None:
        assert parse_rating(raw_rate) == expected

    @pytest.mark.parametrize(
        ("raw_cost", "expected"),
        [
            ("800", 800),
            ("1,200", 1200),
            ("1,250.00", 1250),
            ("0", None),
            ("free", None),
            (None, None),
        ],
    )
    def test_parse_cost(self, raw_cost: object, expected: int | None) -> None:
        assert parse_cost(raw_cost) == expected

    @pytest.mark.parametrize(
        ("raw_flag", "expected"),
        [("Yes", True), (" yes ", True), ("No", False), (None, False), ("unknown", False)],
    )
    def test_parse_bool_flag(self, raw_flag: object, expected: bool) -> None:
        assert parse_bool_flag(raw_flag) is expected

    def test_normalize_token_list_dedup_and_cleanup(self) -> None:
        tokens, display = normalize_token_list("North Indian, north indian,  Chinese , ,")
        assert tokens == ["North Indian", "Chinese"]
        assert display == "North Indian, Chinese"

        empty_tokens, empty_display = normalize_token_list(None)
        assert empty_tokens == []
        assert empty_display == ""

    def test_parse_reviews_highlights_handles_malformed_and_long_reviews(self) -> None:
        raw = "[('Rated 4.0', 'RATED\\n  Great burgers and fast service!'), ('Rated 5.0', 'RATED\\n  " + ("A" * 260) + "')]"
        highlights = parse_reviews_highlights(raw, max_reviews=2, max_chars=50)
        assert len(highlights) == 2
        assert highlights[0] == "Great burgers and fast service!"
        assert len(highlights[1]) <= 50
        assert highlights[1].endswith("...")

        assert parse_reviews_highlights("not valid python literal") == []
        assert parse_reviews_highlights("[]") == []


class TestDeduplicationAndStore:
    """Tests for clean_and_deduplicate and DuckDB/Parquet RestaurantStore."""

    def test_deduplicates_across_listed_in_type_and_formatting_variants(self, tmp_path: Path) -> None:
        settings = Settings(_env_file=None)
        raw_df = pd.DataFrame(
            [
                {
                    "name": "Café  Truffles",
                    "address": "123 Koramangala 5th Block, Bangalore.",
                    "location": "Koramangala 5th Block",
                    "listed_in(city)": "Koramangala",
                    "cuisines": "American, Burger",
                    "rate": "NEW",
                    "votes": 10,
                    "approx_cost(for two people)": "900",
                    "rest_type": "Cafe",
                    "listed_in(type)": "Delivery",
                    "online_order": "Yes",
                    "book_table": "No",
                    "dish_liked": "Cheese Burger",
                    "reviews_list": "[('Rated 5.0', 'RATED\\n  Awesome burger')]",
                },
                {
                    "name": "Cafe Truffles",
                    "address": "123 Koramangala 5th Block, Bangalore",
                    "location": "Koramangala 5th Block",
                    "listed_in(city)": "Koramangala",
                    "cuisines": "Burger, Cafe",
                    "rate": "4.6/5",
                    "votes": 1450,
                    "approx_cost(for two people)": "900",
                    "rest_type": "Casual Dining",
                    "listed_in(type)": "Dine-out",
                    "online_order": "No",
                    "book_table": "Yes",
                    "dish_liked": "Pasta, Cheese Burger",
                    "reviews_list": "[('Rated 4.0', 'RATED\\n  Nice ambiance')]",
                },
                {
                    "name": "Biryani House",
                    "address": "45 Indiranagar, Bangalore",
                    "location": "Indiranagar",
                    "listed_in(city)": "Indiranagar",
                    "cuisines": "Biryani, North Indian",
                    "rate": "-",
                    "votes": 0,
                    "approx_cost(for two people)": None,
                    "rest_type": "Quick Bites",
                    "listed_in(type)": "Delivery",
                    "online_order": "Yes",
                    "book_table": "No",
                    "dish_liked": None,
                    "reviews_list": "[]",
                },
            ]
        )

        # Verify distinct Unicode accents remain deterministic; test exact whitespace/punctuation merge
        raw_df.loc[0, "name"] = "Cafe  Truffles"
        cleaned_df, stats = clean_and_deduplicate(raw_df, settings)

        assert stats.raw_rows == 3
        assert stats.cleaned_rows == 2
        assert stats.duplicates_merged == 1
        assert stats.null_ratings == 1
        assert stats.null_costs == 1

        truffles = cleaned_df[cleaned_df["name"] == "Cafe Truffles"].iloc[0]
        assert truffles["rating"] == 4.6
        assert truffles["votes"] == 1450
        assert truffles["budget_tier"] == "medium"
        assert set(truffles["cuisines"]) == {"American", "Burger", "Cafe"}
        assert set(truffles["service_types"]) == {"Delivery", "Dine-out"}
        assert bool(truffles["has_online_order"]) is True
        assert bool(truffles["has_table_booking"]) is True

        parquet_path = tmp_path / "processed" / "restaurants.parquet"
        db_path = tmp_path / "processed" / "restaurants.duckdb"
        save_dataset(cleaned_df, parquet_path, db_path)

        assert parquet_path.exists()
        store = RestaurantStore(db_path)
        assert store.is_ready() is True
        assert store.count() == 2
        assert store.get_mean_rating() == pytest.approx(4.6)

        metadata = store.get_metadata()
        assert metadata.total_restaurants == 2
        assert "Koramangala 5th Block" in metadata.locations
        assert "Biryani" in metadata.cuisines

    def test_loader_offline_error_without_cache(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        def _fail(*args: object, **kwargs: object) -> object:
            raise ConnectionError("Offline")

        monkeypatch.setattr("src.ingestion.loader.load_dataset", _fail)
        with pytest.raises(RuntimeError, match="no local cache was found"):
            load_raw_dataset("ManikaSaini/zomato-restaurant-recommendation", tmp_path / "raw")

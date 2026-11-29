"""Parquet and DuckDB persistence and query helpers for cleaned restaurant data."""

from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from src.models.schemas import BudgetTier, FilterMetadata, RestaurantCandidate


def _to_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    return list(value)


def row_to_candidate(row: dict[str, Any]) -> RestaurantCandidate:
    """Convert a DuckDB/DataFrame row dictionary into a validated RestaurantCandidate."""
    raw_rating = row.get("rating")
    rating = None if raw_rating is None or pd.isna(raw_rating) else float(raw_rating)

    raw_cost = row.get("cost_for_two")
    cost = None if raw_cost is None or pd.isna(raw_cost) else int(raw_cost)

    raw_tier = row.get("budget_tier")
    budget_tier = BudgetTier(raw_tier) if raw_tier in {"low", "medium", "high"} else None

    return RestaurantCandidate(
        restaurant_id=str(row["restaurant_id"]),
        name=str(row["name"]),
        address=str(row.get("address") or ""),
        location=str(row.get("location") or ""),
        city_area=str(row.get("city_area") or ""),
        cuisines=_to_str_list(row.get("cuisines")),
        cuisines_display=str(row.get("cuisines_display") or ""),
        rating=rating,
        votes=int(row.get("votes") or 0),
        cost_for_two=cost,
        budget_tier=budget_tier,
        rest_types=_to_str_list(row.get("rest_types")),
        service_types=_to_str_list(row.get("service_types")),
        has_online_order=bool(row.get("has_online_order")),
        has_table_booking=bool(row.get("has_table_booking")),
        popular_dishes=_to_str_list(row.get("popular_dishes")),
        review_highlights=_to_str_list(row.get("review_highlights")),
    )


def save_dataset(cleaned_df: pd.DataFrame, parquet_path: Path, db_path: Path) -> None:
    """Persist cleaned restaurant records to Parquet and materialize a DuckDB table."""
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    cleaned_df.to_parquet(parquet_path, index=False)

    tmp_db_path = db_path.with_suffix(".duckdb.tmp")
    if tmp_db_path.exists():
        tmp_db_path.unlink()

    conn = duckdb.connect(str(tmp_db_path))
    try:
        conn.register("cleaned_df", cleaned_df)
        conn.execute(
            """
            CREATE TABLE restaurants AS
            SELECT
                CAST(restaurant_id AS VARCHAR) AS restaurant_id,
                CAST(name AS VARCHAR) AS name,
                CAST(address AS VARCHAR) AS address,
                CAST(location AS VARCHAR) AS location,
                CAST(city_area AS VARCHAR) AS city_area,
                CAST(cuisines AS VARCHAR[]) AS cuisines,
                CAST(cuisines_display AS VARCHAR) AS cuisines_display,
                CAST(rating AS DOUBLE) AS rating,
                CAST(votes AS INTEGER) AS votes,
                CAST(cost_for_two AS INTEGER) AS cost_for_two,
                CAST(budget_tier AS VARCHAR) AS budget_tier,
                CAST(rest_types AS VARCHAR[]) AS rest_types,
                CAST(service_types AS VARCHAR[]) AS service_types,
                CAST(has_online_order AS BOOLEAN) AS has_online_order,
                CAST(has_table_booking AS BOOLEAN) AS has_table_booking,
                CAST(popular_dishes AS VARCHAR[]) AS popular_dishes,
                CAST(review_highlights AS VARCHAR[]) AS review_highlights
            FROM cleaned_df
            """
        )
    finally:
        conn.close()

    tmp_db_path.replace(db_path)


class RestaurantStore:
    """Read-only DuckDB query interface safe for concurrent request handling."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def _connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.db_path), read_only=True)

    def is_ready(self) -> bool:
        """Return True when the DuckDB file exists and has a populated restaurants table."""
        if not self.db_path.exists():
            return False
        try:
            with self._connect() as conn:
                result = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()
                return bool(result and result[0] > 0)
        except duckdb.Error:
            return False

    def count(self) -> int:
        """Return total number of stored restaurants, or 0 if store is unavailable."""
        if not self.db_path.exists():
            return 0
        try:
            with self._connect() as conn:
                result = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()
                return int(result[0]) if result else 0
        except duckdb.Error:
            return 0

    def get_mean_rating(self, default: float = 3.5) -> float:
        """Return dataset-wide average rating for Bayesian weighted scoring."""
        if not self.db_path.exists():
            return default
        with self._connect() as conn:
            result = conn.execute(
                "SELECT AVG(rating) FROM restaurants WHERE rating IS NOT NULL"
            ).fetchone()
        if not result or result[0] is None:
            return default
        return float(result[0])

    def get_metadata(self) -> FilterMetadata:
        """Return sorted distinct locations, cuisines, and total restaurant count."""
        if not self.is_ready():
            return FilterMetadata(total_restaurants=0)

        with self._connect() as conn:
            total_row = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()
            total = int(total_row[0]) if total_row else 0

            loc_rows = conn.execute(
                """
                SELECT DISTINCT location
                FROM restaurants
                WHERE location IS NOT NULL AND TRIM(location) != ''
                ORDER BY location ASC
                """
            ).fetchall()

            cuisine_rows = conn.execute(
                """
                SELECT DISTINCT UNNEST(cuisines) AS cuisine
                FROM restaurants
                WHERE cuisines IS NOT NULL
                ORDER BY cuisine ASC
                """
            ).fetchall()

        locations = [row[0] for row in loc_rows if row[0]]
        cuisines = [row[0] for row in cuisine_rows if row[0]]
        return FilterMetadata(
            locations=locations,
            cuisines=cuisines,
            total_restaurants=total,
        )

    def query_candidates(self, sql_where: str = "TRUE", params: list[Any] | None = None) -> list[RestaurantCandidate]:
        """Execute a parameterized WHERE clause against restaurants and return models."""
        if not self.is_ready():
            return []
        query = f"SELECT * FROM restaurants WHERE {sql_where}"
        with self._connect() as conn:
            df = conn.execute(query, params or []).fetchdf()
        if df.empty:
            return []
        return [row_to_candidate(row) for row in df.to_dict(orient="records")]

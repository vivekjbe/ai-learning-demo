"""FastAPI backend exposing restaurant metadata and AI recommendations."""

import hashlib
import json
import logging
import threading
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.config.logging import configure_logging
from src.config.settings import Settings, get_settings
from src.ingestion.store import RestaurantStore
from src.llm.client import BaseLLMClient, build_llm_client
from src.llm.engine import RecommendationEngine
from src.models.schemas import (
    FilterMetadata,
    HealthResponse,
    RecommendationResponse,
    UserPreferences,
)
from src.retrieval.filter_engine import FilterEngine
from src.retrieval.pre_ranker import pre_rank_candidates

logger = logging.getLogger(__name__)


class TTLCache:
    """Thread-safe in-memory TTL cache for recommendation responses."""

    def __init__(self, ttl_seconds: int) -> None:
        self.ttl_seconds = max(0, ttl_seconds)
        self._store: dict[str, tuple[float, RecommendationResponse]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def build_key(preferences: UserPreferences) -> str:
        """Create a normalized cache key across all preference dimensions."""
        normalized = {
            "location": preferences.location.strip().lower() if preferences.location else None,
            "budget": preferences.budget.value if preferences.budget else None,
            "cuisine": sorted({c.strip().lower() for c in preferences.cuisine})
            if preferences.cuisine
            else None,
            "min_rating": round(preferences.min_rating, 2),
            "additional_preferences": preferences.additional_preferences.strip().lower()
            if preferences.additional_preferences
            else None,
            "top_k": preferences.top_k,
        }
        serialized = json.dumps(normalized, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def get(self, key: str) -> RecommendationResponse | None:
        if self.ttl_seconds <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            return value.model_copy(deep=True)

    def set(self, key: str, value: RecommendationResponse) -> None:
        if self.ttl_seconds <= 0:
            return
        expires_at = time.monotonic() + self.ttl_seconds
        with self._lock:
            self._store[key] = (expires_at, value.model_copy(deep=True))


def create_app(
    settings: Settings | None = None,
    llm_client: BaseLLMClient | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()
    secret = cfg.resolve_llm_api_key()
    configure_logging(cfg.log_level, secrets=(secret,) if secret else ())
    resolved_client = llm_client if llm_client is not None else build_llm_client(cfg)
    store = RestaurantStore(cfg.db_path)
    filter_engine = FilterEngine(store, cfg)
    rec_engine = RecommendationEngine(resolved_client)
    cache = TTLCache(cfg.cache_ttl_seconds)

    application = FastAPI(
        title="AI-Powered Restaurant Recommendation Service",
        version="0.1.0",
        description="Zomato-inspired restaurant recommendation API combining DuckDB filtering with LLM ranking.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Expose dependencies for inspection/testing if needed.
    application.state.settings = cfg
    application.state.store = store
    application.state.cache = cache

    @application.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error processing %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error while processing recommendation request."},
        )

    def _require_ready_store() -> None:
        if not store.is_ready():
            raise HTTPException(
                status_code=503,
                detail="Restaurant dataset is not ready. Run `python scripts/build_dataset.py` first.",
            )

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    def health_check() -> HealthResponse:
        ready = store.is_ready()
        total = store.count() if ready else 0
        return HealthResponse(
            status="ok" if ready else "degraded",
            dataset_ready=ready,
            total_restaurants=total,
        )

    @application.get("/metadata/filters", response_model=FilterMetadata, tags=["metadata"])
    def get_filter_metadata() -> FilterMetadata:
        _require_ready_store()
        return store.get_metadata()

    @application.post("/recommendations", response_model=RecommendationResponse, tags=["recommendations"])
    def get_recommendations(preferences: UserPreferences) -> RecommendationResponse:
        _require_ready_store()
        req_start = time.perf_counter()

        cache_key = cache.build_key(preferences)
        cached = cache.get(cache_key)
        if cached is not None:
            total_ms = (time.perf_counter() - req_start) * 1000.0
            logger.info(
                "recommendations cache_hit=True total_ms=%.2f location=%s top_k=%d",
                total_ms,
                preferences.location,
                preferences.top_k,
            )
            return cached

        filter_result = filter_engine.filter_candidates(preferences)
        mean_rating = store.get_mean_rating()
        ranked_candidates = pre_rank_candidates(
            filter_result.candidates,
            preferences,
            mean_rating=mean_rating,
            min_votes=cfg.bayesian_min_votes,
            max_candidates=cfg.max_candidates,
        )

        response, telemetry = rec_engine.recommend_with_telemetry(
            preferences,
            ranked_candidates,
            relaxed_constraints=filter_result.relaxed_constraints,
            total_matched=filter_result.total_matched,
        )

        # Do not cache degraded fallback responses so requests recover once the LLM is healthy.
        if not response.used_fallback:
            cache.set(cache_key, response)

        total_ms = (time.perf_counter() - req_start) * 1000.0
        logger.info(
            "recommendations cache_hit=False matched=%d relaxed=%s llm_called=%s "
            "llm_ms=%.2f tokens=%d fallback=%s total_ms=%.2f",
            filter_result.total_matched,
            filter_result.relaxed_constraints,
            telemetry.llm_called,
            telemetry.llm_latency_ms,
            telemetry.total_tokens,
            response.used_fallback,
            total_ms,
        )
        return response

    return application


app = create_app()

"""Application configuration loaded from environment variables and defaults."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

def _resolve_project_root() -> Path:
    """Resolve repository root whether imported from source tree or site-packages."""
    module_root = Path(__file__).resolve().parents[2]
    if (module_root / "pyproject.toml").exists():
        return module_root
    return Path.cwd()


_PROJECT_ROOT = _resolve_project_root()


class Settings(BaseSettings):
    """Central configuration for ingestion, retrieval, LLM, and API layers."""

    model_config = SettingsConfigDict(
        env_file=str(_PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_env: Literal["development", "staging", "production", "test"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Data & Storage
    data_raw_dir: Path = _PROJECT_ROOT / "data" / "raw"
    data_processed_path: Path = _PROJECT_ROOT / "data" / "processed" / "restaurants.parquet"
    db_path: Path = _PROJECT_ROOT / "data" / "processed" / "restaurants.duckdb"
    hf_dataset_name: str = "ManikaSaini/zomato-restaurant-recommendation"

    # Budget Tier Thresholds (INR for two people)
    budget_low_max: int = Field(default=500, gt=0)
    budget_medium_max: int = Field(default=1200, gt=0)

    # Retrieval & Pre-Ranking
    max_candidates: int = Field(default=20, ge=1, le=100)
    bayesian_min_votes: int = Field(default=50, ge=0)

    # LLM Configuration (optional at startup so offline ingestion/tests work)
    llm_provider: str = "groq"
    llm_model: str = "openai/gpt-oss-120b"
    groq_api_key: SecretStr | None = None
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_timeout_seconds: float = Field(default=15.0, gt=0.0)
    llm_max_retries: int = Field(default=1, ge=0, le=5)

    # API & Caching
    cache_ttl_seconds: int = Field(default=300, ge=0)
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173"
    )
    cors_origin_regex: str | None = None

    @field_validator("data_raw_dir", "data_processed_path", "db_path", mode="after")
    @classmethod
    def _resolve_relative_to_project_root(cls, value: Path) -> Path:
        if not value.is_absolute():
            return _PROJECT_ROOT / value
        return value

    @field_validator("llm_base_url", "cors_origin_regex", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("llm_api_key", "groq_api_key", mode="before")
    @classmethod
    def _blank_api_key_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate_budget_thresholds(self) -> "Settings":
        if self.budget_low_max >= self.budget_medium_max:
            raise ValueError(
                f"budget_low_max ({self.budget_low_max}) must be strictly less than "
                f"budget_medium_max ({self.budget_medium_max})."
            )
        return self

    def resolve_llm_api_key(self) -> str | None:
        """Return the effective non-empty API key for the configured LLM provider."""
        if self.llm_api_key is not None:
            val = self.llm_api_key.get_secret_value().strip()
            if val:
                return val
        if self.llm_provider.strip().lower() == "groq" and self.groq_api_key is not None:
            val = self.groq_api_key.get_secret_value().strip()
            if val:
                return val
        return None

    def has_llm_credentials(self) -> bool:
        """Return True when a non-empty LLM API key is configured."""
        return self.resolve_llm_api_key() is not None

    def get_cors_origins(self) -> list[str]:
        """Parse comma-separated CORS_ORIGINS into a clean list of origin URLs."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def classify_budget_tier(self, cost_for_two: int | None) -> Literal["low", "medium", "high"] | None:
        """Map an integer cost-for-two value into a configured budget tier."""
        if cost_for_two is None or cost_for_two <= 0:
            return None
        if cost_for_two <= self.budget_low_max:
            return "low"
        if cost_for_two <= self.budget_medium_max:
            return "medium"
        return "high"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()

"""LLM recommendation engine, prompt templates, and grounding guards."""

from src.llm.client import (
    GROQ_BASE_URL,
    BaseLLMClient,
    GroqLLMClient,
    LLMCallResult,
    LLMClientError,
    OpenAICompatibleLLMClient,
    build_llm_client,
)
from src.llm.engine import LLMTelemetry, RecommendationEngine
from src.llm.prompt_builder import SYSTEM_PROMPT, build_user_prompt

__all__ = [
    "BaseLLMClient",
    "GROQ_BASE_URL",
    "GroqLLMClient",
    "LLMCallResult",
    "LLMClientError",
    "LLMTelemetry",
    "OpenAICompatibleLLMClient",
    "RecommendationEngine",
    "SYSTEM_PROMPT",
    "build_llm_client",
    "build_user_prompt",
]

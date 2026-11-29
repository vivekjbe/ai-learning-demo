"""Provider-agnostic LLM client interface and OpenAI-compatible implementation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import time

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, RateLimitError

from src.config.settings import Settings


class LLMClientError(RuntimeError):
    """Raised when an LLM request fails or cannot be executed."""


@dataclass(frozen=True)
class LLMCallResult:
    """Raw structured response and telemetry returned by an LLM call."""

    content: str
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class BaseLLMClient(ABC):
    """Abstract gateway isolating recommendation engine from specific LLM vendors."""

    @abstractmethod
    def generate_structured(self, system_prompt: str, user_prompt: str) -> LLMCallResult:
        """Send prompts to the LLM and return raw JSON text with usage telemetry."""


class OpenAICompatibleLLMClient(BaseLLMClient):
    """LLM client supporting OpenAI and OpenAI-compatible endpoints (Gemini, Groq, Ollama)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str | None = None,
        timeout_seconds: float = 15.0,
        max_retries: int = 1,
    ) -> None:
        self.model = model
        self.max_retries = max(0, max_retries)
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url or None,
            timeout=timeout_seconds,
            max_retries=0,
        )

    def generate_structured(self, system_prompt: str, user_prompt: str) -> LLMCallResult:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            start = time.perf_counter()
            try:
                response = self._client.chat.completions.create(
                    model=self.model,
                    temperature=0.2,
                    response_format={"type": "json_object"},
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                )
                latency_ms = (time.perf_counter() - start) * 1000.0
                content = response.choices[0].message.content or ""
                usage = response.usage
                return LLMCallResult(
                    content=content,
                    latency_ms=latency_ms,
                    prompt_tokens=int(usage.prompt_tokens) if usage and usage.prompt_tokens else 0,
                    completion_tokens=int(usage.completion_tokens) if usage and usage.completion_tokens else 0,
                    total_tokens=int(usage.total_tokens) if usage and usage.total_tokens else 0,
                )
            except (APITimeoutError, RateLimitError, APIConnectionError) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise LLMClientError(f"Transient LLM error after {attempt + 1} attempts: {exc}") from exc
            except APIStatusError as exc:
                last_exc = exc
                if exc.status_code >= 500 and attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise LLMClientError(f"LLM API error ({exc.status_code}): {exc.message}") from exc
            except Exception as exc:
                raise LLMClientError(f"Unexpected LLM client failure: {exc}") from exc

        raise LLMClientError(f"LLM request failed: {last_exc}")


GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


class GroqLLMClient(OpenAICompatibleLLMClient):
    """Groq LLM client using Groq's OpenAI-compatible chat completions endpoint."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_GROQ_MODEL,
        base_url: str | None = None,
        timeout_seconds: float = 15.0,
        max_retries: int = 1,
    ) -> None:
        super().__init__(
            api_key=api_key,
            model=model,
            base_url=base_url or GROQ_BASE_URL,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
        )


def build_llm_client(settings: Settings) -> BaseLLMClient | None:
    """Instantiate an LLM client from settings, or return None when credentials are absent."""
    provider = settings.llm_provider.strip().lower()
    api_key = settings.resolve_llm_api_key()

    if api_key is not None:
        if provider == "groq":
            return GroqLLMClient(
                api_key=api_key,
                model=settings.llm_model,
                base_url=settings.llm_base_url,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        return OpenAICompatibleLLMClient(
            api_key=api_key,
            model=settings.llm_model,
            base_url=settings.llm_base_url,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )

    # Allow keyless local OpenAI-compatible servers (e.g., Ollama) when base_url is explicit.
    if settings.llm_base_url and provider == "ollama":
        return OpenAICompatibleLLMClient(
            api_key="ollama",
            model=settings.llm_model,
            base_url=settings.llm_base_url,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )

    return None

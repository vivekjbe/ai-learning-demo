"""Structured logging setup with automatic API-key and secret redaction."""

import logging
import re

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_KEY_PREFIX_RE = re.compile(r"\b(gsk_[A-Za-z0-9]{8,}|sk-[A-Za-z0-9_\-]{8,})\b")


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Mask known API keys and Bearer tokens from log messages."""
    masked = _BEARER_RE.sub(r"\1[REDACTED]", text)
    masked = _KEY_PREFIX_RE.sub("[REDACTED]", masked)
    for secret in extra_secrets:
        if secret and len(secret) >= 6:
            masked = masked.replace(secret, "[REDACTED]")
    return masked


class SecretRedactingFilter(logging.Filter):
    """Logging filter that scrubs secrets from formatted log messages."""

    def __init__(self, secrets: tuple[str, ...] = ()) -> None:
        super().__init__()
        self._secrets = tuple(s for s in secrets if s and len(s) >= 6)

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = redact_secrets(message, self._secrets)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging(level: str = "INFO", secrets: tuple[str, ...] = ()) -> None:
    """Configure root logging with secret redaction."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    if not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        root_logger.addHandler(handler)

    redactor = SecretRedactingFilter(secrets=secrets)
    for handler in root_logger.handlers:
        # Avoid stacking duplicate filters across repeated create_app() calls.
        handler.filters = [f for f in handler.filters if not isinstance(f, SecretRedactingFilter)]
        handler.addFilter(redactor)

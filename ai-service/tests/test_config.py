from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.mark.parametrize(
    "model",
    ["llama3.1:8b", "qwen2.5:7b", "gemma:2b", "phi3", "dowolny-model"],
)
def test_any_model_is_accepted_at_settings_level(model: str) -> None:
    """Without an allowlist the settings accept any model; capability is checked at startup."""
    assert Settings(ollama_model=model).ollama_model == model


def test_smtp_credentials_without_tls_are_rejected() -> None:
    """SMTP credentials without TLS are rejected so they don't go out in plaintext."""
    with pytest.raises(ValidationError):
        Settings(smtp_username="user", smtp_password="pass")


@pytest.mark.parametrize(
    ("smtp_start_tls", "smtp_use_tls"),
    [(True, False), (False, True)],
)
def test_smtp_credentials_with_tls_are_accepted(smtp_start_tls: bool, smtp_use_tls: bool) -> None:
    """The same credentials pass when START_TLS or TLS is enabled."""
    settings = Settings(
        smtp_username="user",
        smtp_password="pass",
        smtp_start_tls=smtp_start_tls,
        smtp_use_tls=smtp_use_tls,
    )
    assert settings.smtp_username == "user"
    assert settings.smtp_start_tls is smtp_start_tls
    assert settings.smtp_use_tls is smtp_use_tls


@pytest.mark.parametrize(
    ("ollama_timeout", "agent_timeout"),
    [(120.0, 110.0), (100.0, 100.0), (45.0, 50.0)],
)
def test_agent_timeout_not_exceeding_model_call_is_rejected(
    ollama_timeout: float, agent_timeout: float
) -> None:
    """AGENT_TIMEOUT ≤ 2 × OLLAMA_TIMEOUT fails — the outer ceiling must cover ≥2 model calls."""
    with pytest.raises(ValidationError):
        Settings(ollama_timeout=ollama_timeout, agent_timeout=agent_timeout)


def test_agent_timeout_above_model_call_is_accepted() -> None:
    """A correct hierarchy (agent > ollama) passes startup validation."""
    settings = Settings(ollama_timeout=45.0, agent_timeout=100.0)
    assert settings.agent_timeout > settings.ollama_timeout


@pytest.mark.parametrize(
    ("agent_timeout", "smtp_timeout", "ai_service_timeout"),
    [(100.0, 30.0, 130.0), (100.0, 15.0, 115.0), (120.0, 15.0, 130.0)],
)
def test_agent_plus_smtp_reaching_ai_service_timeout_is_rejected(
    agent_timeout: float, smtp_timeout: float, ai_service_timeout: float
) -> None:
    with pytest.raises(ValidationError):
        Settings(
            agent_timeout=agent_timeout,
            smtp_timeout=smtp_timeout,
            ai_service_timeout=ai_service_timeout,
        )


def test_agent_plus_smtp_below_ai_service_timeout_is_accepted() -> None:
    settings = Settings(agent_timeout=100.0, smtp_timeout=15.0, ai_service_timeout=130.0)
    assert settings.agent_timeout + settings.smtp_timeout < settings.ai_service_timeout


def test_empty_token_is_rejected() -> None:
    """Empty AI_SERVICE_TOKEN fails startup (fail-closed) — no service with an open /route."""
    with pytest.raises(ValidationError):
        Settings(ai_service_token="")

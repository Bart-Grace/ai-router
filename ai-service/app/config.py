from __future__ import annotations

from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    mail_domain: str = "local.com"
    mail_from: str = "AI Router <router@local.com>"
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_start_tls: bool = False
    smtp_use_tls: bool = False
    smtp_timeout: float = 15.0

    ollama_base_url: str = "http://ollama:11434/v1"
    ollama_model: str = "llama3.1:8b"
    ollama_timeout: float = 45.0

    agent_timeout: float = 100.0
    agent_trace: bool = True

    ai_service_timeout: float = 130.0

    ai_service_token: str = ""

    app_env: Literal["local", "production"] = "local"
    route_rate_limit: str = "30/minute"

    @model_validator(mode="after")
    def _smtp_credentials_require_tls(self) -> Settings:
        if (self.smtp_username or self.smtp_password) and not (
            self.smtp_start_tls or self.smtp_use_tls
        ):
            raise ValueError(
                "SMTP_USERNAME/SMTP_PASSWORD provided without encryption. "
                "Set SMTP_START_TLS=true or SMTP_USE_TLS=true "
                "to avoid sending credentials in plain text."
            )
        return self

    @model_validator(mode="after")
    def _agent_timeout_covers_model_calls(self) -> Settings:
        if self.agent_timeout <= 2 * self.ollama_timeout:
            raise ValueError(
                "AGENT_TIMEOUT must be greater than 2 × OLLAMA_TIMEOUT — it is the "
                "wall-clock ceiling for the whole agent run, and the happy path makes "
                "≥2 model calls. Otherwise the outer timeout would cut off a working "
                "agent and fall back to keywords before the per-call httpx timeout "
                "gets a chance to fire."
            )
        return self

    @model_validator(mode="after")
    def _gateway_timeout_covers_agent_and_smtp(self) -> Settings:
        if self.agent_timeout + self.smtp_timeout >= self.ai_service_timeout:
            raise ValueError(
                "AGENT_TIMEOUT + SMTP_TIMEOUT must be less than AI_SERVICE_TIMEOUT — "
                "otherwise the gateway would drop the HTTP connection mid-send, the job "
                "would fail, and the sweeper retry could duplicate the e-mail."
            )
        return self

    @model_validator(mode="after")
    def _auth_token_required(self) -> Settings:
        if not self.ai_service_token:
            raise ValueError(
                "AI_SERVICE_TOKEN is empty. /route is token-protected — set "
                "AI_SERVICE_TOKEN; the service will not start without it (fail-closed)."
            )
        return self


settings = Settings()

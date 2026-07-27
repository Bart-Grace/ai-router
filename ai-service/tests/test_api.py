from __future__ import annotations

import logging
import subprocess
import sys
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.agent.router import router_agent
from app.api.ratelimit import limiter
from app.config import settings
from app.domain.department import Department
from app.main import app
from tests.conftest import decision_model


def test_healthz() -> None:
    with TestClient(app) as client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_route_returns_outcome(
    monkeypatch: pytest.MonkeyPatch, sent_emails: list[dict[str, Any]]
) -> None:
    """Happy path over HTTP — checks the full response JSON and that exactly one email went out."""
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")
    model = decision_model(department=Department.KADRY, subject="[KADRY] Wniosek urlopowy")

    with router_agent.override(model=model), TestClient(app) as client:
        response = client.post(
            "/api/v1/route",
            json={"sender_email": "jan@firma.pl", "message": "Wniosek o urlop"},
            headers={"X-Internal-Token": "s3cret"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "department": "kadry",
        "routed_to": "kadry@example.com",
        "reply_to": "jan@firma.pl",
        "subject": "[KADRY] Wniosek urlopowy",
        "routing_path": "agent",
        "delivery_status": "delivered",
        "message_id": "<test-message-id@local.com>",
    }
    assert len(sent_emails) == 1


def test_invalid_sender_address_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """A sender that is not an email address gets a 422 from request validation."""
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/route",
            json={"sender_email": "to-nie-email", "message": "cokolwiek"},
            headers={"X-Internal-Token": "s3cret"},
        )

    assert response.status_code == 422


def test_empty_message_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty message body → 422, the request goes no further."""
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/route",
            json={"sender_email": "jan@firma.pl", "message": ""},
            headers={"X-Internal-Token": "s3cret"},
        )

    assert response.status_code == 422


def test_route_rejects_missing_token_when_configured(
    monkeypatch: pytest.MonkeyPatch, sent_emails: list[dict[str, Any]]
) -> None:
    """Token configured but the request has no header → 401 and no email goes out."""
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/route",
            json={"sender_email": "jan@firma.pl", "message": "Wniosek o urlop"},
        )

    assert response.status_code == 401
    assert sent_emails == []


def test_route_rejects_wrong_token_when_configured(
    monkeypatch: pytest.MonkeyPatch, sent_emails: list[dict[str, Any]]
) -> None:
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/route",
            json={"sender_email": "jan@firma.pl", "message": "Wniosek o urlop"},
            headers={"X-Internal-Token": "zly-token"},
        )

    assert response.status_code == 401
    assert sent_emails == []


def test_route_accepts_valid_token_when_configured(
    monkeypatch: pytest.MonkeyPatch, sent_emails: list[dict[str, Any]]
) -> None:
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")
    model = decision_model(department=Department.KADRY, subject="[KADRY] Wniosek urlopowy")

    with router_agent.override(model=model), TestClient(app) as client:
        response = client.post(
            "/api/v1/route",
            json={"sender_email": "jan@firma.pl", "message": "Wniosek o urlop"},
            headers={"X-Internal-Token": "s3cret"},
        )

    assert response.status_code == 200
    assert response.json()["routed_to"] == "kadry@example.com"
    assert len(sent_emails) == 1


def test_route_closed_when_token_not_configured(
    monkeypatch: pytest.MonkeyPatch, sent_emails: list[dict[str, Any]]
) -> None:
    """Empty token in config = fail-closed: endpoint rejects requests (401), never opens up."""
    monkeypatch.setattr(settings, "ai_service_token", "")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/route",
            json={"sender_email": "jan@firma.pl", "message": "Wniosek o urlop"},
        )

    assert response.status_code == 401
    assert len(sent_emails) == 0


def test_healthz_open_even_when_token_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")

    with TestClient(app) as client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_lifespan_warns_when_model_lacks_tools(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A model without the 'tools' capability → a warning at startup, but the app still comes up."""

    async def _no_tools(*args: Any, **kwargs: Any) -> bool:
        return False

    monkeypatch.setattr("app.main.supports_tools", _no_tools)

    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert "routing_path=fallback" in caplog.text


@pytest.mark.parametrize(
    "payload",
    [
        {"sender_email": "jan@firma.pl", "message": "x" * 10_001},
        {"message": "brak nadawcy"},
        {"sender_email": "jan@firma.pl"},
    ],
)
def test_route_rejects_malformed_payload(
    monkeypatch: pytest.MonkeyPatch, payload: dict[str, str]
) -> None:
    """An overly long message and missing required fields → 422 from request validation."""
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/route",
            json=payload,
            headers={"X-Internal-Token": "s3cret"},
        )

    assert response.status_code == 422


def test_docs_served_in_local_env() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/docs").status_code == 200
        assert client.get("/api/v1/openapi.json").status_code == 200


def test_route_is_rate_limited_after_limit(
    monkeypatch: pytest.MonkeyPatch, sent_emails: list[dict[str, Any]]
) -> None:
    """Once the limit is exceeded, the next request to /route gets a 429."""
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")
    monkeypatch.setattr(settings, "route_rate_limit", "2/minute")
    monkeypatch.setattr(limiter, "enabled", True)
    model = decision_model(department=Department.IT, subject="[IT] Drukarka")

    payload = {"sender_email": "jan@firma.pl", "message": "Nie działa drukarka"}
    headers = {"X-Internal-Token": "s3cret"}

    with router_agent.override(model=model), TestClient(app) as client:
        first = client.post("/api/v1/route", json=payload, headers=headers)
        second = client.post("/api/v1/route", json=payload, headers=headers)
        third = client.post("/api/v1/route", json=payload, headers=headers)

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert third.json() == {"error": "Rate limit exceeded: 2 per 1 minute"}


def test_route_rate_limit_is_one_shared_bucket_across_client_ips(
    monkeypatch: pytest.MonkeyPatch, sent_emails: list[dict[str, Any]]
) -> None:
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")
    monkeypatch.setattr(settings, "route_rate_limit", "1/minute")
    monkeypatch.setattr(limiter, "enabled", True)
    model = decision_model(department=Department.IT, subject="[IT] Drukarka")

    payload = {"sender_email": "jan@firma.pl", "message": "Nie działa drukarka"}
    headers = {"X-Internal-Token": "s3cret"}

    with router_agent.override(model=model):
        with TestClient(app, client=("10.0.0.1", 11111)) as first_client:
            first = first_client.post("/api/v1/route", json=payload, headers=headers)
        with TestClient(app, client=("10.0.0.2", 22222)) as second_client:
            second = second_client.post("/api/v1/route", json=payload, headers=headers)

    assert first.status_code == 200
    assert second.status_code == 429
    assert len(sent_emails) == 1


def test_docs_disabled_outside_local_env() -> None:
    """Outside 'local', docs and openapi are disabled (openapi_url=None → 404)."""
    code = (
        "import os;"
        "os.environ['APP_ENV'] = 'production';"
        "os.environ['AI_SERVICE_TOKEN'] = 't';"
        "import app.main as m;"
        "assert m.app.openapi_url is None, m.app.openapi_url;"
        "assert m.app.docs_url is None, m.app.docs_url;"
        "print('OK')"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout

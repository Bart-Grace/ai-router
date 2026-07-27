from __future__ import annotations

import asyncio
from email.message import EmailMessage
from typing import Any

import aiosmtplib
import pytest

from app.config import settings
from app.domain.department import Department
from app.services.mail import MailDeliveryError, compose_message, send_department_email

SENDER = "jan.kowalski@firma.pl"


def _compose(subject: str = "[IT] Awaria", message_body: str = "Treść zgłoszenia") -> EmailMessage:
    return compose_message(
        department=Department.IT,
        sender_email=SENDER,
        subject=subject,
        message_body=message_body,
    )


def test_headers_point_to_department_and_reply_to_reporter() -> None:
    """To goes to the department address, Reply-To to the ticket sender, and Message-ID is set."""
    msg = _compose()
    assert msg["To"] == "it@example.com"
    assert msg["Reply-To"] == SENDER
    assert msg["Message-ID"]


def test_from_and_date_headers_are_populated() -> None:
    msg = _compose()
    assert msg["From"] == settings.mail_from
    assert msg["Date"]


def test_user_content_is_escaped_in_html_part() -> None:
    """Ticket content is data — in the HTML it must not become markup."""
    msg = _compose(message_body="<script>alert(1)</script>")

    html_part = msg.get_body(preferencelist=("html",))
    text_part = msg.get_body(preferencelist=("plain",))
    assert html_part is not None
    assert text_part is not None
    html = html_part.get_content()
    text = text_part.get_content()

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<script>alert(1)</script>" in text


def test_sender_and_department_render_into_body() -> None:
    """Sender address and department name land in the mail body — both in html and text parts."""
    msg = compose_message(
        department=Department.KADRY,
        sender_email=SENDER,
        subject="[KADRY] Wniosek",
        message_body="Treść zgłoszenia",
    )

    html_part = msg.get_body(preferencelist=("html",))
    text_part = msg.get_body(preferencelist=("plain",))
    assert html_part is not None
    assert text_part is not None
    html = html_part.get_content()
    text = text_part.get_content()

    for part in (html, text):
        assert SENDER in part
        assert Department.KADRY.value in part


async def test_send_department_email_wires_settings_to_aiosmtplib(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sending passes the SMTP settings from config to aiosmtplib and returns the Message-ID."""
    captured: dict[str, Any] = {}

    async def fake_send(message: EmailMessage, **kwargs: Any) -> None:
        captured["message"] = message
        captured["kwargs"] = kwargs

    monkeypatch.setattr("app.services.mail.aiosmtplib.send", fake_send)
    monkeypatch.setattr(settings, "smtp_username", "")
    monkeypatch.setattr(settings, "smtp_password", "")

    message_id = await send_department_email(
        department=Department.IT,
        sender_email=SENDER,
        subject="[IT] Awaria",
        message_body="Treść zgłoszenia",
    )

    kwargs = captured["kwargs"]
    assert kwargs["hostname"] == settings.smtp_host
    assert kwargs["port"] == settings.smtp_port
    assert kwargs["username"] is None
    assert kwargs["password"] is None
    assert kwargs["start_tls"] == settings.smtp_start_tls
    assert kwargs["use_tls"] == settings.smtp_use_tls
    assert kwargs["timeout"] == settings.smtp_timeout
    assert message_id == captured["message"]["Message-ID"]


async def test_send_department_email_wraps_smtp_error_in_mail_delivery_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_send(message: EmailMessage, **kwargs: Any) -> None:
        raise aiosmtplib.SMTPException("connection lost")

    monkeypatch.setattr("app.services.mail.aiosmtplib.send", failing_send)

    with pytest.raises(MailDeliveryError, match="connection lost"):
        await send_department_email(
            department=Department.IT,
            sender_email=SENDER,
            subject="[IT] Awaria",
            message_body="Treść zgłoszenia",
        )


async def test_send_department_email_times_out_when_smtp_hangs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def hanging_send(message: EmailMessage, **kwargs: Any) -> None:
        await asyncio.sleep(5)

    monkeypatch.setattr("app.services.mail.aiosmtplib.send", hanging_send)
    monkeypatch.setattr(settings, "smtp_timeout", 0.05)

    with pytest.raises(MailDeliveryError, match="SMTP_TIMEOUT"):
        await send_department_email(
            department=Department.IT,
            sender_email=SENDER,
            subject="[IT] Awaria",
            message_body="Treść zgłoszenia",
        )


async def test_send_department_email_forwards_credentials_when_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Configured SMTP credentials (with TLS enabled) reach aiosmtplib 1:1, not as None."""
    captured: dict[str, Any] = {}

    async def fake_send(message: EmailMessage, **kwargs: Any) -> None:
        captured["kwargs"] = kwargs

    monkeypatch.setattr("app.services.mail.aiosmtplib.send", fake_send)
    monkeypatch.setattr(settings, "smtp_username", "smtp-user")
    monkeypatch.setattr(settings, "smtp_password", "smtp-pass")
    monkeypatch.setattr(settings, "smtp_start_tls", True)

    await send_department_email(
        department=Department.IT,
        sender_email=SENDER,
        subject="[IT] Awaria",
        message_body="Treść zgłoszenia",
    )

    kwargs = captured["kwargs"]
    assert kwargs["username"] == "smtp-user"
    assert kwargs["password"] == "smtp-pass"
    assert kwargs["start_tls"] is True

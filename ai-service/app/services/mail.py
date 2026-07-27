from __future__ import annotations

import asyncio
import logging
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import NamedTuple

import aiosmtplib

from app.config import settings
from app.core.templates import render_template
from app.domain.department import Department
from app.domain.emails import email_for

logger = logging.getLogger(__name__)


class MailDeliveryError(Exception):
    pass


TEMPLATE_TXT = "email/notification.txt.j2"
TEMPLATE_HTML = "email/notification.html.j2"


class RenderedEmail(NamedTuple):
    text: str
    html: str


def render_email(context: dict[str, str]) -> RenderedEmail:
    return RenderedEmail(
        text=render_template(TEMPLATE_TXT, **context),
        html=render_template(TEMPLATE_HTML, **context),
    )


def compose_message(
    *,
    department: Department,
    sender_email: str,
    subject: str,
    message_body: str,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = email_for(department)
    msg["Reply-To"] = sender_email
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=settings.mail_domain)

    context = {
        "sender_email": sender_email,
        "department": department.value,
        "message": message_body,
    }
    rendered = render_email(context)

    msg.set_content(rendered.text)

    msg.add_alternative(rendered.html, subtype="html")

    return msg


async def send_department_email(
    *,
    department: Department,
    sender_email: str,
    subject: str,
    message_body: str,
) -> str:
    msg = compose_message(
        department=department,
        sender_email=sender_email,
        subject=subject,
        message_body=message_body,
    )

    try:
        async with asyncio.timeout(settings.smtp_timeout):
            await aiosmtplib.send(
                msg,
                hostname=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_username or None,
                password=settings.smtp_password or None,
                start_tls=settings.smtp_start_tls,
                use_tls=settings.smtp_use_tls,
                timeout=settings.smtp_timeout,
            )
    except TimeoutError as exc:
        raise MailDeliveryError(
            f"exceeded SMTP_TIMEOUT={settings.smtp_timeout}s while sending the e-mail"
        ) from exc
    except (aiosmtplib.SMTPException, OSError) as exc:
        raise MailDeliveryError(str(exc)) from exc

    return str(msg["Message-ID"])

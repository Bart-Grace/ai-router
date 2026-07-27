from __future__ import annotations

from app.domain.department import Department
from app.domain.routing import RoutingDecision

_KEYWORDS: tuple[tuple[Department, tuple[str, ...]], ...] = (
    (
        Department.IT,
        (
            "komputer",
            "laptop",
            "hasł",
            "hasl",
            "sieć",
            "siec",
            "drukark",
            "konto",
            "system",
            "aplikacj",
            "błąd",
            "blad",
        ),
    ),
    (
        Department.KADRY,
        ("urlop", "l4", "zwolnien", "umow", "wypłat", "wyplat", "pensj", "czas pracy"),
    ),
    (
        Department.HUMAN_RESOURCES,
        ("rekrutac", "benefit", "onboarding", "pracownicz", "cv"),
    ),
    (
        Department.HELP_DESK,
        ("pomoc", "wsparci", "jak ", "prośb", "prosb"),
    ),
)


def keyword_backstop(message: str) -> Department:
    low = message.lower()
    for department, needles in _KEYWORDS:
        if any(needle in low for needle in needles):
            return department
    return Department.OTHER


def fallback_decision(message: str) -> RoutingDecision:
    department = keyword_backstop(message)
    return RoutingDecision(
        department=department,
        subject=f"[{department.value.upper()}] Zgłoszenie (fallback)",
    )

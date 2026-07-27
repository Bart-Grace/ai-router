from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.domain.department import Department
from app.domain.emails import DEPARTMENT_DESCRIPTIONS, DEPARTMENT_EMAILS
from app.domain.keywords import fallback_decision, keyword_backstop
from app.domain.routing import MAX_SUBJECT_LENGTH, RoutingDecision


@pytest.mark.parametrize("department", list(Department))
def test_every_department_has_address_and_description(department: Department) -> None:
    """Each enum department has an address and a description — else routing or the prompt drifts."""
    assert department in DEPARTMENT_EMAILS
    assert department in DEPARTMENT_DESCRIPTIONS


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Nie mogę się zalogować, zapomniałem hasła", Department.IT),
        ("Prośba o reset hasła do systemu", Department.IT),
        ("Składam wniosek o urlop wypoczynkowy", Department.KADRY),
        ("Pytanie o benefity dla nowego pracownika", Department.HUMAN_RESOURCES),
        ("Jak wypełnić formularz delegacji?", Department.HELP_DESK),
        ("Dzień dobry, miłego dnia życzę", Department.OTHER),
    ],
)
def test_keyword_backstop_classifies(message: str, expected: Department) -> None:
    """Typical sentences land in the right department; the last case falls back to 'other'."""
    assert keyword_backstop(message) is expected


def test_rule_order_gives_it_priority_over_help_desk() -> None:
    """When both IT and help-desk keywords match, rule order decides — IT wins."""
    assert keyword_backstop("Potrzebuję pomocy, komputer się nie uruchamia") is Department.IT


def test_fallback_decision_has_correct_subject() -> None:
    """The fallback builds the subject in the format [DEPARTMENT] Zgłoszenie (fallback)."""
    decision = fallback_decision("Nie działa mi laptop")
    assert decision.department is Department.IT
    assert decision.subject == "[IT] Zgłoszenie (fallback)"


def test_subject_is_normalized_to_single_line() -> None:
    decision = RoutingDecision(
        department=Department.IT,
        subject="  [IT]  awaria\nBcc: attacker@evil.com  ",
    )
    assert decision.subject == "[IT] awaria Bcc: attacker@evil.com"


def test_subject_is_truncated() -> None:
    """An overly long subject is trimmed to the MAX_SUBJECT_LENGTH limit."""
    decision = RoutingDecision(department=Department.IT, subject="x" * 500)
    assert len(decision.subject) == MAX_SUBJECT_LENGTH


@pytest.mark.parametrize("subject", ["", "   ", "\n\t"])
def test_empty_subject_is_rejected(subject: str) -> None:
    """An empty or whitespace-only subject does not pass validation."""
    with pytest.raises(ValidationError):
        RoutingDecision(department=Department.IT, subject=subject)


def test_department_outside_enum_is_rejected() -> None:
    """A department value outside the enum is rejected already at model validation."""
    with pytest.raises(ValidationError):
        # deliberately a value outside the enum — we test validation at runtime
        RoutingDecision(department="ksiegowosc", subject="[X] test")  # type: ignore[arg-type]

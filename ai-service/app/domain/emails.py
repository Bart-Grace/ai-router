from __future__ import annotations

from app.domain.department import Department

DEPARTMENT_EMAILS: dict[Department, str] = {
    Department.HUMAN_RESOURCES: "human-resources@example.com",
    Department.HELP_DESK: "help-desk@example.com",
    Department.IT: "it@example.com",
    Department.KADRY: "kadry@example.com",
    Department.OTHER: "other@example.com",
}

DEPARTMENT_DESCRIPTIONS: dict[Department, str] = {
    Department.HUMAN_RESOURCES: "rekrutacja, onboarding, benefity, HR ogólne",
    Department.HELP_DESK: 'ogólne wsparcie użytkownika, pytania "jak zrobić X"',
    Department.IT: "awarie sprzętu/oprogramowania, konta, sieć, hasła, dostępy",
    Department.KADRY: "urlopy, L4, umowy, płace, ewidencja czasu pracy",
    Department.OTHER: "cokolwiek, co nie pasuje jednoznacznie wyżej (fallback)",
}


def email_for(department: Department) -> str:
    return DEPARTMENT_EMAILS[department]

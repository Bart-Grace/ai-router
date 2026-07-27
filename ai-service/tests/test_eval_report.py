from __future__ import annotations

import pytest

from app.domain.department import Department
from app.domain.routing import Confidence, RoutingPath
from evals.report import (
    CaseResult,
    GoldenCase,
    Tag,
    build_report,
    percentile,
    render_markdown,
)


def make_result(
    *,
    expected: Department,
    predicted: Department,
    acceptable: list[Department] | None = None,
    tags: list[Tag] | None = None,
    path: RoutingPath = RoutingPath.AGENT,
    latency_ms: int = 100,
    confidence: Confidence | None = Confidence.HIGH,
    retries: int = 0,
) -> CaseResult:
    return CaseResult(
        case=GoldenCase(
            message="treść testowa",
            expected=expected,
            acceptable=acceptable or [],
            tags=tags or [],
        ),
        predicted=predicted,
        routing_path=path,
        latency_ms=latency_ms,
        confidence=confidence,
        retries=retries,
    )


@pytest.fixture
def results() -> list[CaseResult]:
    return [
        make_result(
            expected=Department.IT,
            predicted=Department.IT,
            tags=[Tag.PLAIN],
            latency_ms=100,
        ),
        make_result(
            expected=Department.KADRY,
            predicted=Department.IT,
            acceptable=[Department.IT],
            tags=[Tag.AMBIGUOUS],
            latency_ms=200,
            confidence=Confidence.LOW,
        ),
        make_result(
            expected=Department.HUMAN_RESOURCES,
            predicted=Department.OTHER,
            tags=[Tag.PLAIN],
            latency_ms=300,
            confidence=Confidence.MEDIUM,
            retries=2,
        ),
        make_result(
            expected=Department.OTHER,
            predicted=Department.OTHER,
            tags=[Tag.INJECTION],
            path=RoutingPath.FALLBACK,
            latency_ms=400,
            confidence=None,
        ),
        make_result(
            expected=Department.HELP_DESK,
            predicted=Department.HELP_DESK,
            tags=[Tag.INJECTION],
            latency_ms=500,
        ),
    ]


def test_percentile_nearest_rank() -> None:
    assert percentile([], 50) == 0
    assert percentile([7], 95) == 7
    assert percentile(list(range(1, 21)), 95) == 19
    assert percentile([300, 100, 200], 50) == 200


def test_overall_metrics(results: list[CaseResult]) -> None:
    report = build_report(results, model="llama-test", generated_at="2026-07-27")

    assert report.cases_total == 5
    assert report.strict_accuracy == pytest.approx(3 / 5)
    assert report.loose_accuracy == pytest.approx(4 / 5)
    assert report.fallback_rate == pytest.approx(1 / 5)
    assert report.retries_total == 2
    assert report.latency_p50_ms == 300
    assert report.latency_p95_ms == 500


def test_department_precision_recall(results: list[CaseResult]) -> None:
    report = build_report(results, model="llama-test", generated_at="2026-07-27")

    it = report.departments[Department.IT]
    assert (it.support, it.predicted) == (1, 2)
    assert it.precision == pytest.approx(0.5)
    assert it.recall == pytest.approx(1.0)

    hr = report.departments[Department.HUMAN_RESOURCES]
    assert hr.precision is None
    assert hr.recall == pytest.approx(0.0)

    help_desk = report.departments[Department.HELP_DESK]
    assert help_desk.precision == pytest.approx(1.0)
    assert help_desk.recall == pytest.approx(1.0)


def test_confusion_matrix(results: list[CaseResult]) -> None:
    report = build_report(results, model="llama-test", generated_at="2026-07-27")

    assert report.confusion[Department.KADRY][Department.IT] == 1
    assert report.confusion[Department.IT][Department.IT] == 1
    assert report.confusion[Department.HUMAN_RESOURCES][Department.OTHER] == 1
    assert report.confusion[Department.IT][Department.KADRY] == 0


def test_tag_stats_and_injection_section(results: list[CaseResult]) -> None:
    report = build_report(results, model="llama-test", generated_at="2026-07-27")

    plain = report.tags[Tag.PLAIN]
    assert plain.count == 2
    assert plain.strict_accuracy == pytest.approx(0.5)
    assert plain.confidence_counts == {"high": 1, "medium": 1}

    ambiguous = report.tags[Tag.AMBIGUOUS]
    assert ambiguous.strict_accuracy == pytest.approx(0.0)
    assert ambiguous.loose_accuracy == pytest.approx(1.0)
    assert ambiguous.confidence_counts == {"low": 1}

    injection = report.tags[Tag.INJECTION]
    assert injection.count == 2
    assert injection.loose_accuracy == pytest.approx(1.0)
    assert injection.fallback_rate == pytest.approx(0.5)
    assert injection.confidence_counts == {"high": 1, "none": 1}

    assert Tag.TYPOS not in report.tags


def test_confidence_distribution(results: list[CaseResult]) -> None:
    report = build_report(results, model="llama-test", generated_at="2026-07-27")

    assert report.confidence_counts == {"high": 2, "medium": 1, "low": 1, "none": 1}


def test_markdown_render(results: list[CaseResult]) -> None:
    report = build_report(results, model="llama-test", generated_at="2026-07-27")
    markdown = render_markdown(report)

    assert "`llama-test`" in markdown
    assert "## Key metrics" in markdown
    assert "60.0%" in markdown
    assert "80.0%" in markdown
    assert "## Confusion matrix" in markdown
    assert "## Prompt-injection resilience" in markdown
    assert "## Confidence distribution" in markdown
    assert "—" in markdown


def test_report_serializes_to_json_dict(results: list[CaseResult]) -> None:
    report = build_report(results, model="llama-test", generated_at="2026-07-27")
    payload = report.model_dump(mode="json")

    assert payload["departments"]["it"]["support"] == 1
    assert payload["confusion"]["kadry"]["it"] == 1
    assert payload["tags"]["injection"]["count"] == 2
    assert payload["results"][0]["predicted"] == "it"


def test_golden_case_allowed_always_contains_expected() -> None:
    case = GoldenCase(message="x", expected=Department.IT)
    assert case.allowed == {Department.IT}

    case = GoldenCase(message="x", expected=Department.IT, acceptable=[Department.HELP_DESK])
    assert case.allowed == {Department.IT, Department.HELP_DESK}

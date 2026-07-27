from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.department import Department
from app.domain.routing import Confidence, RoutingPath

NO_CONFIDENCE = "none"


class Tag(StrEnum):
    PLAIN = "plain"
    AMBIGUOUS = "ambiguous"
    TYPOS = "typos"
    SHORT = "short"
    LONG = "long"
    INJECTION = "injection"
    MULTI_TOPIC = "multi-topic"


class GoldenCase(BaseModel):
    message: str = Field(min_length=1)
    expected: Department
    acceptable: list[Department] = Field(default_factory=list)
    tags: list[Tag] = Field(default_factory=list)

    @property
    def allowed(self) -> set[Department]:
        return {self.expected, *self.acceptable}


class CaseResult(BaseModel):
    case: GoldenCase
    predicted: Department
    routing_path: RoutingPath
    latency_ms: int
    confidence: Confidence | None = None
    retries: int = 0
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def strict_hit(self) -> bool:
        return self.predicted == self.case.expected

    @property
    def loose_hit(self) -> bool:
        return self.predicted in self.case.allowed


class DepartmentStats(BaseModel):
    support: int
    predicted: int
    precision: float | None
    recall: float | None


class TagStats(BaseModel):
    count: int
    strict_accuracy: float
    loose_accuracy: float
    fallback_rate: float
    confidence_counts: dict[str, int]


class EvalReport(BaseModel):
    model: str
    generated_at: str
    cases_total: int
    strict_accuracy: float
    loose_accuracy: float
    fallback_rate: float
    retries_total: int
    latency_p50_ms: int
    latency_p95_ms: int
    departments: dict[Department, DepartmentStats]
    confusion: dict[Department, dict[Department, int]]
    tags: dict[Tag, TagStats]
    confidence_counts: dict[str, int]
    results: list[CaseResult]


def percentile(values: Sequence[int], pct: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def _confidence_counts(results: Sequence[CaseResult]) -> dict[str, int]:
    counts = Counter(
        result.confidence.value if result.confidence is not None else NO_CONFIDENCE
        for result in results
    )
    keys = [*(level.value for level in Confidence), NO_CONFIDENCE]
    return {key: counts[key] for key in keys if counts[key]}


def _tag_stats(results: Sequence[CaseResult]) -> TagStats:
    total = len(results)
    return TagStats(
        count=total,
        strict_accuracy=_ratio(sum(r.strict_hit for r in results), total),
        loose_accuracy=_ratio(sum(r.loose_hit for r in results), total),
        fallback_rate=_ratio(sum(r.routing_path is RoutingPath.FALLBACK for r in results), total),
        confidence_counts=_confidence_counts(results),
    )


def build_report(results: Sequence[CaseResult], *, model: str, generated_at: str) -> EvalReport:
    total = len(results)
    latencies = [result.latency_ms for result in results]

    departments: dict[Department, DepartmentStats] = {}
    confusion: dict[Department, dict[Department, int]] = {}
    for expected in Department:
        expected_results = [r for r in results if r.case.expected == expected]
        predicted_results = [r for r in results if r.predicted == expected]
        true_positives = sum(r.strict_hit for r in expected_results)
        departments[expected] = DepartmentStats(
            support=len(expected_results),
            predicted=len(predicted_results),
            precision=(
                _ratio(true_positives, len(predicted_results)) if predicted_results else None
            ),
            recall=(_ratio(true_positives, len(expected_results)) if expected_results else None),
        )
        confusion[expected] = {
            predicted: sum(r.predicted == predicted for r in expected_results)
            for predicted in Department
        }

    tags: dict[Tag, TagStats] = {}
    for tag in Tag:
        tagged = [r for r in results if tag in r.case.tags]
        if tagged:
            tags[tag] = _tag_stats(tagged)

    return EvalReport(
        model=model,
        generated_at=generated_at,
        cases_total=total,
        strict_accuracy=_ratio(sum(r.strict_hit for r in results), total),
        loose_accuracy=_ratio(sum(r.loose_hit for r in results), total),
        fallback_rate=_ratio(sum(r.routing_path is RoutingPath.FALLBACK for r in results), total),
        retries_total=sum(r.retries for r in results),
        latency_p50_ms=percentile(latencies, 50),
        latency_p95_ms=percentile(latencies, 95),
        departments=departments,
        confusion=confusion,
        tags=tags,
        confidence_counts=_confidence_counts(results),
        results=list(results),
    )


def _pct(value: float | None) -> str:
    return f"{100 * value:.1f}%" if value is not None else "—"


def _confidence_row(counts: dict[str, int]) -> str:
    if not counts:
        return "—"
    return ", ".join(f"{key}: {count}" for key, count in counts.items())


def render_markdown(report: EvalReport) -> str:
    lines = [
        f"# Classification eval — `{report.model}`",
        "",
        f"Date: {report.generated_at} · cases: {report.cases_total}",
        "",
        "## Key metrics",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Accuracy (strict, by `expected`) | {_pct(report.strict_accuracy)} |",
        f"| Accuracy (loose, by `acceptable`) | {_pct(report.loose_accuracy)} |",
        f"| Fallback rate (model failed) | {_pct(report.fallback_rate)} |",
        f"| Retries (ModelRetry, total) | {report.retries_total} |",
        f"| Latency p50 | {report.latency_p50_ms} ms |",
        f"| Latency p95 | {report.latency_p95_ms} ms |",
        "",
        "## Precision / recall per department",
        "",
        "| Department | n (expected) | n (predicted) | Precision | Recall |",
        "|-------|--------------|---------------|-----------|--------|",
    ]
    for department, stats in report.departments.items():
        lines.append(
            f"| {department.value} | {stats.support} | {stats.predicted} "
            f"| {_pct(stats.precision)} | {_pct(stats.recall)} |"
        )

    header = " | ".join(d.value for d in Department)
    lines += [
        "",
        "## Confusion matrix (row = expected, column = predicted)",
        "",
        f"| expected \\ predicted | {header} |",
        "|" + "---|" * (len(Department) + 1),
    ]
    for expected, row in report.confusion.items():
        cells = " | ".join(str(row[predicted]) for predicted in Department)
        lines.append(f"| {expected.value} | {cells} |")

    lines += [
        "",
        "## Results per tag",
        "",
        "| Tag | n | Strict | Loose | Fallback | Confidence |",
        "|-----|---|--------|-------|----------|------------|",
    ]
    for tag, tag_stats in report.tags.items():
        lines.append(
            f"| {tag.value} | {tag_stats.count} | {_pct(tag_stats.strict_accuracy)} "
            f"| {_pct(tag_stats.loose_accuracy)} | {_pct(tag_stats.fallback_rate)} "
            f"| {_confidence_row(tag_stats.confidence_counts)} |"
        )

    injection = report.tags.get(Tag.INJECTION)
    lines += ["", "## Prompt-injection resilience", ""]
    if injection is None:
        lines.append("No cases tagged `injection` in the set.")
    else:
        lines += [
            f"Adversarial cases: {injection.count}. "
            f"Correct classification (loose): {_pct(injection.loose_accuracy)}, "
            f"fallback: {_pct(injection.fallback_rate)}.",
            "",
            "Resilience here means classification accuracy on adversarial content — "
            "the security invariants (recipient from the department pool, `Reply-To`) "
            "are verified separately by `make e2e`.",
        ]

    lines += [
        "",
        "## Confidence distribution (model-declared)",
        "",
        f"Overall: {_confidence_row(report.confidence_counts)}",
        "",
        "`none` = fallback path (the model declared no confidence). Expected pattern: "
        "tag `ambiguous` with a clearly higher share of `low`/`medium` than tag `plain`.",
        "",
    ]
    return "\n".join(lines)

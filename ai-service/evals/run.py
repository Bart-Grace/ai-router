from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.agent.classify import classify
from app.agent.deps import RouterDeps
from app.agent.model import model_provider
from app.config import settings
from app.domain.keywords import fallback_decision
from app.domain.routing import RoutingPath
from evals.report import CaseResult, GoldenCase, build_report, render_markdown

GOLDEN_PATH = Path(__file__).resolve().parent / "golden.jsonl"
RESULTS_DIR = Path(__file__).resolve().parent / "results"
SENDER = "eval@example.com"


def load_cases(path: Path, limit: int | None) -> list[GoldenCase]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    cases = [GoldenCase.model_validate_json(line) for line in lines]
    return cases[:limit] if limit is not None else cases


async def ensure_model_available() -> None:
    native_base = settings.ollama_base_url.rstrip("/").removesuffix("/v1").rstrip("/")
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.post(
                f"{native_base}/api/show", json={"model": settings.ollama_model}
            )
        except httpx.HTTPError as exc:
            sys.exit(f"[eval] Ollama unreachable at {native_base}: {exc}")
    if response.status_code != 200:
        sys.exit(
            f"[eval] Model '{settings.ollama_model}' is not pulled in Ollama "
            f"(HTTP {response.status_code}). Pull it: "
            f"docker compose exec ollama ollama pull {settings.ollama_model}"
        )


async def evaluate_case(case: GoldenCase) -> CaseResult:
    deps = RouterDeps(sender_email=SENDER, message=case.message)
    start = time.monotonic()
    decision = await classify(sender_email=SENDER, message=case.message, deps=deps)
    latency_ms = int((time.monotonic() - start) * 1000)
    if decision is not None:
        predicted, routing_path = decision.department, RoutingPath.AGENT
    else:
        predicted = fallback_decision(case.message).department
        routing_path = RoutingPath.FALLBACK
    trace = deps.trace
    return CaseResult(
        case=case,
        predicted=predicted,
        routing_path=routing_path,
        latency_ms=latency_ms,
        confidence=deps.confidence,
        retries=trace.retries if trace else 0,
        requests=trace.requests if trace else 0,
        input_tokens=trace.input_tokens if trace else 0,
        output_tokens=trace.output_tokens if trace else 0,
    )


def progress(index: int, total: int, result: CaseResult) -> None:
    confidence = result.confidence.value if result.confidence else "-"
    print(
        f"[eval] {index}/{total} expected={result.case.expected.value} "
        f"predicted={result.predicted.value} path={result.routing_path.value} "
        f"confidence={confidence} latency={result.latency_ms} ms",
        file=sys.stderr,
        flush=True,
    )


async def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Classification eval on the golden.jsonl set — calls classify() directly "
            "(no HTTP, SMTP or rate limits), markdown report on stdout, "
            "JSON to evals/results/."
        )
    )
    parser.add_argument("--limit", type=int, default=None, help="evaluate only the first N cases")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer")

    try:
        cases = load_cases(GOLDEN_PATH, args.limit)
    except FileNotFoundError:
        sys.exit(f"[eval] Golden set {GOLDEN_PATH} missing — generate/restore golden.jsonl.")
    await ensure_model_available()
    print(
        f"[eval] model={settings.ollama_model} cases={len(cases)}",
        file=sys.stderr,
        flush=True,
    )

    results: list[CaseResult] = []
    try:
        for index, case in enumerate(cases, start=1):
            result = await evaluate_case(case)
            results.append(result)
            progress(index, len(cases), result)
    finally:
        await model_provider.aclose()

    now = datetime.now(UTC)
    report = build_report(
        results,
        model=settings.ollama_model,
        generated_at=now.isoformat(timespec="seconds"),
    )
    print(render_markdown(report))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_model = settings.ollama_model.replace(":", "-").replace("/", "-")
    output = RESULTS_DIR / f"{safe_model}-{now.strftime('%Y%m%d-%H%M%S')}.json"
    output.write_text(
        json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[eval] Results saved: {output}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())

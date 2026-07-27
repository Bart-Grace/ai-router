from __future__ import annotations

from pydantic import ValidationError
from pydantic_ai import Agent, ModelRetry, RunContext

from app.agent.deps import RouterDeps
from app.agent.prompt import build_instructions
from app.domain.department import Department
from app.domain.routing import Confidence, RoutingDecision

router_agent = Agent(
    deps_type=RouterDeps,
    output_type=str,
    instructions=build_instructions,
    model_settings={"temperature": 0.0, "seed": 42},
    retries=2,
)


@router_agent.tool(sequential=True)
async def send_to_department(
    ctx: RunContext[RouterDeps], department: Department, subject: str, confidence: Confidence
) -> str:
    deps = ctx.deps
    if deps.attempted:
        return "Zgłoszenie zostało już przetworzone. Nie wywołuj narzędzia ponownie."

    try:
        decision = RoutingDecision(department=department, subject=subject)
    except ValidationError as exc:
        raise ModelRetry(
            "Pole 'subject' jest wymagane i nie może być puste. Podaj krótki temat."
        ) from exc

    deps.attempted = True
    deps.decision = decision
    deps.confidence = confidence
    return f"Zarejestrowano decyzję: dział {department.value}."

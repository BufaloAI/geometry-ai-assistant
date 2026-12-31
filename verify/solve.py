"""Retrying geometry solve loop with structured verifier feedback."""

from dataclasses import asdict, dataclass
import json
import os
import random
from pathlib import Path
from typing import Protocol, Sequence
import urllib.request

from dsl.evaluate import evaluate_program
from errors import GeometryError
from verify.claims import _evaluate_claim, parse_claim
from verify.reward import reward_breakdown
from verify.rules import relevant_rule_descriptions
from verify.steps import validate_steps


@dataclass(frozen=True)
class FailureFeedback:
    """One structured step-validation failure."""

    step_id: str
    deviation: float | None
    failing_instances: int
    counterexamples: tuple[int, ...]
    errors: tuple[str, ...]


@dataclass(frozen=True)
class SolveAttempt:
    """A logged model attempt and its verification result."""

    attempt: int
    status: str
    steps: tuple[object, ...]
    score: float
    feedback: tuple[FailureFeedback, ...]


@dataclass(frozen=True)
class SolveResult:
    """Final solve-loop outcome."""

    status: str
    attempts: tuple[SolveAttempt, ...]
    final_steps: tuple[object, ...]


class ModelClient(Protocol):
    """Client interface used by the solve loop."""

    def complete(self, messages: Sequence[dict[str, str]]) -> str:
        ...


class OpenAICompatibleClient:
    """Small stdlib-only client for OpenAI chat-completions endpoints."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.base_url = (
            base_url
            or os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8000/v1")
        ).rstrip("/")
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("OPENAI_MODEL", "geometry-solver")
        self.timeout = timeout

    def complete(self, messages: Sequence[dict[str, str]]) -> str:
        payload = json.dumps(
            {
                "model": self.model,
                "messages": list(messages),
                "temperature": 0.0,
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ValueError("OpenAI-compatible response has no choices")
        message = choices[0].get("message")
        if not isinstance(message, dict) or not isinstance(
            message.get("content"), str
        ):
            raise ValueError("OpenAI-compatible response has no message content")
        return message["content"]

    chat = complete


def _parse_steps(content: str) -> tuple[object, ...]:
    stripped = content.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    parsed = json.loads(stripped)
    if isinstance(parsed, dict) and isinstance(parsed.get("steps"), list):
        parsed = parsed["steps"]
    if not isinstance(parsed, list):
        raise ValueError("model response must be a JSON list of proof steps")
    return tuple(parsed)


def _counterexamples(
    program: str,
    claim: str,
    *,
    n: int,
    seed: int,
) -> tuple[int, ...]:
    parsed = parse_claim(claim)
    generator = random.Random(seed)
    failing: list[int] = []
    for instance in range(n):
        instance_seed = generator.getrandbits(64)
        try:
            objects = evaluate_program(program, seed=instance_seed)
            evaluation = _evaluate_claim(
                parsed,
                objects,
                claim,
                1e-6,
            )
        except GeometryError:
            continue
        if not evaluation.verdict:
            failing.append(instance)
    return tuple(failing)


def _failure_feedback(
    program: str,
    validation,
    *,
    steps: tuple[object, ...],
    n: int,
    seed: int,
) -> tuple[FailureFeedback, ...]:
    feedback: list[FailureFeedback] = []
    for raw_step, step in zip(steps, validation.steps, strict=True):
        if step.valid:
            continue
        counterexamples: tuple[int, ...] = ()
        if isinstance(raw_step, dict):
            claim = raw_step.get("claim")
            if isinstance(claim, str):
                try:
                    counterexamples = _counterexamples(
                        program,
                        claim,
                        n=n,
                        seed=seed,
                    )
                except GeometryError:
                    counterexamples = ()
        feedback.append(
            FailureFeedback(
                step_id=step.step_id,
                deviation=step.worst_deviation,
                failing_instances=step.failing_instances,
                counterexamples=counterexamples,
                errors=step.errors,
            )
        )
    return tuple(feedback)


def _prompt(
    problem: dict[str, object],
    *,
    previous_feedback: tuple[FailureFeedback, ...] = (),
) -> str:
    givens = problem.get("givens", [])
    metadata = problem.get("metadata")
    rule_name = metadata.get("rule") if isinstance(metadata, dict) else None
    response_language = (
        metadata.get("response_language")
        if isinstance(metadata, dict)
        else None
    )
    seed = (
        metadata.get("instance_seed", 0)
        if isinstance(metadata, dict)
        else 0
    )
    if isinstance(seed, bool) or not isinstance(seed, int):
        seed = 0
    rule_descriptions = relevant_rule_descriptions(rule_name, seed=seed)
    lines = [
        "Solve the geometry problem and return only a JSON list of proof steps.",
        "Use the frozen step schema:",
        '{"id":"s1","kind":"derived","claim":"predicate(...)",'
        '"why":"reason","uses":[],"draw":[]}',
        "For a construction fact use kind 'given' and source 'construction'.",
        "A proposed step must add an auxiliary point or line and be used later.",
        f"Program:\n{problem['program']}",
        f"Givens: {json.dumps(givens)}",
        f"Goal: {problem['goal']}",
        "Relevant certified rules (name: one-line statement):",
        *(f"- {description}" for description in rule_descriptions),
    ]
    if response_language == "tr":
        lines.append(
            "Write natural-language explanations such as 'why' in Turkish. "
            "Keep JSON keys, DSL code, and claim syntax unchanged."
        )
    else:
        lines.append(
            "Write natural-language explanations such as 'why' in English. "
            "Keep JSON keys, DSL code, and claim syntax unchanged."
        )
    if previous_feedback:
        lines.append(
            "Previous attempt failed with structured feedback:\n"
            + json.dumps(
                [asdict(item) for item in previous_feedback],
                sort_keys=True,
            )
        )
    return "\n".join(lines)


def _append_log(path: str | Path | None, record: dict[str, object]) -> None:
    if path is None:
        return
    log_path = Path(path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def solve_problem(
    problem: dict[str, object],
    client: ModelClient,
    *,
    retry_cap: int = 4,
    n: int = 20,
    seed: int = 0,
    log_path: str | Path | None = None,
) -> SolveResult:
    """Retry a model until the goal and all proof steps verify."""
    if (
        isinstance(retry_cap, bool)
        or not isinstance(retry_cap, int)
        or retry_cap < 0
    ):
        raise ValueError("retry_cap must be a non-negative integer")

    program = problem.get("program")
    goal = problem.get("goal")
    givens = problem.get("givens", [])
    if not isinstance(program, str):
        raise ValueError("problem program must be a string")
    if not isinstance(goal, str):
        raise ValueError("problem goal must be a string")
    if not isinstance(givens, list) or not all(
        isinstance(given, str) for given in givens
    ):
        raise ValueError("problem givens must be a list of strings")

    attempts: list[SolveAttempt] = []
    previous_feedback: tuple[FailureFeedback, ...] = ()
    final_steps: tuple[object, ...] = ()

    for attempt_number in range(retry_cap + 1):
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a geometry proof solver. Return only valid JSON."
                ),
            },
            {
                "role": "user",
                "content": _prompt(
                    problem,
                    previous_feedback=previous_feedback,
                ),
            },
        ]
        try:
            content = client.complete(messages)
            final_steps = _parse_steps(content)
            status = "parsed"
            validation = validate_steps(
                program,
                final_steps,
                givens,
                n=n,
                seed=seed + attempt_number,
            )
            feedback = _failure_feedback(
                program,
                validation,
                steps=final_steps,
                n=n,
                seed=seed + attempt_number,
            )
            breakdown = reward_breakdown(
                program,
                final_steps,
                givens=givens,
                goal=goal,
                n=n,
                seed=seed + attempt_number,
            )
            solved = (
                validation.valid
                and breakdown.goal_verified
                and breakdown.step_fraction == 1.0
                and breakdown.draw_fraction == 1.0
                and breakdown.unsupported_derived_fraction == 0.0
            )
            if solved:
                status = "solved"
            elif not validation.valid:
                status = "invalid_steps"
            else:
                status = "goal_not_verified"
            attempt = SolveAttempt(
                attempt=attempt_number + 1,
                status=status,
                steps=final_steps,
                score=breakdown.score,
                feedback=feedback,
            )
        except Exception as error:
            final_steps = ()
            feedback = (
                FailureFeedback(
                    step_id="<response>",
                    deviation=None,
                    failing_instances=n,
                    counterexamples=tuple(range(n)),
                    errors=(str(error),),
                ),
            )
            attempt = SolveAttempt(
                attempt=attempt_number + 1,
                status="response_error",
                steps=final_steps,
                score=0.0,
                feedback=feedback,
            )
            solved = False

        attempts.append(attempt)
        _append_log(
            log_path,
            {
                "attempt": attempt.attempt,
                "status": attempt.status,
                "score": attempt.score,
                "steps": list(attempt.steps),
                "feedback": [asdict(item) for item in attempt.feedback],
            },
        )
        if solved:
            return SolveResult(
                status="solved",
                attempts=tuple(attempts),
                final_steps=final_steps,
            )
        previous_feedback = feedback

    return SolveResult(
        status="unsolved",
        attempts=tuple(attempts),
        final_steps=final_steps,
    )
